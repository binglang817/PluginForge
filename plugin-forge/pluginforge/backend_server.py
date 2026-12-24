"""PluginForge 的本地 Python 后端（Electron 前端通过 HTTP 调用）。

只处理业务逻辑，不创建任何 Qt 窗口。运行方式：PluginForge.exe --backend
"""
from __future__ import annotations

import importlib.util
import json
import os
import re
import secrets
import shutil
import sys
import threading
import time
import traceback
import urllib.parse
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from .paths import app_data_dir, resource_root
from .settings import APP_VERSION

JOBS: dict[str, "Job"] = {}
JOBS_LOCK = threading.Lock()
BOOKS: dict[str, Any] = {}
BOOKS3: dict[str, Any] = {}
SETTINGS_LOCK = threading.Lock()
TOKEN = ""


# ---------------------------------------------------------------------------
# Plugin logic modules
# ---------------------------------------------------------------------------
def _plugin_dir(name: str) -> Path:
    return resource_root() / "plugins" / name


def _add_plugin_paths() -> None:
    for name in ("ncm_converter", "novel_downloader_v2", "novel_downloader_v3", "stem_separator", "disk_cleaner", "bot_console"):
        path = str(_plugin_dir(name))
        if path not in sys.path:
            sys.path.insert(0, path)


_add_plugin_paths()


def _load_disk_cleaner():
    path = _plugin_dir("disk_cleaner") / "plugin.py"
    name = "pf_disk_cleaner_backend"
    module = sys.modules.get(name)
    if module is None:
        spec = importlib.util.spec_from_file_location(name, path)
        if spec is None or spec.loader is None:
            raise RuntimeError("无法加载 C 盘清理模块")
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return module


def _load_audio():
    import audio_engine  # noqa: PLC0415

    return audio_engine


def _bot_console():
    import bot_console  # noqa: PLC0415

    return bot_console


def _bot_console_action(job: "Job", body: dict) -> dict:
    action = str(body.get("action") or "").strip()
    job.log(f"操作：{action or '(空)'}")
    job.set_progress(20, "执行中…")
    result = _bot_console().perform(action)
    job.set_progress(100, "完成")
    return result


def _resolve_dynamic_plugin_dir_name(name: str) -> str:
    """允许动态插件 API 用目录名或 manifest.id 定位插件。"""
    root = (resource_root() / "plugins").resolve()
    direct = _plugin_dir(name).resolve()
    if direct.parent == root and direct.is_dir():
        return direct.name
    try:
        for entry in root.iterdir():
            if not entry.is_dir():
                continue
            try:
                manifest = json.loads((entry / "manifest.json").read_text("utf-8-sig"))
            except Exception:
                continue
            if str(manifest.get("id") or "") == name:
                return entry.name
    except OSError:
        pass
    raise ValueError("插件不存在")


def _load_dynamic_plugin_backend(plugin_dir_name: str):
    """加载 plugins/<dir>/backend.py 中导出的处理函数（供动态插件 API 使用）。"""
    plugin_dir_name = _resolve_dynamic_plugin_dir_name(plugin_dir_name)
    plugin_root = (resource_root() / "plugins").resolve()
    plugin_dir = _plugin_dir(plugin_dir_name).resolve()
    if plugin_dir.parent != plugin_root or not plugin_dir.is_dir():
        raise ValueError("插件不存在")
    manifest: dict[str, Any] = {}
    try:
        manifest = json.loads((plugin_dir / "manifest.json").read_text("utf-8-sig"))
    except Exception:
        pass
    backend_rel = str(manifest.get("backend") or "backend.py")
    backend_path = (plugin_dir / backend_rel).resolve()
    if plugin_dir not in backend_path.parents or not backend_path.is_file():
        raise ValueError("插件缺少 backend.py")
    module_name = "pf_user_plugin_" + re.sub(r"\W", "_", plugin_dir_name)
    module = sys.modules.get(module_name)
    if module is not None:
        return module
    spec = importlib.util.spec_from_file_location(module_name, backend_path)
    if spec is None or spec.loader is None:
        raise RuntimeError("无法加载插件后端")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    plugin_path = str(plugin_dir)
    if plugin_path not in sys.path:
        sys.path.insert(0, plugin_path)
    try:
        spec.loader.exec_module(module)
    except Exception:
        sys.modules.pop(module_name, None)
        raise
    return module


# ---------------------------------------------------------------------------
# Jobs
# ---------------------------------------------------------------------------
class CancelledJob(Exception):
    pass


class Job:
    def __init__(self, kind: str) -> None:
        self.id = uuid.uuid4().hex[:12]
        self.kind = kind
        self.state = "running"
        self.progress = 0
        self.stage = "准备中…"
        self.logs: list[str] = []
        self.result: Any = None
        self.error = ""
        self.created = time.time()
        self.cancel_event = threading.Event()
        self.cancel_hook = None
        self._lock = threading.Lock()

    def log(self, message: Any) -> None:
        text = str(message or "").strip()
        if not text:
            return
        with self._lock:
            self.logs.append(text[:1000])
            if len(self.logs) > 800:
                self.logs = self.logs[-800:]

    def set_progress(self, value: int, text: str = "") -> None:
        self.progress = max(0, min(100, int(value)))
        if text:
            self.stage = str(text)

    def add_log(self, message: Any) -> None:
        self.log(message)
        if self.state == "running":
            self.stage = str(message or self.stage)

    def cancel(self) -> None:
        self.cancel_event.set()
        hook = self.cancel_hook
        if callable(hook):
            try:
                hook()
            except Exception:
                pass

    def public(self) -> dict:
        return {
            "id": self.id,
            "kind": self.kind,
            "state": self.state,
            "progress": self.progress,
            "stage": self.stage,
            "logs": self.logs[-300:],
            "result": self.result,
            "error": self.error,
        }


