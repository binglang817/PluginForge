#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""用本机 Edge/Chrome 的 Headless 模式读取 linovelib 可见正文。

linovelib 会给部分访客返回“段落乱序 + 隐藏副本”的 HTML，直接解析会得到
错误的段落顺序。这里通过 DevTools 协议读取浏览器渲染后的可见文本，得到
正确顺序，并顺带取得正文插图的真实地址。

仅在需要时启动浏览器；找不到 Edge/Chrome 时由调用方回退到普通 HTTP 解析。
"""

from __future__ import annotations

import base64
import json
import os
import shutil
import signal
import socket
import struct
import subprocess
import tempfile
import threading
import time
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlparse


# ---------------------------------------------------------------------------
# 极简 WebSocket 客户端（仅用于 localhost DevTools）
# ---------------------------------------------------------------------------


class WebSocketError(RuntimeError):
    pass


class _WebSocket:
    def __init__(self, url: str, timeout: float = 30.0) -> None:
        parsed = urlparse(url)
        host = parsed.hostname or "127.0.0.1"
        port = parsed.port or 80
        self.sock = socket.create_connection((host, port), timeout=timeout)
        self.sock.settimeout(timeout)
        key = base64.b64encode(os.urandom(16)).decode("ascii")
        path = parsed.path or "/"
        if parsed.query:
            path += "?" + parsed.query
        request = (
            f"GET {path} HTTP/1.1\r\n"
            f"Host: {host}:{port}\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            "Sec-WebSocket-Version: 13\r\n"
            "\r\n"
        )
        self.sock.sendall(request.encode("ascii"))
        response = b""
        while b"\r\n\r\n" not in response:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise WebSocketError("DevTools WebSocket 握手失败")
            response += chunk
            if len(response) > 65536:
                raise WebSocketError("DevTools WebSocket 握手响应过大")
        header, self._buffer = response.split(b"\r\n\r\n", 1)
        first_line = header.split(b"\r\n", 1)[0]
        if b"101" not in first_line:
            raise WebSocketError(
                "DevTools WebSocket 握手被拒绝：" + first_line.decode("latin-1", "replace")
            )

    def _read_exact(self, size: int) -> bytes:
        while len(self._buffer) < size:
            chunk = self.sock.recv(max(4096, size - len(self._buffer)))
            if not chunk:
                raise WebSocketError("DevTools WebSocket 连接已关闭")
            self._buffer += chunk
        data, self._buffer = self._buffer[:size], self._buffer[size:]
        return data

    def _send_frame(self, opcode: int, payload: bytes) -> None:
        header = bytearray([0x80 | opcode])
        length = len(payload)
        if length < 126:
            header.append(0x80 | length)
        elif length < 65536:
            header.append(0x80 | 126)
            header.extend(struct.pack(">H", length))
        else:
            header.append(0x80 | 127)
            header.extend(struct.pack(">Q", length))
        mask = os.urandom(4)
        header.extend(mask)
        masked = bytes(byte ^ mask[index % 4] for index, byte in enumerate(payload))
        self.sock.sendall(bytes(header) + masked)

    def send_text(self, text: str) -> None:
        self._send_frame(0x1, text.encode("utf-8"))

    def recv_text(self) -> str:
        fragments: list[bytes] = []
        while True:
            first, second = self._read_exact(2)
            fin = bool(first & 0x80)
            opcode = first & 0x0F
            masked = bool(second & 0x80)
            length = second & 0x7F
            if length == 126:
                length = struct.unpack(">H", self._read_exact(2))[0]
            elif length == 127:
                length = struct.unpack(">Q", self._read_exact(8))[0]
            if length > 64 * 1024 * 1024:
                raise WebSocketError("DevTools 消息过大")
            mask = self._read_exact(4) if masked else b""
            payload = self._read_exact(length)
            if masked:
                payload = bytes(byte ^ mask[index % 4] for index, byte in enumerate(payload))
            if opcode == 0x8:
                raise WebSocketError("DevTools WebSocket 已关闭")
            if opcode == 0x9:  # ping
                self._send_frame(0xA, payload)
                continue
            if opcode == 0xA:  # pong
                continue
            if opcode in (0x1, 0x2, 0x0):
                fragments.append(payload)
                if fin:
                    return b"".join(fragments).decode("utf-8", "replace")

    def close(self) -> None:
        try:
            self._send_frame(0x8, b"")
        except Exception:
            pass
        try:
            self.sock.close()
        except Exception:
            pass


# ---------------------------------------------------------------------------
# DevTools 协议
# ---------------------------------------------------------------------------


class _CDP:
    def __init__(self, websocket: _WebSocket) -> None:
        self.ws = websocket
        self._next_id = 1
        self._events: list[dict[str, Any]] = []

    def call(self, method: str, params: Optional[dict[str, Any]] = None, timeout: float = 30.0) -> Any:
        command_id = self._next_id
        self._next_id += 1
        self.ws.send_text(
            json.dumps({"id": command_id, "method": method, "params": params or {}})
        )
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            message = json.loads(self.ws.recv_text())
            if message.get("id") == command_id:
                if "error" in message:
                    raise RuntimeError(
                        f"DevTools {method} 失败：{message['error'].get('message', message['error'])}"
                    )
                return message.get("result", {})
            if "method" in message:
                self._events.append(message)
        raise TimeoutError(f"DevTools {method} 超时")

    def pop_event(self, method: str) -> Optional[dict[str, Any]]:
        for index, event in enumerate(self._events):
            if event.get("method") == method:
                self._events.pop(index)
                return event
        return None

    def clear_events(self) -> None:
        self._events.clear()


# ---------------------------------------------------------------------------
# 浏览器会话
# ---------------------------------------------------------------------------


def find_browser() -> Optional[str]:
    candidates = [
        os.environ.get("EDGE_PATH"),
        os.environ.get("CHROME_PATH"),
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        shutil.which("msedge"),
        shutil.which("chrome"),
        shutil.which("chromium"),
        shutil.which("chromium-browser"),
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    ]
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return candidate
    return None


def _minimize_windows_for_pid(pid: int) -> bool:
    """把指定浏览器进程的可见顶层窗口最小化，不影响用户自己的浏览器窗口。"""
    if os.name != "nt":
        return False
    try:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        user32.GetWindowThreadProcessId.argtypes = [
            wintypes.HWND,
            ctypes.POINTER(wintypes.DWORD),
        ]
        user32.GetWindowThreadProcessId.restype = wintypes.DWORD
        user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.IsWindowVisible.argtypes = [wintypes.HWND]
        found = False
        callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        def enum_window(hwnd: int, _lparam: int) -> bool:
            nonlocal found
            process_id = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(process_id))
            if process_id.value == pid and user32.IsWindowVisible(hwnd):
                # SW_MINIMIZE：只最小化这个临时渲染会话自己的窗口。
                user32.ShowWindow(hwnd, 6)
                found = True
            return True

        user32.EnumWindows(callback_type(enum_window), 0)
        return found
    except Exception:
        return False


# 渲染章节时不需要下载的资源：正文里的图片地址来自 DOM 属性，不需要真正加载。
# 注意不要屏蔽样式表，页面可见性判断依赖 CSS。
BLOCKED_RESOURCE_PATTERNS = (
    "*.png",
    "*.jpg",
    "*.jpeg",
    "*.gif",
    "*.webp",
    "*.avif",
    "*.bmp",
    "*.ico",
    "*.svg",
    "*.woff",
    "*.woff2",
    "*.ttf",
    "*.otf",
    "*.eot",
    "*.mp4",
    "*.webm",
    "*.mp3",
    "*googlesyndication.com*",
    "*google-analytics.com*",
    "*googletagmanager.com*",
    "*doubleclick.net*",
    "*adservice.google.com*",
    "*hm.baidu.com*",
    "*cnzz.com*",
)


# ---------------------------------------------------------------------------
# 会话登记与残留清理
# ---------------------------------------------------------------------------

_SESSION_REGISTRY = "novel_dl_browsers.json"
_REGISTRY_LOCK = threading.Lock()


def _registry_path() -> Path:
    base = os.environ.get("TEMP") or tempfile.gettempdir()
    return Path(base) / _SESSION_REGISTRY


def _registry_read() -> list[dict[str, Any]]:
    try:
        data = json.loads(_registry_path().read_text(encoding="utf-8"))
    except Exception:
        return []
    if not isinstance(data, list):
        return []
    return [item for item in data if isinstance(item, dict)]


def _registry_write(items: list[dict[str, Any]]) -> None:
    path = _registry_path()
    try:
        if not items:
            path.unlink(missing_ok=True)
            return
        path.write_text(json.dumps(items), encoding="utf-8")
    except Exception:
        pass


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        try:
            import ctypes

            kernel32 = ctypes.windll.kernel32
            handle = kernel32.OpenProcess(0x1000, False, int(pid))
            if not handle:
                return False
            try:
                code = ctypes.c_ulong()
                if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                    return False
                return code.value == 259  # STILL_ACTIVE
            finally:
                kernel32.CloseHandle(handle)
        except Exception:
            return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _kill_tree(pid: int) -> None:
    """结束进程及其所有子进程；Windows 上必须用 taskkill /T 才能带走渲染进程。"""
    if pid <= 0:
        return
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/F", "/T", "/PID", str(pid)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return
    try:
        os.kill(pid, signal.SIGKILL)
    except Exception:
        pass


def _register_session(pid: int, profile: Path) -> None:
    with _REGISTRY_LOCK:
        items = [item for item in _registry_read() if item.get("pid") != pid]
        items.append({"pid": int(pid), "profile": str(profile), "ts": time.time()})
        _registry_write(items)


def _unregister_session(pid: int) -> None:
    with _REGISTRY_LOCK:
        items = [item for item in _registry_read() if item.get("pid") != pid]
        _registry_write(items)


def cleanup_stale_browsers(log: Any = None, min_age: float = 300.0) -> int:
    """清掉上次崩溃或强杀留下的浏览器进程与临时配置目录。

    只处理登记在册、且已存在 5 分钟以上的会话，避免误杀另一个正在运行的实例。
    """
    killed = 0
    now = time.time()
    with _REGISTRY_LOCK:
        keep: list[dict[str, Any]] = []
        for item in _registry_read():
            pid = int(item.get("pid") or 0)
            profile_text = str(item.get("profile") or "")
            try:
                age = now - float(item.get("ts") or now)
            except (TypeError, ValueError):
                age = 0.0
            alive = _pid_alive(pid)
            if alive and age < min_age:
                keep.append(item)
                continue
            if alive:
                _kill_tree(pid)
                killed += 1
            if profile_text:
                profile = Path(profile_text)
                if profile.name.startswith("novel_dl_browser_"):
                    shutil.rmtree(profile, ignore_errors=True)
        _registry_write(keep)
    try:
        base = Path(os.environ.get("TEMP") or tempfile.gettempdir())
        leftovers = [path for path in base.glob("novel_dl_browser_*") if path.is_dir()]
        if log and len(leftovers) >= 8:
            log(
                f"  ! 临时目录里还有 {len(leftovers)} 个旧浏览器配置目录（多为异常退出残留）；"
                "可在任务管理器结束多余的 msedge 后重启程序"
            )
    except Exception:
        pass
    if killed and log:
        try:
            log(f"已清理 {killed} 个上次残留的 Headless 浏览器")
        except Exception:
            pass
    return killed


@dataclass
class RenderedChapterPage:
    title: str
    blocks: list[dict[str, str]] = field(default_factory=list)
    next_url: str = ""
    page_url: str = ""


class BrowserReader:
    def __init__(
        self,
        browser_path: Optional[str] = None,
        proxy: Optional[str] = None,
        log: Any = None,
        cookie: str = "",
    ) -> None:
        self.browser_path = browser_path or find_browser()
        if not self.browser_path:
            raise RuntimeError("未找到 Microsoft Edge 或 Google Chrome")
        self.proxy = proxy
        self.log = log or (lambda _message: None)
        self._cookie = cookie or ""
        self._profile = Path(tempfile.mkdtemp(prefix="novel_dl_browser_"))
        self._process: Optional[subprocess.Popen[Any]] = None
        self._port = 0
        self._ws: Optional[_WebSocket] = None
        self._cdp: Optional[_CDP] = None
        self._stderr: Any = None
        self._start()
        process = self._process
        if process is not None:
            _register_session(process.pid, self._profile)

    def _free_port(self) -> int:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        sock.close()
        return port

    def _start(self, attempts: int = 2) -> None:
        last_error: Optional[BaseException] = None
        for attempt in range(max(1, attempts)):
            try:
                self._start_once()
                return
            except Exception as exc:  # noqa: BLE001
                last_error = exc
                self.log(f"浏览器启动失败（第 {attempt + 1} 次）：{exc}")
                self._dispose_process()
                if attempt + 1 < attempts:
                    time.sleep(0.8)
        self._drop_profile()
        raise RuntimeError(str(last_error) or "Headless 浏览器启动失败")

    def _stderr_tail(self, path: Path, limit: int = 400) -> str:
        try:
            text = path.read_text(encoding="utf-8", errors="replace").strip()
        except Exception:
            return ""
        if not text:
            return ""
        return text[-limit:].replace("\r", " ").replace("\n", " ")

    def _dispose_process(self) -> None:
        process = self._process
        self._process = None
        if process is not None and process.poll() is None:
            _kill_tree(process.pid)
            try:
                process.wait(timeout=5)
            except Exception:
                pass
        if self._ws is not None:
            try:
                self._ws.close()
            except Exception:
                pass
            self._ws = None
        self._cdp = None
        if self._stderr is not None:
            try:
                self._stderr.close()
            except Exception:
                pass
            self._stderr = None
        self._drop_profile()

    def _drop_profile(self) -> None:
        shutil.rmtree(self._profile, ignore_errors=True)

    def _start_once(self) -> None:
        self._port = self._free_port()
        command = [
            self.browser_path,
            # 主站会把人机验证下发给 --headless 浏览器；使用正常窗口模式访问。
            "--disable-gpu",
            "--no-sandbox",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-background-networking",
            "--disable-component-update",
            "--disable-background-timer-throttling",
            "--disable-backgrounding-occluded-windows",
            "--disable-renderer-backgrounding",
            "--disable-sync",
            "--disable-extensions",
            "--mute-audio",
            "--hide-scrollbars",
            "--window-size=1280,2000",
            "--start-minimized",
            f"--user-data-dir={self._profile}",
            f"--remote-debugging-port={self._port}",
            "about:blank",
        ]
        if self.proxy:
            command.insert(-1, f"--proxy-server={self.proxy}")
        creationflags = 0
        if os.name == "nt":
            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        stderr_path = self._profile / "stderr.log"
        try:
            self._profile.mkdir(parents=True, exist_ok=True)
            self._stderr = open(stderr_path, "wb")
        except Exception:
            self._stderr = None
        self._process = subprocess.Popen(
            command,
            stdout=subprocess.DEVNULL,
            stderr=self._stderr or subprocess.DEVNULL,
            creationflags=creationflags,
        )
        base = f"http://127.0.0.1:{self._port}"
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            if self._process.poll() is not None:
                tail = self._stderr_tail(stderr_path)
                raise RuntimeError(
                    "Headless 浏览器启动失败（进程提前退出）"
                    + (f"：{tail}" if tail else "")
                )
            try:
                with urllib.request.urlopen(base + "/json/version", timeout=1.5) as response:
                    json.loads(response.read().decode("utf-8", "replace"))
                break
            except Exception:
                time.sleep(0.25)
        else:
            raise RuntimeError("Headless 浏览器调试端口启动超时")

        targets: list[dict[str, Any]] = []
        try:
            with urllib.request.urlopen(base + "/json/list", timeout=3) as response:
                targets = json.loads(response.read().decode("utf-8", "replace"))
        except Exception:
            targets = []
        target = next((item for item in targets if item.get("type") == "page"), None)
        if target is None:
            request = urllib.request.Request(base + "/json/new?about:blank", method="PUT")
            with urllib.request.urlopen(request, timeout=5) as response:
                target = json.loads(response.read().decode("utf-8", "replace"))
        ws_url = target.get("webSocketDebuggerUrl")
        if not ws_url:
            raise RuntimeError("无法取得浏览器 DevTools WebSocket 地址")
        self._ws = _WebSocket(ws_url)
        self._cdp = _CDP(self._ws)
        self._cdp.call("Page.enable")
        self._cdp.call("Runtime.enable")
        try:
            # 正文只从 DOM 属性里读图片地址，真正的图片/字体/广告请求没必要加载
            self._cdp.call("Network.enable", timeout=10)
            self._cdp.call(
                "Network.setBlockedURLs", {"urls": list(BLOCKED_RESOURCE_PATTERNS)}, timeout=10
            )
        except Exception:
            pass
        self._minimize_window()

    def _minimize_window(self) -> None:
        """渲染浏览器启动后自动最小化；尽量使用 CDP，Windows 下再用窗口 API 兜底。"""
        try:
            info = self._cdp.call("Browser.getWindowForTarget") if self._cdp else {}
            window_id = info.get("windowId") if isinstance(info, dict) else None
            if window_id is not None and self._cdp is not None:
                self._cdp.call(
                    "Browser.setWindowBounds",
                    {"windowId": window_id, "bounds": {"windowState": "minimized"}},
                )
        except Exception:
            pass
        process = self._process
        if os.name == "nt" and process is not None:
            deadline = time.monotonic() + 3.0
            while time.monotonic() < deadline:
                if _minimize_windows_for_pid(process.pid):
                    break
                time.sleep(0.15)

    def render(self, url: str, timeout: float = 35.0) -> RenderedChapterPage:
        if not self._cdp or not self._ws:
            raise RuntimeError("浏览器会话不可用")
        self._apply_cookies()
        self._cdp.clear_events()
        self._cdp.call("Page.navigate", {"url": url}, timeout=timeout)
        deadline = time.monotonic() + timeout

        # 站点会把段落先乱序返回，再由页面脚本重排回正确顺序。重排完成的标志是
        # 每个段落被加上 data-kNNNN 属性——等这个标记出现，比干等固定 2 秒准得多；
        # 没有标记的页面退回到「文本指纹稳定 2.5 秒」。
        probe = (
            "(() => {"
            "const c=document.querySelector('#TextContent')||document.querySelector('#acontent')||document.querySelector('#content');"
            "const ps=[];let marked=0;"
            "if(c){c.querySelectorAll('p').forEach(p=>{const t=(p.innerText||'').replace(/\\s+/g,' ').trim();if(!t)return;"
            "ps.push(t);for(const a of p.attributes){if(/^data-[a-z]{1,3}\\d{5,}$/.test(a.name)){marked+=1;break;}}});}"
            "let h=2166136261;"
            "for(const t of ps){for(let i=0;i<t.length;i++){h^=t.charCodeAt(i);h=Math.imul(h,16777619);}h^=31;h=Math.imul(h,16777619);}"
            "return {hasContent:!!c, count:ps.length, marked:marked, sig:(h>>>0),"
            "challenge:/Just a moment|Attention Required|请稍候|人机验证|人機驗證|人机阅读|人機閱讀|1015|速率限制|rate\\s*limit/i.test(document.title||'')||!!document.querySelector('#cf-wrapper')};"
            "})()"
        )
        result: Optional[dict[str, Any]] = None
        marked_ready = 0
        stable = 0
        last_sig: Any = None
        while time.monotonic() < deadline:
            try:
                value = self._cdp.call(
                    "Runtime.evaluate",
                    {"expression": probe, "returnByValue": True},
                    timeout=10,
                )
                result = value.get("result", {}).get("value")
            except Exception:
                result = None
            if result and result.get("challenge"):
                # Cloudflare 可能自动跳转，给它一点时间
                time.sleep(0.6)
                continue
            count = int((result or {}).get("count") or 0)
            marked = int((result or {}).get("marked") or 0)
            sig = (result or {}).get("sig")
            if result and result.get("hasContent") and count > 0:
                if marked >= count:
                    marked_ready += 1
                    if marked_ready >= 2:
                        break
                else:
                    marked_ready = 0
                if sig == last_sig:
                    stable += 1
                else:
                    stable = 0
                    last_sig = sig
                if stable >= 25:
                    break
            else:
                marked_ready = 0
                stable = 0
            time.sleep(0.1)

        expression = r"""