def start_job(kind: str, fn) -> Job:
    job = Job(kind)
    with JOBS_LOCK:
        JOBS[job.id] = job
        if len(JOBS) > 80:
            old = sorted(JOBS.values(), key=lambda j: j.created)[:30]
            for item in old:
                if item.state != "running":
                    JOBS.pop(item.id, None)

    def run() -> None:
        try:
            result = fn(job)
        except Exception as exc:  # noqa: BLE001
            if job.cancel_event.is_set() or type(exc).__name__ in ("Cancelled", "DownloadCancelled"):
                job.state = "cancelled"
                job.stage = "已停止"
            else:
                job.state = "error"
                job.error = str(exc) or type(exc).__name__
                job.stage = "失败"
                job.log("错误：" + job.error)
        else:
            if job.cancel_event.is_set():
                job.state = "cancelled"
                job.stage = "已停止"
            else:
                job.state = "done"
                job.progress = 100
                job.stage = "完成"
                job.result = result

    threading.Thread(target=run, daemon=True, name=f"pf-{kind}").start()
    return job


# ---------------------------------------------------------------------------
# 插件文件热加载
# ---------------------------------------------------------------------------
_PLUGIN_RELOAD_LOCK = threading.Lock()
_PLUGIN_MODULE_MTIMES: dict[str, tuple[int, int]] = {}


def _reload_changed_plugin_modules(force: bool = False) -> None:
    """手动「重新加载」时重载 plugins 下的 Python 模块（不自动检查）。"""
    with JOBS_LOCK:
        if any(job.state == "running" for job in JOBS.values()):
            return
    root = (resource_root() / "plugins").resolve()
    with _PLUGIN_RELOAD_LOCK:
        for name, module in list(sys.modules.items()):
            if module is None:
                continue
            filename = getattr(module, "__file__", None)
            if not filename:
                continue
            try:
                path = Path(filename).resolve()
                path.relative_to(root)
                stat = path.stat()
            except (OSError, ValueError):
                continue
            signature = (stat.st_mtime_ns, stat.st_size)
            previous = _PLUGIN_MODULE_MTIMES.get(name)
            if previous is None and not force:
                _PLUGIN_MODULE_MTIMES[name] = signature
                continue
            if previous == signature and not force:
                continue
            if name.startswith("pf_user_plugin_"):
                # 动态 backend.py 用临时模块名加载，importlib.reload 找不到 spec；
                # 移除缓存，下一次 /api/plugin 调用会按当前文件重新加载。
                sys.modules.pop(name, None)
                _PLUGIN_MODULE_MTIMES.pop(name, None)
                continue
            try:
                cache_dir = path.parent / "__pycache__"
                if cache_dir.is_dir():
                    for cached in cache_dir.glob(f"{path.stem}.*.pyc"):
                        cached.unlink(missing_ok=True)
                importlib.reload(module)
                _PLUGIN_MODULE_MTIMES[name] = signature
            except Exception:
                traceback.print_exc()


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------
def _settings_path() -> Path:
    return app_data_dir() / "settings.json"


def load_settings() -> dict:
    try:
        return json.loads(_settings_path().read_text(encoding="utf-8-sig"))
    except Exception:
        return {}


def save_settings(data: dict) -> None:
    path = _settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temp, path)


# ---------------------------------------------------------------------------
# NCM
# ---------------------------------------------------------------------------
def _ncm_convert(job: Job, body: dict) -> dict:
    from ncm_core import NcmError, convert_one  # noqa: PLC0415

    files = [str(p) for p in (body.get("files") or []) if p]
    output = str(body.get("output_dir") or "")
    naming = str(body.get("naming") or "{artist} - {title}")
    lyrics = bool(body.get("embed_lyrics", True))
    if not files:
        raise ValueError("请先添加 .ncm 文件")
    if not output:
        raise ValueError("请选择输出目录")
    Path(output).mkdir(parents=True, exist_ok=True)
    ok = 0
    failed = 0
    last_output = ""
    total = max(1, len(files))
    for index, path in enumerate(files):
        if job.cancel_event.is_set():
            raise CancelledJob()
        name = Path(path).name
        job.set_progress(int(index / total * 100), f"正在处理 {index + 1}/{len(files)} · {name}")
        job.log(f"开始：{name}")
        try:
            result = convert_one(
                path, output, naming=naming, embed_lyrics=lyrics,
                progress=lambda text, n=name: job.log(f"  · {n} {text}"),
            )
        except NcmError as exc:
            failed += 1
            job.log(f"失败：{name} — {exc}")
        except Exception as exc:  # noqa: BLE001
            failed += 1
            job.log(f"失败：{name} — 未预期错误：{exc}")
        else:
            ok += 1
            last_output = str(result.get("output") or "")
            job.log(f"完成：{Path(last_output).name}")
        job.set_progress(int((index + 1) / total * 100), f"已处理 {index + 1}/{len(files)}")
    return {"ok": ok, "failed": failed, "last_output": last_output, "total": len(files)}


# ---------------------------------------------------------------------------
# Bilibili
# ---------------------------------------------------------------------------
BV_RE = re.compile(r"BV[0-9A-Za-z]{10}")
AV_RE = re.compile(r"av\d+", re.IGNORECASE)
HOSTS = ("bilibili.com", "b23.tv", "bili2233.cn")


class BiliCancelled(Exception):
    pass


def normalize_bilibili_url(raw: str) -> str:
    text = str(raw or "").strip()
    found = re.search(r"https?://[^\s<>\"']+", text)
    if found:
        text = found.group(0).rstrip("，。；、,.);）")
    if BV_RE.fullmatch(text):
        return f"https://www.bilibili.com/video/{text}"
    if AV_RE.fullmatch(text):
        return f"https://www.bilibili.com/video/{text.lower()}"
    if not re.match(r"^https?://", text, re.IGNORECASE):
        if text.lower().startswith(("b23.tv/", "bili2233.cn/")):
            text = "https://" + text
        else:
            raise ValueError("请输入 Bilibili 链接或 BV 号")
    parsed = urllib.parse.urlparse(text)
    if parsed.scheme.lower() not in ("http", "https"):
        raise ValueError("只支持 http / https 链接")
    host = (parsed.hostname or "").lower()
    if not any(host == allowed or host.endswith("." + allowed) for allowed in HOSTS):
        raise ValueError("只支持 bilibili.com / b23.tv 等 B 站链接")
    return text


def _fmt_duration(seconds) -> str:
    try:
        total = int(float(seconds or 0))
    except Exception:
        return "--:--"
    if total <= 0:
        return "--:--"
    hours, rest = divmod(total, 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes:02d}:{secs:02d}"


def _clean_message(exc) -> str:
    text = re.sub(r"\x1b\[[0-9;]*m", "", str(exc or ""))
    return re.sub(r"\s+", " ", text).strip()[:900] or type(exc).__name__


def _ffmpeg_path() -> str:
    try:
        import imageio_ffmpeg  # noqa: PLC0415

        path = imageio_ffmpeg.get_ffmpeg_exe()
        return path if path and Path(path).exists() else ""
    except Exception:
        return ""


class _YtdlpLogger:
    def __init__(self, emit) -> None:
        self.emit = emit

    def debug(self, message) -> None:
        return

    def info(self, message) -> None:
        text = str(message or "").strip()
        if text and not text.startswith("[debug]"):
            self.emit(text[:500])

    def warning(self, message) -> None:
        text = str(message or "").strip()
        if text:
            self.emit("警告：" + text[:500])

    def error(self, message) -> None:
        text = str(message or "").strip()
        if text:
            self.emit("错误：" + text[:500])


def _compact_info(info: dict, source_url: str) -> dict:
    raw_entries = info.get("entries")
    entries: list[dict] = []
    if raw_entries:
        try:
            iterator = list(raw_entries)
        except Exception:
            iterator = []
        for index, entry in enumerate(iterator, 1):
            if not isinstance(entry, dict):
                continue
            url = entry.get("webpage_url") or entry.get("url") or ""
            if not url:
                continue
            entries.append({
                "title": str(entry.get("title") or f"P{index}"),
                "url": str(url), "duration": entry.get("duration"),
                "id": str(entry.get("id") or ""),
            })
            if len(entries) >= 500:
                break
    is_playlist = bool(entries) and (info.get("_type") == "playlist" or len(entries) > 1)
    if not is_playlist:
        entries = []
    description = str(info.get("description") or "").strip()
    if description.lower() in ("-", "none", "null"):
        description = ""
    return {
        "url": source_url,
        "title": str(info.get("title") or "未命名视频"),
        "uploader": str(info.get("uploader") or info.get("channel") or ""),
        "duration": info.get("duration"), "id": str(info.get("id") or ""),
        "description": description[:500], "is_playlist": is_playlist, "entries": entries,
    }


def _is_cookie_error(exc: Exception) -> bool:
    """yt-dlp 读取/复制/解密浏览器 Cookie 数据库失败。"""
    text = str(exc or "").lower()
    return any(
        marker in text
        for marker in (
            "could not copy", "cookies database", "failed to decrypt with dpapi",
            "could not decrypt", "cookie database", "could not find edge",
            "could not find chrome", "could not find firefox",
        )
    )


def _cookie_options(body: dict) -> dict:
    mode = str(body.get("cookie") or "none")
    if mode == "edge":
        return {"cookiesfrombrowser": ("edge",)}
    if mode == "chrome":
        return {"cookiesfrombrowser": ("chrome",)}
    if mode == "firefox":
        return {"cookiesfrombrowser": ("firefox",)}
    if mode == "file":
        path = str(body.get("cookie_file") or "")
        if not path or not Path(path).exists():
            raise ValueError("请选择存在的 cookies.txt 文件")
        return {"cookiefile": path}
    return {}


def _cookie_store_path() -> Path:
    return app_data_dir() / "cookies" / "bilibili.txt"


def _cookie_status() -> dict:
    path = _cookie_store_path()
    return {
        "exists": path.is_file(),
        "path": str(path),
        "size": path.stat().st_size if path.is_file() else 0,
    }