(() => {
  const content = document.querySelector('#TextContent')
    || document.querySelector('#acontent')
    || document.querySelector('#content');
  if (!content) {
    return {error: 'content-not-found', title: document.title || '', blocks: [], next: '',
      challenge: /Just a moment|Attention Required|请稍候|人机验证|人機驗證|人机阅读|人機閱讀|1015|速率限制|rate\\s*limit/i.test(document.title || '')
        || !!document.querySelector('#cf-wrapper')};
  }
  const junk = new Set(['SCRIPT', 'STYLE', 'NOSCRIPT']);
  const junkSelector = '.tipc,.footlink,#footlink,#contentdp,.toptext,.bottomtext,.operatetip,.dag,.adsbygoogle';
  const visible = (el) => {
    if (!el || junk.has(el.tagName) || el.closest(junkSelector)) return false;
    const style = getComputedStyle(el);
    if (style.display === 'none' || style.visibility === 'hidden' || style.opacity === '0') return false;
    const rect = el.getBoundingClientRect();
    // 反抓取脚本插入的副本会被定位成 0x0 的绝对定位元素
    if (rect.width < 2 || rect.height < 2) return false;
    return true;
  };
  const blocks = [];
  const seenImages = new Set();
  for (const node of content.querySelectorAll('p,img')) {
    if (node.tagName === 'P') {
      if (!visible(node)) continue;
      // 有的章节把整章放在一个 <p> 里，用 <br> 分段；不能把换行折叠掉。
      for (const line of (node.innerText || '').split(/\n+/)) {
        const text = line.replace(/\s+/g, ' ').trim();
        if (text) blocks.push({type: 'text', text});
      }
    } else if (node.tagName === 'IMG') {
      if (!visible(node)) continue;
      let src = node.getAttribute('data-src')
        || node.getAttribute('data-original')
        || node.getAttribute('data-lazy-src')
        || node.currentSrc || node.src || '';
      if (!src) continue;
      if (/sloading|loading\.gif|spacer|blank|book-cover-no|noavatar/i.test(src)) continue;
      if (seenImages.has(src)) continue;
      seenImages.add(src);
      blocks.push({type: 'image', url: src, alt: node.alt || ''});
    }
  }
  const rp = window.ReadParams || {};
  const links = Array.from(document.querySelectorAll('.mlfy_page a[href], #footlink a[href], a[href]'));
  const nextLink = links.find(a => /下一页|下一頁/.test((a.innerText || '').trim()));
  let next = rp.url_next || (nextLink ? nextLink.href : '');
  if (!next) {
    const pageLink = links.find(a => /_\d+\.html(?:[?#]|$)/.test(a.getAttribute('href') || ''));
    if (pageLink) next = pageLink.href;
  }
  const h1 = document.querySelector('#mlfy_main_text h1, #title, h1');
  return {
    title: ((h1 && h1.innerText) || document.title || '').trim(),
    blocks,
    next,
    challenge: /Just a moment|Attention Required|请稍候|人机验证|人機驗證|人机阅读|人機閱讀|1015|速率限制|rate\\s*limit/i.test(document.title || '')
      || !!document.querySelector('#cf-wrapper')
  };
})()
"""
        value = self._cdp.call(
            "Runtime.evaluate",
            {"expression": expression, "returnByValue": True},
            timeout=20,
        )
        payload = value.get("result", {}).get("value") or {}
        if payload.get("challenge"):
            raise RuntimeError("站点要求人机验证，Headless 浏览器未能通过")
        if payload.get("error"):
            raise RuntimeError(f"页面正文读取失败：{payload['error']}")
        blocks = payload.get("blocks") or []
        if not blocks:
            raise RuntimeError("浏览器未读取到正文")
        return RenderedChapterPage(
            title=str(payload.get("title") or ""),
            blocks=[
                {str(k): str(v) for k, v in item.items()}
                for item in blocks
                if isinstance(item, dict)
            ],
            next_url=str(payload.get("next") or ""),
            page_url=url,
        )

    def _apply_cookies(self) -> None:
        """把用户亲自通过人机验证后取得的 Cookie 注入无头浏览器会话。"""
        pairs: list[tuple[str, str]] = []
        for part in (self._cookie or "").split(";"):
            part = part.strip()
            if "=" not in part:
                continue
            name, value = part.split("=", 1)
            if name.strip():
                pairs.append((name.strip(), value.strip()))
        if not pairs or not self._cdp:
            return
        for host in ("www.linovelib.com", "tw.linovelib.com"):
            for name, value in pairs:
                try:
                    self._cdp.call(
                        "Network.setCookie",
                        {"name": name, "value": value, "url": f"https://{host}/", "path": "/"},
                        timeout=5,
                    )
                except Exception:
                    pass

    def close(self) -> None:
        if self._cdp:
            try:
                self._cdp.call("Browser.close", timeout=3)
            except Exception:
                pass
        if self._ws:
            try:
                self._ws.close()
            except Exception:
                pass
            self._ws = None
        self._cdp = None
        process = self._process
        self._process = None
        if process is not None:
            if process.poll() is None:
                # Browser.close 没关干净时，连渲染子进程一起收掉
                _kill_tree(process.pid)
            try:
                process.wait(timeout=5)
            except Exception:
                pass
            _unregister_session(process.pid)
        if self._stderr is not None:
            try:
                self._stderr.close()
            except Exception:
                pass
            self._stderr = None
        shutil.rmtree(self._profile, ignore_errors=True)

    def __enter__(self) -> "BrowserReader":
        return self

    def __exit__(self, _exc_type: Any, _exc: Any, _tb: Any) -> None:
        self.close()


class BrowserPool:
    """按需启动的 Headless 浏览器池，供多线程并发渲染章节。

    每个会话是独立进程（独立 user-data-dir 与调试端口），互不干扰；
    某个会话出错就丢弃并关掉，下次取用时重新拉起。
    """

    def __init__(
        self,
        size: int = 2,
        browser_path: Optional[str] = None,
        proxy: Optional[str] = None,
        log: Any = None,
        cookie: str = "",
    ) -> None:
        self.size = max(1, int(size))
        self.browser_path = browser_path
        self.proxy = proxy
        self.log = log or (lambda _message: None)
        self._cookie = cookie or ""
        self._cond = threading.Condition()
        self._create_lock = threading.Lock()
        self._idle: list[BrowserReader] = []
        self._created = 0
        self._checked_out = 0
        self._start_failures = 0
        self._closed = False
        cleanup_stale_browsers(self.log)

    def _acquire(self) -> BrowserReader:
        with self._cond:
            while True:
                if self._closed:
                    raise RuntimeError("浏览器池已关闭")
                if self._idle:
                    reader = self._idle.pop()
                    self._checked_out += 1
                    return reader
                if self._created < self.size:
                    self._created += 1
                    break
                self._cond.wait(0.5)
        # 一次只拉起一个浏览器：并发冷启动最容易撞端口/资源，反而更容易失败
        with self._create_lock:
            try:
                reader = BrowserReader(
                    browser_path=self.browser_path, proxy=self.proxy, log=self.log,
                    cookie=self._cookie,
                )
            except Exception as exc:  # noqa: BLE001
                with self._cond:
                    self._created -= 1
                    self._start_failures += 1
                    shrunk = False
                    if self._start_failures >= 2 and self.size > 1:
                        self.size -= 1
                        self._start_failures = 0
                        shrunk = True
                    self._cond.notify_all()
                if shrunk:
                    self.log(f"  ! 浏览器连续启动失败，会话数降到 {self.size}")
                raise RuntimeError(f"浏览器启动失败：{exc}") from exc
        with self._cond:
            self._checked_out += 1
        return reader

    def _release(self, reader: BrowserReader, broken: bool = False) -> None:
        with self._cond:
            self._checked_out -= 1
            if broken:
                self._created -= 1
            elif not self._closed:
                self._idle.append(reader)
                reader = None  # type: ignore[assignment]
            self._cond.notify_all()
        if reader is not None:
            try:
                reader.close()
            except Exception:
                pass

    def render(self, url: str, timeout: float = 35.0) -> RenderedChapterPage:
        reader = self._acquire()
        broken = False
        try:
            page = reader.render(url, timeout=timeout)
        except Exception:
            broken = True
            raise
        finally:
            self._release(reader, broken=broken)
        return page

    def close(self, wait: bool = True) -> None:
        with self._cond:
            self._closed = True
            idle, self._idle = self._idle, []
            self._cond.notify_all()
            if wait:
                deadline = time.monotonic() + 15
                while self._checked_out > 0 and time.monotonic() < deadline:
                    self._cond.wait(0.2)
        for reader in idle:
            try:
                reader.close()
            except Exception:
                pass

    def __enter__(self) -> "BrowserPool":
        return self

    def __exit__(self, _exc_type: Any, _exc: Any, _tb: Any) -> None:
        self.close()