def _import_cookie_file(body: dict) -> dict:
    source = Path(str(body.get("path") or ""))
    if not source.is_file():
        raise ValueError("找不到 cookies.txt 文件")
    raw = source.read_bytes()
    if not raw.strip():
        raise ValueError("cookies.txt 是空文件")
    target = _cookie_store_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(".tmp")
    temporary.write_bytes(raw)
    os.replace(temporary, target)
    return {
        "path": str(target),
        "source": str(source),
        "size": len(raw),
    }


def _bili_parse(job: Job, body: dict) -> dict:
    from yt_dlp import YoutubeDL  # noqa: PLC0415

    url = normalize_bilibili_url(body.get("url", ""))
    options = {
        "quiet": True, "no_warnings": True, "skip_download": True,
        "noplaylist": False, "extract_flat": False,
        "logger": _YtdlpLogger(job.log), "socket_timeout": 20, "retries": 2,
    }
    cookie_options = _cookie_options(body)
    options.update(cookie_options)
    job.log("解析：" + url)
    cookie_fallback = False
    try:
        with YoutubeDL(options) as ydl:
            info = ydl.extract_info(url, download=False)
    except Exception as exc:  # noqa: BLE001
        if cookie_options and _is_cookie_error(exc):
            # 浏览器占用 Cookie 数据库或系统无法解密时，不必关闭浏览器：
            # 自动退回匿名解析，至少保证链接仍然可用。
            cookie_fallback = True
            job.log("读取浏览器 Cookie 失败，已自动改用匿名解析；登录后的高画质可能需要 cookies.txt。")
            for key in cookie_options:
                options.pop(key, None)
            with YoutubeDL(options) as ydl:
                info = ydl.extract_info(url, download=False)
        else:
            raise
    compact = _compact_info(info or {}, url)
    compact["cookie_fallback"] = cookie_fallback
    job.log("解析完成：" + compact.get("title", ""))
    return {"url": url, "info": compact}


def _bili_download(job: Job, body: dict) -> dict:
    from yt_dlp import YoutubeDL  # noqa: PLC0415
    from yt_dlp.utils import DownloadError  # noqa: PLC0415

    url = normalize_bilibili_url(body.get("url", ""))
    items = body.get("items") or []
    if not items:
        raise ValueError("请至少勾选一个分P / 条目")
    output = str(body.get("output_dir") or "")
    if not output:
        raise ValueError("请选择保存目录")
    Path(output).mkdir(parents=True, exist_ok=True)
    quality = str(body.get("quality") or "bestvideo+bestaudio/best")
    audio_only = quality == "bestaudio/best"
    container = str(body.get("container") or "mp4").lower()
    subtitles = bool(body.get("subtitles", True))
    cover = bool(body.get("cover", False))
    cookie_options = _cookie_options(body)
    total = len(items)
    completed = 0
    for index, item in enumerate(items):
        if job.cancel_event.is_set():
            raise BiliCancelled()
        title = str(item.get("title") or f"条目 {index + 1}")
        job.log(f"[{index + 1}/{total}] 开始：{title}")
        job.set_progress(int(index / total * 100), f"第 {index + 1}/{total} 个 · {title[:36]}")
        last_update = {"time": 0.0}

        def progress_hook(data, idx=index, item_title=title):
            if job.cancel_event.is_set():
                raise BiliCancelled()
            info_dict = data.get("info_dict") or {}
            if info_dict.get("__real_download") is False:
                return
            status = data.get("status")
            if status == "downloading":
                downloaded = data.get("downloaded_bytes") or 0
                total_bytes = data.get("total_bytes") or data.get("total_bytes_estimate") or 0
                percent = 0.0
                if total_bytes:
                    percent = min(99.0, downloaded / total_bytes * 100)
                elif data.get("fragment_count"):
                    percent = min(99.0, (data.get("fragment_index") or 0) / max(1, data.get("fragment_count") or 1) * 100)
                now = time.monotonic()
                if now - last_update["time"] < 0.18 and percent < 99.9:
                    return
                last_update["time"] = now
                job.set_progress(int((idx + percent / 100.0) / max(1, total) * 100),
                                 f"第 {idx + 1}/{total} 个 · {item_title[:30]} · {percent:.0f}%")
            elif status == "finished":
                job.set_progress(int((idx + 1) / max(1, total) * 100),
                                 f"第 {idx + 1}/{total} 个 · 下载完成，准备合并/转码…")

        def postprocessor_hook(data, idx=index):
            if job.cancel_event.is_set():
                raise BiliCancelled()
            if data.get("status") == "started":
                job.set_progress(int((idx + 0.99) / max(1, total) * 100),
                                 f"第 {idx + 1}/{total} 个 · {data.get('postprocessor') or '后处理'} 处理中…")

        options = {
            "quiet": True, "no_warnings": True, "noprogress": True, "noplaylist": True,
            "format": quality,
            "outtmpl": str(Path(output) / "%(title).120s [%(id)s].%(ext)s"),
            "windowsfilenames": True, "trim_file_name": 140,
            "retries": 5, "fragment_retries": 5, "socket_timeout": 20,
            "concurrent_fragment_downloads": 4,
            "logger": _YtdlpLogger(job.log),
            "progress_hooks": [progress_hook], "postprocessor_hooks": [postprocessor_hook],
        }
        if container and not audio_only:
            options["merge_output_format"] = container
        ffmpeg = _ffmpeg_path()
        if ffmpeg:
            options["ffmpeg_location"] = ffmpeg
        if subtitles:
            options.update({
                "writesubtitles": True, "writeautomaticsub": True,
                "subtitleslangs": ["zh-Hans", "zh-CN", "zh-Hant", "zh-TW", "ai-zh"],
                "convertsubtitles": "srt",
            })
        if cover:
            options["writethumbnail"] = True
        options.update(cookie_options)
        try:
            with YoutubeDL(options) as ydl:
                ydl.download([str(item.get("url") or url)])
        except DownloadError as exc:
            if job.cancel_event.is_set():
                raise BiliCancelled() from exc
            if cookie_options and _is_cookie_error(exc):
                # 不要求用户关闭 Edge/Chrome：Cookie 读不到时自动无 Cookie 下载。
                job.log("读取浏览器 Cookie 失败，已自动改用匿名下载；登录后的高画质可能不可用。"
                        "需要登录画质请使用 cookies.txt 文件。")
                for key in cookie_options:
                    options.pop(key, None)
                try:
                    with YoutubeDL(options) as ydl:
                        ydl.download([str(item.get("url") or url)])
                except DownloadError as fallback_exc:
                    if job.cancel_event.is_set():
                        raise BiliCancelled() from fallback_exc
                    raise ValueError(f"第 {index + 1} 个《{title}》失败：{_clean_message(fallback_exc)}") from fallback_exc
            else:
                raise ValueError(f"第 {index + 1} 个《{title}》失败：{_clean_message(exc)}") from exc
        completed += 1
        job.log(f"[{index + 1}/{total}] 完成：{title}")
    return {"count": completed, "items": total, "dir": output}


# ---------------------------------------------------------------------------
# Novel
# ---------------------------------------------------------------------------
def _novel2_parse(job: Job, body: dict) -> dict:
    from novel_v2_dl import (  # noqa: PLC0415
        DownloadOptions, Reporter, SITE_NAMES, _group_by_volume, parse_novel,
    )

    url = str(body.get("url") or "").strip()
    if not url:
        raise ValueError("请先粘贴书籍链接")
    options = DownloadOptions(
        output_dir=Path(body.get("output_dir") or (Path.home() / "Downloads" / "轻小说")),
        images=True, font_size=float(body.get("font_size", 12)), workers=int(body.get("workers", 3)),
        browser=bool(body.get("browser", True)), timeout=25.0, delay=0.3,
        cookie=str(body.get("cookie") or "").strip() or None,
    )
    reporter = Reporter(
        log_callback=job.log,
        progress_callback=lambda done, total, text: job.set_progress(
            int(done / max(1, total) * 100), str(text)
        ),
    )
    job.log("解析：" + url)
    book = parse_novel(url, options, reporter)
    job.log(f"解析完成：《{book.title}》")
    groups = _group_by_volume(book.chapters)
    token = uuid.uuid4().hex[:12]
    BOOKS[token] = book
    volumes = [
        {"index": index, "name": str(volume), "chapters": len(chapters)}
        for index, (volume, chapters) in enumerate(groups)
    ]
    return {
        "token": token, "url": url, "title": book.title, "author": book.author,
        "site": SITE_NAMES.get(book.site, book.site), "description": book.description or "",
        "volume_count": len(groups), "chapter_count": len(book.chapters), "volumes": volumes,
    }


def _novel2_download(job: Job, body: dict) -> dict:
    from novel_v2_dl import DownloadOptions, Reporter, download_novel  # noqa: PLC0415

    token = str(body.get("token") or "")
    book = BOOKS.get(token)
    if book is None:
        raise ValueError("书籍目录已失效，请重新解析")
    indices = [int(i) for i in (body.get("volumes") or [])]
    if not indices:
        raise ValueError("请至少勾选一卷")
    output = str(body.get("output_dir") or "")
    if not output:
        raise ValueError("请选择输出目录")
    options = DownloadOptions(
        output_dir=Path(output), images=bool(body.get("images", True)),
        font_size=float(body.get("font_size", 12)), workers=int(body.get("workers", 3)),
        volume_indices=indices, browser=bool(body.get("browser", True)),
        timeout=25.0, delay=0.3, resume=bool(body.get("resume", False)),
        cookie=str(body.get("cookie") or "").strip() or None,
        cancel_event=job.cancel_event,
    )
    options.output_dir.mkdir(parents=True, exist_ok=True)
    reporter = Reporter(
        log_callback=job.log,
        progress_callback=lambda done, total, text: job.set_progress(
            int(done / max(1, total) * 100), str(text)
        ),
    )
    result = download_novel(str(body.get("url") or book.source_url), options, reporter, prepared_book=book)
    return {
        "paths": [str(p) for p in result.paths],
        "volumes": len(result.volumes), "chapter_count": result.chapter_count,
        "image_count": result.image_count, "elapsed": round(result.elapsed, 1),
    }


def _novel3_parse(job: Job, body: dict) -> dict:
    from novel_v3_dl import V3Error, book_public, fetch_book  # noqa: PLC0415

    query = str(body.get("query") or body.get("url") or "").strip()
    if not query:
        raise ValueError("请输入书名、pathWord 或书籍链接")
    job.log("解析：" + query)
    book = fetch_book(query)
    token = uuid.uuid4().hex[:12]
    BOOKS3[token] = book
    result = book_public(book)
    result.update({"token": token, "url": query})
    job.log(f"解析完成：《{book.title}》 · {book.volume_count} 卷 · {book.chapter_count} 章")
    return result


def _novel3_download(job: Job, body: dict) -> dict:
    from novel_v3_dl import V3Error, download_book  # noqa: PLC0415

    class Reporter:
        def log(self, message: Any) -> None:
            job.log(message)

        def debug(self, message: Any) -> None:
            return None

        def progress(self, done: int, total: int, text: str = "") -> None:
            job.set_progress(int(done / max(1, total) * 100), str(text))

    token = str(body.get("token") or "")
    book = BOOKS3.get(token)
    if book is None:
        raise ValueError("书籍目录已失效，请重新解析")
    indices = [int(i) for i in (body.get("volumes") or [])]
    output = str(body.get("output_dir") or "")
    if not output:
        raise ValueError("请选择输出目录")
    reporter = Reporter()
    result = download_book(
        book,
        indices,
        Path(output),
        font_size=float(body.get("font_size", 12)),
        images=bool(body.get("images", True)),
        resume=bool(body.get("resume", False)),
        cancel_event=job.cancel_event,
        reporter=reporter,
        progress=reporter.progress,
    )
    job.log(
        f"全部完成：{result['volumes']} 卷，{result['chapter_count']} 章，"
        f"{result['image_count']} 张插图"
    )
    return result


# ---------------------------------------------------------------------------
# Markdown
# ---------------------------------------------------------------------------
def _markdown_load(body: dict) -> dict:
    import html as html_lib  # noqa: PLC0415
    import markdown  # noqa: PLC0415

    path = Path(str(body.get("path") or ""))
    if not path.is_file():
        raise ValueError("文件不存在")
    raw = path.read_bytes()
    text = ""
    encoding = "utf-8"
    for candidate in ("utf-8-sig", "utf-8", "gb18030", "utf-16", "latin-1"):
        try:
            text = raw.decode(candidate)
            encoding = candidate
            break
        except Exception:
            continue
    if text.startswith("\ufeff"):
        text = text[1:]
    try:
        body_html = markdown.markdown(text, extensions=["extra", "sane_lists", "toc"], output_format="html5")
    except Exception as exc:  # noqa: BLE001
        body_html = f"<p>Markdown 渲染失败：{html_lib.escape(str(exc))}</p>"
    base_dir = path.parent

    def replace_image(match):
        src = match.group(1)
        if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", src) or src.startswith("#"):
            return match.group(0)
        candidate = (base_dir / urllib.parse.unquote(src)).resolve()
        return 'src="' + candidate.as_uri() + '"'

    body_html = re.sub(r'src="([^"]+)"', replace_image, body_html)
    headings: list[dict] = []
    for match in re.finditer(r"<h([1-6])([^>]*)>(.*?)</h\1>", body_html, flags=re.S):
        level, attrs, title = match.group(1), match.group(2), match.group(3)
        plain = re.sub(r"<[^>]+>", "", title).strip()
        id_match = re.search(r'id="([^"]+)"', attrs)
        headings.append({
            "level": int(level), "title": plain,
            "id": id_match.group(1) if id_match else "",
        })
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
    words = len(re.findall(r"[A-Za-z0-9]+", text))
    return {
        "path": str(path), "text": text, "html": body_html, "encoding": encoding,
        "headings": headings, "chars": cjk + words, "heading_count": len(headings),
    }


# ---------------------------------------------------------------------------
# Disk cleaner
# ---------------------------------------------------------------------------
def _disk_scan(job: Job, _body: dict) -> dict:
    dc = _load_disk_cleaner()
    job.set_progress(10, "正在扫描 C 盘清理项…")
    results = dc.scan_categories(dc.build_categories(), job.cancel_event)
    job.set_progress(100, "扫描完成")
    return {"items": results}


def _disk_clean(job: Job, body: dict) -> dict:
    dc = _load_disk_cleaner()
    wanted = set(body.get("keys") or [])
    categories = [c for c in dc.build_categories() if c.key in wanted]
    if not categories:
        raise ValueError("请先选择要清理的类别")
    freed = deleted = skipped = 0
    total = len(categories)
    for index, category in enumerate(categories):
        if job.cancel_event.is_set():
            raise CancelledJob()
        job.set_progress(int(index / max(1, total) * 100), f"正在清理：{category.name}")
        job.log(f"清理：{category.name}")
        if category.action == "recycle":
            amount, ok, error = dc._empty_recycle()
            if ok:
                freed += amount
                job.log(f"  已清空回收站（{dc.fmt_size(amount)}）")
            else:
                job.log(f"  回收站清理失败：{error}")
            continue
        for target in category.targets:
            if job.cancel_event.is_set():
                raise CancelledJob()
            try:
                got, count, bad = dc.delete_target(
                    target, category.min_age_hours, category.remove_root,
                    job.cancel_event, job.log,
                )
                freed += got
                deleted += count
                skipped += bad
            except Exception as exc:  # noqa: BLE001
                if type(exc).__name__ == "Cancelled":
                    raise CancelledJob() from exc
                job.log(f"  · 处理 {target} 失败：{type(exc).__name__}: {exc}")
        job.log(f"  完成：累计释放 {dc.fmt_size(freed)}")
    return {"freed": freed, "deleted": deleted, "skipped": skipped}


# ---------------------------------------------------------------------------
# Stem separator
# ---------------------------------------------------------------------------
def _stem_environment() -> dict:
    engine = _load_audio()
    return {"engine": engine.find_engine_python(), "torch_home": engine.find_torch_home()}


def _stem_separate(job: Job, body: dict) -> dict:
    engine = _load_audio()
    source = str(body.get("source") or "")
    if not source or not Path(source).is_file():
        raise ValueError("请先选择一个音频文件")
    output_base = str(body.get("output_dir") or "")
    if not output_base:
        raise ValueError("请选择输出目录")
    target = Path(output_base)
    if bool(body.get("subfolder", False)):
        base_name = re.sub(r'[<>:"/\\|?*]+', "_", Path(source).stem) or "audio"
        candidate = target / base_name
        n = 2
        while candidate.exists():
            candidate = target / f"{base_name}-{n}"
            n += 1
        target = candidate
    target.mkdir(parents=True, exist_ok=True)
    mode = str(body.get("mode") or "quick")
    model = str(body.get("model") or "htdemucs")
    make_mp3 = bool(body.get("make_mp3", False))
    if mode == "demucs":
        engine_py = str(body.get("engine") or engine.find_engine_python())
        if not engine_py:
            raise ValueError("缺少 Demucs 引擎，请选择引擎或切换为快速分离")
    started = time.time()
    holder: dict[str, Any] = {}

    def cancel_hook() -> None:
        proc = holder.get("process")
        if proc is not None and proc.poll() is None:
            try:
                proc.terminate()
            except Exception:
                pass

    job.cancel_hook = cancel_hook
    if mode == "demucs":
        result = engine.run_demucs(
            source, target, engine_py, model=model, torch_home=str(body.get("torch_home") or engine.find_torch_home()),
            progress=job.set_progress, log=job.log, cancel=job.cancel_event, process_holder=holder,
        )
    else:
        result = engine.separate_quick(
            source, target, progress=job.set_progress, log=job.log, cancel=job.cancel_event,
        )
    if make_mp3:
        job.set_progress(97, "正在导出 MP3…")
        mp3_files: dict[str, str] = {}
        for key, name in dict(result.get("files", {})).items():
            if not str(name).lower().endswith(".wav"):
                continue
            source_wav = target / name
            if engine.to_mp3(source_wav, source_wav.with_suffix(".mp3")):
                mp3_files[key] = source_wav.with_suffix(".mp3").name
        result["mp3"] = mp3_files
    result["elapsed"] = round(time.time() - started, 1)
    files = {}
    for key, name in dict(result.get("files", {})).items():
        files[key] = {"name": name, "path": str((target / name).resolve())}
    result["files"] = files
    result["dir"] = str(target.resolve())
    return result


# ---------------------------------------------------------------------------
# HTTP server
# ---------------------------------------------------------------------------
def _make_handler():
    class Handler(BaseHTTPRequestHandler):
        server_version = "PluginForgeBackend/1.0"

        def log_message(self, *args) -> None:  # silence default logging
            return

        def _cors(self) -> None:
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, X-PF-Token")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")

        def _send_json(self, status: int, data: Any) -> None:
            raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self._cors()
            self.end_headers()
            self.wfile.write(raw)

        def _authorized(self, query: dict) -> bool:
            if not TOKEN:
                return True
            supplied = self.headers.get("X-PF-Token", "") or (query.get("token", [""])[0])
            return secrets.compare_digest(supplied, TOKEN)

        def do_OPTIONS(self) -> None:  # noqa: N802
            self.send_response(204)
            self._cors()
            self.end_headers()

        def do_GET(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlparse(self.path)
            query = urllib.parse.parse_qs(parsed.query)
            if not self._authorized(query):
                return self._send_json(403, {"error": "forbidden"})
            path = parsed.path
            if path == "/api/health":
                return self._send_json(200, {
                    "ok": True, "app": "PluginForge", "version": APP_VERSION,
                    "data_dir": str(app_data_dir()),
                })
            if path == "/api/bot-console/state":
                try:
                    return self._send_json(200, _bot_console().state())
                except Exception as exc:  # noqa: BLE001
                    return self._send_json(500, {"error": str(exc)})
            if path == "/api/bot-console/log":
                kind = (query.get("kind") or ["astrbot"])[0]
                try:
                    lines = int((query.get("lines") or ["200"])[0])
                except ValueError:
                    lines = 200
                try:
                    return self._send_json(200, _bot_console().read_log(kind, lines))
                except Exception as exc:  # noqa: BLE001
                    return self._send_json(500, {"error": str(exc)})
            if path == "/api/settings":
                return self._send_json(200, load_settings())
            if path == "/api/cookies/bilibili":
                return self._send_json(200, _cookie_status())
            if path == "/api/disk/state":
                usage = shutil.disk_usage("C:/")
                return self._send_json(200, {"free": usage.free, "total": usage.total, "used": usage.used})
            if path == "/api/stem/environment":
                try:
                    return self._send_json(200, _stem_environment())
                except Exception as exc:  # noqa: BLE001
                    return self._send_json(500, {"error": str(exc)})
            if path.startswith("/api/job/"):
                job = JOBS.get(path.rsplit("/", 1)[-1])
                if job is None:
                    return self._send_json(404, {"error": "job not found"})
                return self._send_json(200, job.public())
            return self._send_json(404, {"error": "not found"})

        def do_POST(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlparse(self.path)
            query = urllib.parse.parse_qs(parsed.query)
            if not self._authorized(query):
                return self._send_json(403, {"error": "forbidden"})
            length = int(self.headers.get("Content-Length") or 0)
            try:
                body = json.loads(self.rfile.read(length) or b"{}")
            except Exception:
                body = {}
            path = parsed.path
            try:
                if path == "/api/plugins/reload":
                    try:
                        _reload_changed_plugin_modules(force=True)
                    except Exception:
                        pass
                    return self._send_json(200, {"ok": True})
                if path == "/api/settings":
                    with SETTINGS_LOCK:
                        data = load_settings()
                        data.update(body or {})
                        save_settings(data)
                    return self._send_json(200, data)
                if path == "/api/cookies/import":
                    return self._send_json(200, _import_cookie_file(body))
                if path == "/api/ncm/convert":
                    job = start_job("ncm", lambda j: _ncm_convert(j, body))
                    return self._send_json(200, {"job": job.id})
                if path == "/api/bili/parse":
                    job = start_job("bili-parse", lambda j: _bili_parse(j, body))
                    return self._send_json(200, {"job": job.id})
                if path == "/api/bili/download":
                    job = start_job("bili-download", lambda j: _bili_download(j, body))
                    return self._send_json(200, {"job": job.id})
                if path == "/api/novel2/parse":
                    job = start_job("novel2-parse", lambda j: _novel2_parse(j, body))
                    return self._send_json(200, {"job": job.id})
                if path == "/api/novel2/download":
                    job = start_job("novel2-download", lambda j: _novel2_download(j, body))
                    return self._send_json(200, {"job": job.id})
                if path == "/api/novel3/parse":
                    job = start_job("novel3-parse", lambda j: _novel3_parse(j, body))
                    return self._send_json(200, {"job": job.id})
                if path == "/api/novel3/download":
                    job = start_job("novel3-download", lambda j: _novel3_download(j, body))
                    return self._send_json(200, {"job": job.id})
                if path == "/api/markdown/load":
                    return self._send_json(200, _markdown_load(body))
                if path == "/api/disk/scan":
                    job = start_job("disk-scan", lambda j: _disk_scan(j, body))
                    return self._send_json(200, {"job": job.id})
                if path == "/api/disk/clean":
                    job = start_job("disk-clean", lambda j: _disk_clean(j, body))
                    return self._send_json(200, {"job": job.id})
                if path == "/api/stem/separate":
                    job = start_job("stem", lambda j: _stem_separate(j, body))
                    return self._send_json(200, {"job": job.id})
                if path == "/api/stem/probe":
                    source = str(body.get("source") or "")
                    if not source or not Path(source).is_file():
                        return self._send_json(400, {"error": "文件不存在"})
                    return self._send_json(200, _load_audio().probe_audio(source))
                if path == "/api/bot-console/action":
                    action = str((body or {}).get("action") or "").strip()
                    if action not in ("start", "stop", "restart"):
                        return self._send_json(400, {"error": "未知操作"})
                    job = start_job("bot-console", lambda j: _bot_console_action(j, body))
                    return self._send_json(200, {"job": job.id})
                if path.startswith("/api/job/") and path.endswith("/cancel"):
                    job = JOBS.get(path.split("/")[3])
                    if job is None:
                        return self._send_json(404, {"error": "job not found"})
                    job.cancel()
                    return self._send_json(200, {"ok": True})
                if path.startswith("/api/plugin/"):
                    parts = [part for part in path.split("/") if part]
                    if len(parts) != 4:
                        return self._send_json(404, {"error": "not found"})
                    _, _, plugin_dir_name, action = parts
                    if (
                        not re.fullmatch(r"[A-Za-z0-9_.-]+", plugin_dir_name)
                        or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", action)
                    ):
                        return self._send_json(400, {"error": "非法插件请求"})
                    plugin_dir_name = _resolve_dynamic_plugin_dir_name(plugin_dir_name)
                    module = _load_dynamic_plugin_backend(plugin_dir_name)
                    handler = getattr(module, action, None)
                    if not callable(handler):
                        return self._send_json(404, {"error": f"插件没有操作：{action}"})
                    job = start_job(f"{plugin_dir_name}-{action}", lambda j, h=handler: h(j, body))
                    return self._send_json(200, {"job": job.id})
                if path == "/api/shutdown":
                    threading.Thread(target=lambda: (time.sleep(0.2), self.server.shutdown()), daemon=True).start()
                    return self._send_json(200, {"ok": True})
                return self._send_json(404, {"error": "not found"})
            except Exception as exc:  # noqa: BLE001
                traceback.print_exc()
                return self._send_json(500, {"error": str(exc) or type(exc).__name__})

    return Handler


def run_backend(argv: list[str] | None = None) -> int:
    global TOKEN
    argv = list(argv if argv is not None else sys.argv)
    port = 0
    if "--port" in argv:
        try:
            port = int(argv[argv.index("--port") + 1])
        except Exception:
            port = 0
    TOKEN = secrets.token_urlsafe(24)
    server = ThreadingHTTPServer(("127.0.0.1", port), _make_handler())
    info = {"event": "ready", "port": server.server_port, "token": TOKEN}
    print(json.dumps(info), flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0
