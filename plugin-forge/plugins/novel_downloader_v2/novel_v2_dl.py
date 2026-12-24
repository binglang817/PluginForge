#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
轻小说下载器：从 wenku8 / linovelib 抓取小说正文与插图，生成 DOCX（黑体 11pt、内嵌插图）。

仅使用 Python 标准库。建议 Python 3.9+。
个人备份、试读用途；请支持正版。
"""

from __future__ import annotations

import argparse
import datetime as _dt
import gzip
import hashlib
import html as _html
import http.client
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
import zipfile
import zlib
from base64 import b64encode
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Callable, Iterable, Optional
from urllib.error import HTTPError, URLError
from urllib.parse import quote, unquote, urljoin, urlparse
from urllib.request import Request

from novel_v2_docx_writer import DEFAULT_FONT_SIZE, FONT_NAME, build_docx

APP_NAME = "轻小说下载器"
APP_VERSION = "2.9.0"
DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)

SITE_HOSTS = {
    "wenku8": [
        "https://www.wenku8.com",
        "https://www.wenku8.cc",
        "https://www.wenku8.net",
    ],
    "linovelib": [
        "https://www.linovelib.com",
        "https://www.bilinovel.com",
        "https://tw.linovelib.com",
        "https://w.linovelib.com",
    ],
}

SITE_NAMES = {"wenku8": "轻小说文库（wenku8）", "linovelib": "哔哩轻小说（linovelib）"}


def settings_path() -> Path:
    """用户级配置文件：%APPDATA%\\NovelDownloader\\settings.json。"""
    base = os.environ.get("APPDATA")
    root = Path(base) if base else Path.home() / ".config"
    return root / "NovelDownloader" / "settings.json"


def load_settings() -> dict[str, Any]:
    path = settings_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_settings(settings: dict[str, Any]) -> None:
    path = settings_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix(".tmp")
        temp.write_text(
            json.dumps(settings, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        os.replace(temp, path)
    except Exception:
        pass


def remember_output_dir(output_dir: str) -> None:
    value = str(output_dir or "").strip()
    if not value:
        return
    settings = load_settings()
    settings["output_dir"] = str(Path(value).expanduser())
    save_settings(settings)

VOID_TAGS = {
    "area", "base", "br", "col", "embed", "hr", "img", "input",
    "link", "meta", "param", "source", "track", "wbr",
}
BLOCK_TAGS = {
    "p", "div", "section", "article", "h1", "h2", "h3", "h4", "h5",
    "h6", "li", "ul", "ol", "blockquote", "tr", "table", "figure",
    "figcaption", "pre",
}
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg", ".avif"}
MAX_IMAGE_BYTES = 40 * 1024 * 1024
MAX_CHAPTER_PAGES = 50


# ---------------------------------------------------------------------------
# 异常与输出
# ---------------------------------------------------------------------------


class DownloadError(Exception):
    """可向用户展示的下载错误。"""


class DownloadCancelled(Exception):
    """用户按下停止按钮时中断当前下载任务。"""


class FetchError(DownloadError):
    pass


class NotFoundError(FetchError):
    pass


class ChallengeError(FetchError):
    """命中 Cloudflare 人机验证或被拒绝。"""


class ChapterContentError(DownloadError):
    pass


class ChapterIncompleteError(ChapterContentError):
    """镜像限流导致页面正文被截断，不能退回会返回更少正文的旧路径。"""


@dataclass
class Reporter:
    verbose: bool = False
    log_callback: Optional[Callable[[str], None]] = None
    progress_callback: Optional[Callable[[int, int, str], None]] = None
    _lock: Any = field(default_factory=threading.Lock, init=False, repr=False)

    def log(self, message: str) -> None:
        text = str(message)
        with self._lock:
            if self.log_callback:
                try:
                    self.log_callback(text)
                except Exception:
                    pass
            else:
                try:
                    print(text, flush=True)
                except Exception:
                    pass

    def debug(self, message: str) -> None:
        if self.verbose:
            self.log("  · " + str(message))

    def progress(self, done: int, total: int, label: str = "") -> None:
        if self.progress_callback:
            with self._lock:
                try:
                    self.progress_callback(done, total, label)
                except Exception:
                    pass


# ---------------------------------------------------------------------------
# HTTP 层
# ---------------------------------------------------------------------------


def _decompress(data: bytes, content_encoding: str) -> bytes:
    encoding = (content_encoding or "").lower().strip()
    if not encoding or encoding == "identity":
        return data
    if "gzip" in encoding:
        try:
            return gzip.decompress(data)
        except OSError:
            return data
    if "deflate" in encoding:
        try:
            return zlib.decompress(data)
        except zlib.error:
            try:
                return zlib.decompress(data, -zlib.MAX_WBITS)
            except zlib.error:
                return data
    if "br" in encoding:
        try:
            import brotli  # type: ignore

            return brotli.decompress(data)
        except Exception:
            return data
    return data


def _looks_like_challenge(text: str) -> bool:
    if not text:
        return False
    sample = text[:20000].lower()
    markers = (
        "cf-error-details",
        "attention required! | cloudflare",
        "just a moment...",
        "<title>just a moment",
        "sorry, you have been blocked",
        "window._cf_chl_opt",
        "enable javascript and cookies to continue",
        "checking your browser before accessing",
    )
    return any(marker in sample for marker in markers)


def _charset_from_headers(headers: dict[str, str]) -> Optional[str]:
    content_type = headers.get("Content-Type") or headers.get("content-type") or ""
    match = re.search(r"charset\s*=\s*[\"']?([\w-]+)", content_type, re.I)
    return match.group(1) if match else None


def decode_html(data: bytes, headers: dict[str, str], hint: Optional[str] = None) -> str:
    if data.startswith(b"\xef\xbb\xbf"):
        return data[3:].decode("utf-8", errors="replace")
    if data.startswith(b"\xff\xfe"):
        return data[2:].decode("utf-16-le", errors="replace")
    if data.startswith(b"\xfe\xff"):
        return data[2:].decode("utf-16-be", errors="replace")

    candidates: list[str] = []
    header_charset = _charset_from_headers(headers)
    meta_match = re.search(
        br"charset\s*=\s*[\"']?([A-Za-z0-9_-]+)", data[:8192], re.I
    )
    meta_charset = meta_match.group(1).decode("ascii", "ignore") if meta_match else None

    for item in (header_charset, meta_charset, hint, "utf-8", "gb18030", "big5"):
        if not item:
            continue
        item = item.lower()
        if item in ("gb2312", "gbk"):
            item = "gb18030"
        if item not in candidates:
            candidates.append(item)

    for encoding in candidates:
        try:
            text = data.decode(encoding)
        except (UnicodeDecodeError, LookupError):
            continue
        if text.count("\ufffd") <= max(1, len(text) // 1000):
            return text
    return data.decode(candidates[0] if candidates else "utf-8", errors="replace")


def _cookie_for_host(name: str, value: str, host: str) -> Any:
    from http.cookiejar import Cookie

    secure = True
    return Cookie(
        version=0,
        name=name,
        value=value,
        port=None,
        port_specified=False,
        domain=host,
        domain_specified=True,
        domain_initial_dot=False,
        path="/",
        path_specified=True,
        secure=secure,
        expires=None,
        discard=True,
        comment=None,
        comment_url=None,
        rest={},
        rfc2109=False,
    )


class _HostLimiter:
    """跨线程共享的主机级令牌桶：并发线程共享同一配额，避免把站点打成 429。"""

    def __init__(self, rate: float, burst: Optional[float] = None) -> None:
        self._rate = max(0.5, float(rate))
        self._burst = max(1.0, float(burst if burst is not None else rate))
        self._tokens = self._burst
        self._last = time.monotonic()
        self._lock = threading.Lock()

    def acquire(self) -> None:
        while True:
            with self._lock:
                now = time.monotonic()
                self._tokens = min(
                    self._burst, self._tokens + (now - self._last) * self._rate
                )
                self._last = now
                if self._tokens >= 1.0:
                    self._tokens -= 1.0
                    return
                wait = (1.0 - self._tokens) / self._rate
            time.sleep(min(0.25, max(0.005, wait)))

    def slow_down(self, factor: float = 0.5) -> None:
        with self._lock:
            self._rate = max(1.0, self._rate * factor)


def _rps_from_env(name: str, fallback: float) -> float:
    raw = os.environ.get(name)
    if not raw:
        return fallback
    try:
        value = float(raw)
    except ValueError:
        return fallback
    return value if value > 0 else fallback


# 默认每秒请求数。抓正文与抓插图分开口径；突发额度压小一点，
# 避免一次性把一批请求砸给 CDN 触发限速（反而更慢）。
TEXT_RPS = _rps_from_env("NOVEL_DL_TEXT_RPS", 8.0)
IMAGE_RPS = _rps_from_env("NOVEL_DL_IMAGE_RPS", 8.0)

_LIMITERS: dict[str, _HostLimiter] = {}
_LIMITERS_LOCK = threading.Lock()


def _host_limiter(host: str, binary: bool) -> _HostLimiter:
    key = f"{host}|{'img' if binary else 'txt'}"
    limiter = _LIMITERS.get(key)
    if limiter is not None:
        return limiter
    with _LIMITERS_LOCK:
        limiter = _LIMITERS.get(key)
        if limiter is None:
            rate = IMAGE_RPS if binary else TEXT_RPS
            limiter = _HostLimiter(rate, burst=max(2.0, rate / 2.0))
            _LIMITERS[key] = limiter
        return limiter


class HttpClient:
    """带 Cookie、连接复用、主机限速、重试和 Cloudflare 识别的 HTTP 客户端。

    每个线程持有自己的实例；连接按 (scheme, host, port) 复用，省掉重复的
    TCP/TLS 握手，这是整本书下载提速的主要来源。
    """

    def __init__(
        self,
        timeout: float = 25.0,
        delay: float = 0.45,
        proxy: Optional[str] = None,
        cookie: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> None:
        self.timeout = max(5.0, float(timeout))
        self.delay = max(0.0, float(delay))
        self.user_agent = user_agent or DEFAULT_UA
        self.proxy = (proxy or "").strip() or None
        self._proxy = urlparse(self.proxy) if self.proxy else None
        self._connections: dict[tuple[str, str, int], Any] = {}
        self._jar: Any = None
        try:
            from http.cookiejar import CookieJar

            self._jar = CookieJar()
        except Exception:
            self._jar = None
        if cookie and self._jar is not None:
            self._load_cookie_string(cookie)

    def _load_cookie_string(self, cookie: str) -> None:
        pairs: list[tuple[str, str]] = []
        for part in re.split(r"[;\n]+", cookie):
            part = part.strip()
            if not part or "=" not in part:
                continue
            name, value = part.split("=", 1)
            if name.strip():
                pairs.append((name.strip(), value.strip()))
        if not pairs:
            return
        hosts: set[str] = set()
        for site_hosts in SITE_HOSTS.values():
            for base in site_hosts:
                host = urlparse(base).hostname
                if host:
                    hosts.add(host)
        for host in hosts:
            for name, value in pairs:
                try:
                    self._jar.set_cookie(_cookie_for_host(name, value, host))
                except Exception:
                    pass

    def _proxy_auth_header(self) -> Optional[str]:
        if not self._proxy or not self._proxy.username:
            return None
        user = unquote(self._proxy.username)
        password = unquote(self._proxy.password or "")
        token = b64encode(f"{user}:{password}".encode("utf-8")).decode("ascii")
        return "Basic " + token

    def _new_connection(self, scheme: str, host: str, port: int) -> Any:
        proxy = self._proxy
        if scheme == "https":
            if proxy and proxy.hostname:
                tunnel = http.client.HTTPSConnection(
                    proxy.hostname, proxy.port or 3128, timeout=self.timeout
                )
                auth = self._proxy_auth_header()
                tunnel.set_tunnel(
                    host, port, {"Proxy-Authorization": auth} if auth else None
                )
                return tunnel
            return http.client.HTTPSConnection(host, port, timeout=self.timeout)
        endpoint_host, endpoint_port = (
            (proxy.hostname, proxy.port or 3128) if proxy and proxy.hostname else (host, port)
        )
        return http.client.HTTPConnection(
            endpoint_host, endpoint_port, timeout=self.timeout
        )

    def _connection(self, scheme: str, host: str, port: int) -> Any:
        key = (scheme, host, port)
        connection = self._connections.get(key)
        if connection is None:
            connection = self._new_connection(scheme, host, port)
            self._connections[key] = connection
        return connection

    def _drop(self, scheme: str, host: str, port: int) -> None:
        connection = self._connections.pop((scheme, host, port), None)
        if connection is not None:
            try:
                connection.close()
            except Exception:
                pass

    def close(self) -> None:
        for key in list(self._connections):
            self._drop(*key)

    def _request_headers(self, referer: Optional[str], binary: bool = False) -> dict[str, str]:
        headers = {
            "User-Agent": self.user_agent,
            "Accept": (
                "image/avif,image/webp,image/apng,image/svg+xml,image/*,*/*;q=0.8"
                if binary
                else "text/html,application/xhtml+xml,application/xml;q=0.9,"
                "image/avif,image/webp,*/*;q=0.8"
            ),
            "Accept-Language": "zh-CN,zh;q=0.9,zh-TW;q=0.8,en;q=0.6",
            "Accept-Encoding": "gzip, deflate",
            "Connection": "keep-alive",
            "Upgrade-Insecure-Requests": "1",
        }
        if referer:
            headers["Referer"] = referer
        return headers

    def _send(
        self, url: str, headers: dict[str, str]
    ) -> tuple[int, dict[str, str], bytes]:
        parts = urlparse(url)
        scheme = (parts.scheme or "https").lower()
        host = parts.hostname or ""
        if not host:
            raise FetchError(f"无效链接：{url}")
        port = parts.port or (443 if scheme == "https" else 80)
        target = (parts.path or "/") + (("?" + parts.query) if parts.query else "")
        # 保留已有转义，只把中文/空格等 http.client 不接受的原样字符编码掉
        target = quote(target, safe="/%?=&#:@!$'()*+,;~[]")
        if self._proxy and scheme == "http":
            target = url

        request = Request(url, headers=headers, method="GET")
        if self._jar is not None:
            try:
                self._jar.add_cookie_header(request)
            except Exception:
                pass
        send_headers = dict(request.headers)
        send_headers.update(request.unredirected_hdrs)
        if self._proxy and scheme == "http":
            auth = self._proxy_auth_header()
            if auth:
                send_headers["Proxy-Authorization"] = auth

        last_error: Optional[BaseException] = None
        for attempt in range(2):
            connection = self._connection(scheme, host, port)
            try:
                connection.request("GET", target, headers=send_headers)
                response = connection.getresponse()
                status = int(response.status)
                response_headers = {str(k): str(v) for k, v in response.getheaders()}
                if self._jar is not None:
                    try:
                        self._jar.extract_cookies(response, request)
                    except Exception:
                        pass
                body = response.read()
                will_close = bool(getattr(response, "will_close", False))
                response.close()
            except (http.client.HTTPException, OSError) as exc:
                last_error = exc
                # 复用到一条已被服务器关闭的空闲连接时换新连接重试一次
                self._drop(scheme, host, port)
                if attempt == 0:
                    continue
                break
            if will_close:
                self._drop(scheme, host, port)
            return status, response_headers, body
        raise FetchError(f"网络请求失败：{url}（{last_error}）")

    def _follow(
        self, url: str, headers: dict[str, str], binary: bool
    ) -> tuple[int, dict[str, str], bytes, str]:
        current = url
        for _hop in range(6):
            host = urlparse(current).hostname or ""
            _host_limiter(host, binary).acquire()
            status, response_headers, body = self._send(current, headers)
            location = (
                response_headers.get("Location")
                or response_headers.get("location")
                or ""
            )
            if status in (301, 302, 303, 307, 308) and location:
                current = urljoin(current, location)
                continue
            return status, response_headers, body, current
        raise FetchError(f"重定向次数过多：{url}")

    def fetch(
        self,
        url: str,
        referer: Optional[str] = None,
        binary: bool = False,
        retries: int = 1,
    ) -> tuple[bytes, str, dict[str, str]]:
        last_error: Optional[BaseException] = None
        for attempt in range(max(0, retries) + 1):
            try:
                status, headers, body, final_url = self._follow(
                    url, self._request_headers(referer, binary=binary), binary
                )
            except ChallengeError:
                raise
            except FetchError as exc:
                last_error = exc
                if attempt < retries:
                    time.sleep(1.0 * (attempt + 1))
                    continue
                raise
            data = _decompress(body, headers.get("Content-Encoding", ""))
            probe = "" if binary else data[:30000].decode("utf-8", errors="ignore")
            if status in (404, 410):
                raise NotFoundError(f"页面不存在（404）：{url}")
            challenged = bool(probe) and _looks_like_challenge(probe)
            if status in (403, 503) or challenged:
                raise ChallengeError(f"HTTP {status}：站点拒绝访问")
            if status == 429:
                last_error = FetchError("请求过于频繁（HTTP 429）")
                _host_limiter(urlparse(url).hostname or "", binary).slow_down()
            elif status >= 400:
                last_error = FetchError(f"HTTP {status}：{url}")
            else:
                return data, final_url, headers
            if attempt < retries:
                time.sleep(1.5 * (attempt + 1))
        if isinstance(last_error, DownloadError):
            raise last_error
        raise FetchError(f"网络请求失败：{url}（{last_error}）")


class SiteClient:
    """在站点主域名与可用镜像之间自动切换。"""

    def __init__(self, site: str, http: HttpClient, reporter: Reporter) -> None:
        self.site = site
        self.http = http
        self.reporter = reporter
        self.hosts = list(SITE_HOSTS[site])
        self.host_index = 0

    @property
    def host(self) -> str:
        return self.hosts[self.host_index]

    def absolute(self, path_or_url: str) -> str:
        if path_or_url.startswith("http://") or path_or_url.startswith("https://"):
            return path_or_url
        if path_or_url.startswith("//"):
            return "https:" + path_or_url
        return urljoin(self.host + "/", path_or_url.lstrip("/"))

    def _referer(self, referer: Optional[str]) -> Optional[str]:
        if not referer:
            return self.host + "/"
        return self.absolute(referer)

    def _switch(self, reason: str) -> None:
        if len(self.hosts) <= 1:
            return
        old = self.host
        self.host_index = (self.host_index + 1) % len(self.hosts)
        self.reporter.log(f"  ! {reason}，切换到镜像：{self.host}（原：{old}）")

    def get(
        self,
        path: str,
        referer: Optional[str] = None,
        binary: bool = False,
    ) -> tuple[bytes, str, str]:
        """返回 (数据, 文本, 最终 URL)。文本在 binary=True 时为空字符串。"""
        errors: list[str] = []
        attempts = len(self.hosts)
        for attempt in range(attempts):
            url = self.absolute(path)
            try:
                data, final_url, headers = self.http.fetch(
                    url,
                    referer=self._referer(referer),
                    binary=binary,
                    retries=1,
                )
                text = "" if binary else decode_html(data, headers, hint="utf-8")
                if not binary and _looks_like_challenge(text):
                    raise ChallengeError("站点要求人机验证（Cloudflare）")
                return data, text, final_url
            except NotFoundError:
                raise
            except ChallengeError as exc:
                errors.append(f"{self.host}: {exc}")
                if attempt + 1 < attempts:
                    self._switch("镜像访问受限")
                    time.sleep(1.0)
                    continue
                raise DownloadError(
                    "所有镜像都被 Cloudflare 拦截。请稍后重试，或在选项中填写代理 / Cookie。"
                ) from exc
            except (FetchError, URLError, OSError) as exc:
                errors.append(f"{self.host}: {exc}")
                if attempt + 1 < attempts:
                    self._switch("访问失败")
                    time.sleep(0.8)
                    continue
                raise DownloadError(
                    "无法连接站点或镜像：\n  " + "\n  ".join(errors)
                ) from exc
        raise DownloadError("无法连接站点：\n  " + "\n  ".join(errors))

    def get_text(
        self,
        path: str,
        referer: Optional[str] = None,
        encoding_hint: Optional[str] = None,
    ) -> str:
        errors: list[str] = []
        attempts = len(self.hosts)
        for attempt in range(attempts):
            try:
                data, _, headers = self.http.fetch(
                    self.absolute(path),
                    referer=self._referer(referer),
                    retries=1,
                )
                text = decode_html(data, headers, hint=encoding_hint)
                if _looks_like_challenge(text):
                    raise ChallengeError("站点要求人机验证（Cloudflare）")
                return text
            except NotFoundError:
                raise
            except ChallengeError as exc:
                errors.append(f"{self.host}: {exc}")
                if attempt + 1 < attempts:
                    self._switch("镜像访问受限")
                    time.sleep(1.0)
                    continue
                raise DownloadError(
                    "所有镜像都被 Cloudflare 拦截。请稍后重试，或在选项中填写代理 / Cookie。"
                ) from exc
            except (FetchError, URLError, OSError) as exc:
                errors.append(f"{self.host}: {exc}")
                if attempt + 1 < attempts:
                    self._switch("访问失败")
                    time.sleep(0.8)
                    continue
                raise DownloadError(
                    "无法连接站点或镜像：\n  " + "\n  ".join(errors)
                ) from exc
        raise DownloadError("无法连接站点：\n  " + "\n  ".join(errors))


# ---------------------------------------------------------------------------
# 通用 HTML 解析
# ---------------------------------------------------------------------------


@dataclass
class BookFacts:
    title: str = ""
    author: str = ""
    status: str = ""
    category: str = ""
    tags: str = ""
    description: str = ""
    cover_url: str = ""
    catalog_path: str = ""
    update_time: str = ""


@dataclass
class TextBlock:
    text: str


@dataclass
class ImageBlock:
    url: str
    alt: str = ""


@dataclass
class Chapter:
    number: int
    title: str
    volume: str
    path: str
    chapter_id: str = ""
    blocks: list[Any] = field(default_factory=list)

    @property
    def display_title(self) -> str:
        return self.title.strip() or f"第 {self.number} 章"


@dataclass
class Book:
    site: str
    book_id: str
    title: str
    author: str
    description: str
    source_url: str
    book_url: str
    catalog_url: str
    cover_url: str = ""
    status: str = ""
    category: str = ""
    tags: str = ""
    update_time: str = ""
    chapters: list[Chapter] = field(default_factory=list)


class HeadFactsParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.meta: dict[str, str] = {}
        self.title = ""
        self._in_title = False
        self._title_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        tag = tag.lower()
        values = {k.lower(): (v or "") for k, v in attrs}
        if tag == "meta":
            key = (
                values.get("property")
                or values.get("name")
                or values.get("http-equiv")
                or ""
            ).strip().lower()
            if key:
                self.meta[key] = values.get("content", "").strip()
        elif tag == "title":
            self._in_title = True

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "title":
            self._in_title = False
            self.title = "".join(self._title_parts).strip()

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self._title_parts.append(data)


def strip_tags(raw: str) -> str:
    raw = re.sub(r"<br\s*/?>", "\n", raw, flags=re.I)
    raw = re.sub(r"</(?:p|div|li|h[1-6])>", "\n", raw, flags=re.I)
    raw = re.sub(r"<[^>]+>", "", raw)
    text = _html.unescape(raw)
    text = text.replace("\xa0", " ").replace("\u3000", " ")
    return text


def clean_description(raw: str) -> str:
    text = strip_tags(raw)
    lines: list[str] = []
    for line in text.splitlines():
        line = re.sub(r"[ \t\r]+", " ", line).strip()
        if line:
            lines.append(line)
    return "\n".join(lines)


def normalize_line(raw: str) -> str:
    raw = raw.replace("\xa0", " ").replace("\u3000", " ")
    raw = re.sub(r"[ \t\r\n]+", " ", raw)
    return raw.strip()


def href_to_path(href: str, base_path: str) -> str:
    href = _html.unescape(href.strip())
    if not href:
        return ""
    if href.startswith("//"):
        href = "https:" + href
    if href.startswith(("http://", "https://")):
        parsed = urlparse(href)
        return parsed.path + (("?" + parsed.query) if parsed.query else "")
    base = "https://example.invalid" + (base_path or "/")
    parsed = urlparse(urljoin(base, href))
    return parsed.path + (("?" + parsed.query) if parsed.query else "")


# ---------------------------------------------------------------------------
# 目录与正文解析
# ---------------------------------------------------------------------------


class WenkuCatalogParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.chapters: list[tuple[str, str, str]] = []
        self.volume = "正文"
        self.cell_kind: Optional[str] = None
        self.cell_parts: list[str] = []
        self.cell_href: Optional[str] = None
        self.anchor_parts: list[str] = []
        self.in_anchor = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        tag = tag.lower()
        values = {k.lower(): (v or "") for k, v in attrs}
        if tag == "td":
            classes = values.get("class", "").lower().split()
            self.cell_kind = None
            self.cell_parts = []
            self.cell_href = None
            self.anchor_parts = []
            self.in_anchor = False
            if "vcss" in classes:
                self.cell_kind = "volume"
            elif "ccss" in classes:
                self.cell_kind = "chapter"
        elif tag == "a" and self.cell_kind == "chapter":
            href = values.get("href", "").strip()
            if href and not href.lower().startswith(("javascript:", "#")):
                self.cell_href = href
                self.anchor_parts = []
                self.in_anchor = True

    def handle_data(self, data: str) -> None:
        if self.cell_kind:
            self.cell_parts.append(data)
            if self.in_anchor:
                self.anchor_parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag == "a":
            self.in_anchor = False
        elif tag == "td":
            text = normalize_line("".join(self.cell_parts))
            if self.cell_kind == "volume":
                if text:
                    self.volume = text
            elif self.cell_kind == "chapter" and self.cell_href:
                title = normalize_line("".join(self.anchor_parts)) or text
                if title:
                    self.chapters.append((title, self.volume, self.cell_href))
            self.cell_kind = None
            self.cell_href = None
            self.in_anchor = False


class LinovelibCatalogParser(HTMLParser):
    """兼容 linovelib 的两种目录结构：
    - 旧版 .catalog-volume / .chapter-bar / .jsChapter
    - 新版 .volume-list / .volume / ul.chapter-list / li.col-4
    """

    def __init__(self, book_prefix: str = "") -> None:
        super().__init__(convert_charrefs=True)
        self.chapters: list[tuple[str, str, str]] = []
        self.book_prefix = book_prefix
        self.current_volume = "正文"
        self.li_kind: Optional[str] = None
        self.li_href: Optional[str] = None
        self.text_parts: list[str] = []
        self.capture_title = False
        self.capture_depth = 0
        self.capture_volume = False
        self.volume_depth = 0
        self.volume_parts: list[str] = []

    def _reset_li(self) -> None:
        self.li_kind = None
        self.li_href = None
        self.text_parts = []
        self.capture_title = False
        self.capture_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        tag = tag.lower()
        values = {k.lower(): (v or "") for k, v in attrs}
        classes = values.get("class", "").lower()

        if tag == "div":
            if "volume-list" in classes:
                self.current_volume = "正文"
                self._reset_li()
                return
            if "catalog-volume" in classes:
                self.current_volume = "正文"
                self._reset_li()
                return
            if "volume" in classes.split() and "clearfix" in classes.split():
                self.current_volume = "正文"
                self._reset_li()
                return

        if tag == "h2" and "v-line" in classes:
            self.capture_volume = True
            self.volume_depth = 1
            self.volume_parts = []
            return
        if self.capture_volume:
            if tag not in VOID_TAGS:
                self.volume_depth += 1
            return

        if tag == "li":
            self._reset_li()
            if "chapter-bar" in classes:
                self.li_kind = "volume"
            elif "jschapter" in classes:
                self.li_kind = "chapter"
            elif "col-4" in classes:
                self.li_kind = "chapter"
            return
        if not self.li_kind:
            return
        if tag == "a" and not self.li_href:
            href = values.get("href", "").strip()
            if href and not href.lower().startswith(("javascript:", "#")):
                self.li_href = href
        if self.li_kind == "volume" and tag == "h3":
            self.capture_title = True
            self.capture_depth = 1
        elif self.li_kind == "chapter" and tag == "span":
            if "chapter-index" in classes:
                self.capture_title = True
                self.capture_depth = 1
        elif tag not in VOID_TAGS:
            if self.capture_title:
                self.capture_depth += 1

    def handle_data(self, data: str) -> None:
        if self.capture_volume:
            self.volume_parts.append(data)
        if self.li_kind and self.capture_title:
            self.text_parts.append(data)
        elif self.li_kind and not self.capture_title:
            self.text_parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if self.capture_volume:
            if tag == "h2" and self.volume_depth == 1:
                title = normalize_line("".join(self.volume_parts))
                if title:
                    self.current_volume = title
                self.capture_volume = False
                self.volume_depth = 0
                return
            if tag not in VOID_TAGS:
                self.volume_depth -= 1
            return
        if self.capture_title and tag not in VOID_TAGS:
            self.capture_depth -= 1
            if self.capture_depth <= 0:
                self.capture_title = False
                self.capture_depth = 0
        if tag == "li" and self.li_kind:
            title = normalize_line("".join(self.text_parts))
            if self.li_kind == "volume" and title:
                self.current_volume = title
            elif self.li_kind == "chapter" and self.li_href and title:
                href = href_to_path(self.li_href, "/")
                if not self.book_prefix or href.startswith(self.book_prefix):
                    self.chapters.append((title, self.current_volume, href))
            self._reset_li()

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        self.handle_starttag(tag, attrs)


class ContentParser(HTMLParser):
    """提取 #content / #acontent 内的段落与插图。"""

    def __init__(self, target_id: str, base_url: str) -> None:
        super().__init__(convert_charrefs=True)
        self.target_id = target_id
        self.base_url = base_url
        self.blocks: list[Any] = []
        self.active = False
        self.depth = 0
        self.skip_depth = 0
        self.buf: list[str] = []
        self.anchor_stack: list[str] = []

    def _flush(self) -> None:
        text = normalize_line("".join(self.buf))
        self.buf = []
        if text:
            self.blocks.append(TextBlock(text))

    def _is_junk(self, tag: str, values: dict[str, str]) -> bool:
        if tag in ("script", "style", "noscript"):
            return True
        element_id = values.get("id", "").strip().lower()
        classes = values.get("class", "").lower()
        if element_id in ("footlink", "contentdp", "toptext", "bottomtext", "operatetip", "hidden-images"):
            return True
        if element_id.startswith("google_ads") or element_id.startswith("div-gpt-ad"):
            return True
        if "footlink" in classes or "tipc" in classes:
            return True
        if element_id == "acontent" or element_id == "content":
            return False
        return False

    def _image_url(self, values: dict[str, str]) -> str:
        for key in ("data-src", "data-original", "data-lazy-src", "data-url", "src"):
            candidate = (values.get(key) or "").strip()
            if not candidate:
                continue
            if candidate.startswith("data:"):
                continue
            low = candidate.lower()
            if any(
                marker in low
                for marker in (
                    "sloading.svg",
                    "loading.gif",
                    "spacer.gif",
                    "blank.gif",
                    "book-cover-no.svg",
                    "noavatar",
                )
            ):
                continue
            if low.endswith(".svg") and not any(
                x in low for x in ("/image/", "/illustration/")
            ):
                continue
            return candidate
        for href in reversed(self.anchor_stack):
            low = href.lower()
            if any(low.split("?")[0].endswith(ext) for ext in IMAGE_EXTENSIONS):
                return href
        return ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        tag = tag.lower()
        values = {k.lower(): (v or "") for k, v in attrs}
        if not self.active:
            if tag == "div" and values.get("id", "").lower() == self.target_id:
                self.active = True
                self.depth = 1
            return
        if self.skip_depth:
            if tag not in VOID_TAGS:
                self.skip_depth += 1
            return
        if self._is_junk(tag, values):
            if tag not in VOID_TAGS:
                self.skip_depth = 1
            return
        if tag == "br":
            self._flush()
            return
        if tag == "hr":
            self._flush()
            return
        if tag == "img":
            self._flush()
            url = self._image_url(values)
            if url:
                if url.startswith("//"):
                    url = "https:" + url
                elif not url.startswith(("http://", "https://")):
                    url = urljoin(self.base_url, url)
                alt = normalize_line(values.get("alt", ""))
                if not (
                    self.blocks
                    and isinstance(self.blocks[-1], ImageBlock)
                    and self.blocks[-1].url == url
                ):
                    self.blocks.append(ImageBlock(url=url, alt=alt))
            return

        if tag in BLOCK_TAGS:
            self._flush()
        if tag == "a":
            href = (values.get("href") or "").strip()
            if href and not href.lower().startswith(("javascript:", "#")):
                self.anchor_stack.append(href)
        if tag not in VOID_TAGS:
            self.depth += 1

    def handle_startendtag(
        self, tag: str, attrs: list[tuple[str, Optional[str]]]
    ) -> None:
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if not self.active:
            return
        if self.skip_depth:
            if tag not in VOID_TAGS:
                self.skip_depth -= 1
            return
        if tag == "a" and self.anchor_stack:
            self.anchor_stack.pop()
        if tag in BLOCK_TAGS:
            self._flush()
        if tag not in VOID_TAGS:
            if tag == "div" and self.depth == 1:
                self.active = False
                self.depth = 0
                self._flush()
                return
            self.depth = max(1, self.depth - 1)

    def handle_data(self, data: str) -> None:
        if self.active and not self.skip_depth:
            self.buf.append(data)


# ---------------------------------------------------------------------------
# 元数据解析
# ---------------------------------------------------------------------------


def _head_facts(raw: str) -> HeadFactsParser:
    parser = HeadFactsParser()
    try:
        parser.feed(raw)
    except Exception:
        pass
    return parser


def parse_wenku_book(raw: str) -> BookFacts:
    facts = BookFacts()
    head = _head_facts(raw)
    facts.title = head.meta.get("og:title", "").strip()
    if not facts.title:
        facts.title = _html.unescape(head.title).split(" - ")[0].strip()
    match = re.search(
        r'<td[^>]*width\s*=\s*["\']?90%["\']?[^>]*>.*?<b>(.*?)</b>', raw, re.S | re.I
    )
    if match:
        candidate = normalize_line(strip_tags(match.group(1)))
        if candidate and candidate != "轻小说文库":
            facts.title = candidate

    match = re.search(r"小说作者：\s*(.*?)</td>", raw, re.S)
    if match:
        facts.author = normalize_line(strip_tags(match.group(1)))
    match = re.search(r"文库分类：\s*(.*?)</td>", raw, re.S)
    if match:
        facts.category = normalize_line(strip_tags(match.group(1)))
    match = re.search(r"小说状态：\s*(.*?)</td>", raw, re.S)
    if match:
        facts.status = normalize_line(strip_tags(match.group(1)))
    match = re.search(
        r"内容简介：\s*</span>\s*<br\s*/?>\s*<span[^>]*>(.*?)</span>",
        raw,
        re.S | re.I,
    )
    if match:
        facts.description = clean_description(match.group(1))
    match = re.search(
        r'<img[^>]+src="([^"]*?/image/\d+/\d+/\d+s\.(?:jpg|jpeg|png|webp))"',
        raw,
        re.I,
    )
    if match:
        facts.cover_url = _html.unescape(match.group(1))
    match = re.search(r'href="(/novel/\d+/\d+/index\.htm)"', raw)
    if match:
        facts.catalog_path = match.group(1)
    return facts


def parse_linovelib_book(raw: str) -> BookFacts:
    facts = BookFacts()
    head = _head_facts(raw)
    facts.title = head.meta.get("og:novel:book_name", "").strip()
    if not facts.title:
        facts.title = head.meta.get("og:title", "").strip()
    if not facts.title:
        match = re.search(r'<h1[^>]*class="[^"]*book-title[^"]*"[^>]*>(.*?)</h1>', raw, re.S)
        if match:
            facts.title = normalize_line(strip_tags(match.group(1)))
    if not facts.title:
        facts.title = _html.unescape(head.title).split("_")[0].strip()

    facts.author = head.meta.get("og:novel:author", "").strip()
    if not facts.author:
        match = re.search(
            r'<span class="authorname"[^>]*>\s*<a[^>]*>(.*?)</a>', raw, re.S
        )
        if match:
            facts.author = normalize_line(strip_tags(match.group(1)))
    facts.status = head.meta.get("og:novel:status", "").strip()
    facts.category = head.meta.get("og:novel:category", "").strip()
    facts.tags = head.meta.get("og:novel:tags", "").strip()
    facts.update_time = head.meta.get("og:novel:update_time", "").strip()
    facts.cover_url = head.meta.get("og:image", "").strip()
    facts.description = clean_description(head.meta.get("og:description", ""))
    if not facts.description:
        match = re.search(
            r'<section[^>]+id="bookSummary"[^>]*>(.*?)</section>', raw, re.S | re.I
        )
        if match:
            facts.description = clean_description(match.group(1))

    read_url = head.meta.get("og:novel:read_url", "").strip()
    if read_url:
        facts.catalog_path = urlparse(read_url).path
    if not facts.catalog_path:
        match = re.search(r'href="(/novel/\d+/catalog)"', raw)
        if match:
            facts.catalog_path = match.group(1)
    return facts


# ---------------------------------------------------------------------------
# 书籍定位与抓取
# ---------------------------------------------------------------------------


@dataclass
class BookRef:
    site: str
    book_id: str
    book_path: str
    catalog_path: str
    source_url: str


def resolve_book_ref(raw_url: str) -> BookRef:
    value = (raw_url or "").strip()
    if not value:
        raise DownloadError("请输入书籍链接。")
    if not re.match(r"^https?://", value, re.I):
        value = "https://" + value.lstrip("/")
    parsed = urlparse(value)
    host = (parsed.hostname or "").lower()
    path = parsed.path
    query = parsed.query

    if "wenku8" in host:
        match = re.search(r"/book/(\d+)\.htm", path, re.I)
        if not match:
            match = re.search(r"/novel/\d+/(\d+)(?:/|$)", path)
        if not match and "id=" in query:
            match = re.search(r"(?:^|&)id=(\d+)", query)
        if not match:
            raise DownloadError(
                "无法从链接中识别 wenku8 书籍 ID。请使用书籍页，例如：\n"
                "https://www.wenku8.com/book/1.htm"
            )
        book_id = match.group(1)
        return BookRef(
            site="wenku8",
            book_id=book_id,
            book_path=f"/book/{book_id}.htm",
            catalog_path="",
            source_url=value,
        )

    if "linovelib" in host or "bilinovel" in host:
        match = re.search(r"/novel/(\d+)", path)
        if not match:
            raise DownloadError(
                "无法从链接中识别 linovelib 书籍 ID。请使用书籍页，例如：\n"
                "https://www.linovelib.com/novel/2334.html"
            )
        book_id = match.group(1)
        return BookRef(
            site="linovelib",
            book_id=book_id,
            book_path=f"/novel/{book_id}.html",
            catalog_path=f"/novel/{book_id}/catalog",
            source_url=value,
        )

    raise DownloadError(
        "目前只支持 wenku8 与 linovelib / bilinovel 的书籍链接。\n"
        "示例：\n"
        "  https://www.wenku8.com/book/1.htm\n"
        "  https://www.linovelib.com/novel/2334.html"
    )


def _make_book(
    ref: BookRef,
    client: SiteClient,
    facts: BookFacts,
    raw_chapters: list[tuple[str, str, str]],
    catalog_path: str,
) -> Book:
    chapters: list[Chapter] = []
    seen: set[str] = set()
    for title, volume, href in raw_chapters:
        path = href_to_path(href, catalog_path)
        if not path or path in seen:
            continue
        seen.add(path)
        chapter_id_match = re.search(r"/(\d+)(?:_\d+)?\.html?$", path)
        if not chapter_id_match:
            chapter_id_match = re.search(r"/(\d+)\.htm$", path)
        chapters.append(
            Chapter(
                number=len(chapters) + 1,
                title=normalize_line(title),
                volume=normalize_line(volume) or "正文",
                path=path,
                chapter_id=chapter_id_match.group(1) if chapter_id_match else "",
            )
        )
    if not chapters:
        raise DownloadError("目录中没有找到章节，站点页面结构可能已变化。")

    title = facts.title.strip() or f"未命名作品 {ref.book_id}"
    return Book(
        site=ref.site,
        book_id=ref.book_id,
        title=title,
        author=facts.author.strip(),
        description=facts.description.strip(),
        source_url=ref.source_url,
        book_url=client.absolute(ref.book_path),
        catalog_url=client.absolute(catalog_path),
        cover_url=facts.cover_url.strip(),
        status=facts.status.strip(),
        category=facts.category.strip(),
        tags=facts.tags.strip(),
        update_time=facts.update_time.strip(),
        chapters=chapters,
    )


def fetch_book(ref: BookRef, client: SiteClient, reporter: Reporter) -> Book:
    reporter.log(f"正在读取书籍页：{client.absolute(ref.book_path)}")
    if ref.site == "wenku8":
        raw_book = client.get_text(ref.book_path, encoding_hint="gb18030")
        facts = parse_wenku_book(raw_book)
        catalog_path = facts.catalog_path
        if not catalog_path:
            catalog_path = f"/novel/{int(ref.book_id) // 1000}/{ref.book_id}/index.htm"
    else:
        raw_book = client.get_text(ref.book_path, encoding_hint="utf-8")
        facts = parse_linovelib_book(raw_book)
        catalog_path = facts.catalog_path or ref.catalog_path

    reporter.log(f"正在读取目录：{client.absolute(catalog_path)}")
    raw_catalog = client.get_text(
        catalog_path,
        referer=ref.book_path,
        encoding_hint="gb18030" if ref.site == "wenku8" else "utf-8",
    )
    if ref.site == "wenku8":
        parser: HTMLParser = WenkuCatalogParser()
    else:
        parser = LinovelibCatalogParser(book_prefix=f"/novel/{ref.book_id}/")
    parser.feed(raw_catalog)
    raw_chapters = getattr(parser, "chapters", [])
    book = _make_book(ref, client, facts, raw_chapters, catalog_path)
    reporter.log(
        f"《{book.title}》 {book.author or '作者未知'} · "
        f"{len(book.chapters)} 章 · {len({c.volume for c in book.chapters})} 卷"
    )
    return book


def parse_read_params(raw: str) -> dict[str, str]:
    result: dict[str, str] = {}
    for key in ("url_next", "chapterid", "page", "chaptername", "url_index"):
        match = re.search(
            rf"{key}\s*:\s*(['\"])(.*?)\1", raw, re.S
        )
        if match:
            result[key] = _html.unescape(match.group(2))
    return result


def download_wenku8_chapter(client: SiteClient, book: Book, chapter: Chapter) -> list[Any]:
    raw = client.get_text(chapter.path, referer=book.catalog_url, encoding_hint="gb18030")
    if _looks_like_challenge(raw):
        raise ChapterContentError("命中 Cloudflare 验证页")
    parser = ContentParser("content", client.absolute(chapter.path))
    parser.feed(raw)
    blocks = parser.blocks
    if not blocks:
        raise ChapterContentError("正文为空，可能是站点页面结构变化或章节受限")
    return blocks


def _download_linovelib_main(
    client: SiteClient,
    book: Book,
    chapter: Chapter,
    browser: Optional[Any] = None,
    cancel_event: Optional[Any] = None,
) -> list[Any]:
    """按旧版路径优先读取 www.linovelib.com 主站正文。"""
    if browser is not None:
        return _download_linovelib_with_browser(client, book, chapter, browser, cancel_event)
    path = chapter.path
    all_blocks: list[Any] = []
    current = path
    seen_pages: set[str] = set()
    for _ in range(MAX_CHAPTER_PAGES):
        if current in seen_pages:
            break
        seen_pages.add(current)
        raw = client.get_text(current, referer=book.catalog_url, encoding_hint="utf-8")
        if "内容加载失败" in raw or "内容加載失敗" in raw:
            raise ChapterContentError("章节内容加载失败，请稍后重试")
        target = "TextContent" if 'id="TextContent"' in raw else "acontent"
        parser = ContentParser(target, client.absolute(current))
        parser.feed(raw)
        all_blocks.extend(parser.blocks)
        params = parse_read_params(raw)
        next_url = params.get("url_next", "")
        if not next_url:
            break
        next_path = href_to_path(next_url, current)
        chapter_id = chapter.chapter_id or params.get("chapterid", "")
        if not chapter_id:
            break
        if not re.search(rf"/{re.escape(chapter_id)}_\d+\.html?$", next_path):
            break
        if next_path == current:
            break
        current = next_path
    if not all_blocks:
        raise ChapterContentError("正文为空，可能是站点页面结构变化或章节受限")
    return all_blocks


def download_linovelib_chapter(
    client: SiteClient,
    book: Book,
    chapter: Chapter,
    browser: Optional[Any] = None,
    cancel_event: Optional[Any] = None,
) -> list[Any]:
    # 旧版一直以 www 主站为准；tw 镜像仅在主站失败时作为后备。
    main_error: Optional[BaseException] = None
    try:
        return _download_linovelib_main(client, book, chapter, browser, cancel_event)
    except DownloadCancelled:
        raise
    except Exception as exc:
        main_error = exc
        try:
            client.reporter.log(f"  ! 主站读取失败，不回退镜像：{exc}")
        except Exception:
            pass
    # 新版只走 www 主站：镜像会返回截断正文或把插图移到卷首。
    # 主站失败就明确报错并暂停，不再悄悄换源。
    raise ChapterContentError(f"主站读取失败：{main_error}") from main_error


TW_LINOVELIB = "https://tw.linovelib.com"
_QUOTE_PLACEHOLDERS = {
    "「": "\ue000",
    "」": "\ue001",
    "『": "\ue002",
    "』": "\ue003",
}


def _is_linovelib_junk(text: str) -> bool:
    """站点分页末尾固定附加的加载失败占位文案，不属于正文。"""
    value = str(text or "").strip()
    if not value:
        return False
    markers = (
        "内容加载失败", "內容加載失敗",
        "手机版页面由于相容性问题", "手機版頁面由於相容性問題",
    )
    return any(marker in value for marker in markers)


def _to_simplified(text: str) -> str:
    """把 tw 镜像的繁体正文转换为简体，保留原文的方引号。"""
    try:
        from zhconv import convert  # noqa: PLC0415
        protected = text
        for src, dst in _QUOTE_PLACEHOLDERS.items():
            protected = protected.replace(src, dst)
        converted = convert(protected, "zh-cn")
        for src, dst in _QUOTE_PLACEHOLDERS.items():
            converted = converted.replace(dst, src)
        return converted
    except Exception:
        return text


_TW_PAGE_END_CHARS = set("。！？!?.…—~～」』”’\"'）)】》♪♫☆★")


def _tw_page_tail_complete(blocks: list[Any], raw_len: int = 0) -> bool:
    """镜像限流时只返回每页前半截（约 4.6k 字符）；完整页约 5k+ 字符。

    正常分页也可能把句子断在页末，所以只把“页面偏短且末段没有结束标点”
    当作截断的可疑信号；遇到或最后一页时不做此判定。
    """
    if raw_len >= 5000:
        return True
    for block in reversed(blocks):
        if isinstance(block, TextBlock):
            text = block.text.rstrip()
            if not text:
                continue
            return text[-1] in _TW_PAGE_END_CHARS
        if isinstance(block, ImageBlock):
            return True
    return True


def _download_linovelib_tw_mirror(
    client: SiteClient,
    book: Book,
    chapter: Chapter,
) -> list[Any]:
    path = chapter.path
    parsed = urlparse(path)
    if parsed.scheme in ("http", "https"):
        path = parsed.path
        if parsed.query:
            path += "?" + parsed.query
    if not path.startswith("/"):
        path = "/" + path
    current = TW_LINOVELIB + path
    all_blocks: list[Any] = []
    seen: set[str] = set()
    for _ in range(MAX_CHAPTER_PAGES):
        if current in seen:
            break
        seen.add(current)
        final_url = current
        params: dict[str, str] = {}
        kept_blocks: list[Any] = []
        for attempt in range(4):
            data, final_url, headers = client.http.fetch(
                current, referer=TW_LINOVELIB + "/", retries=1
            )
            raw = decode_html(data, headers, hint="utf-8")
            if _looks_like_challenge(raw):
                raise ChapterContentError("镜像要求人机验证")
            if 'id="acontent"' in raw:
                target = "acontent"
            elif 'id="TextContent"' in raw:
                target = "TextContent"
            else:
                raise ChapterContentError("镜像章节没有正文容器")
            parser = ContentParser(target, final_url or current)
            parser.feed(raw)
            if not parser.blocks:
                raise ChapterContentError("镜像章节正文为空")
            kept_blocks = []
            for block in parser.blocks:
                if isinstance(block, TextBlock):
                    if _is_linovelib_junk(block.text):
                        continue
                    block.text = _to_simplified(block.text)
                elif isinstance(block, ImageBlock) and block.alt:
                    block.alt = _to_simplified(block.alt)
                kept_blocks.append(block)
            params = parse_read_params(raw)
            next_page = str(params.get("url_next") or "").strip()
            if not next_page or _tw_page_tail_complete(kept_blocks, len(raw)):
                break
            if attempt < 3:
                client.reporter.log(
                    f"  ! 镜像页面可能被截断，重试第 {attempt + 2} 次：{current}"
                )
                time.sleep(1.5 * (attempt + 1))
        else:
            raise ChapterIncompleteError("镜像页面内容不完整（页末被截断），请稍后再试")
        all_blocks.extend(kept_blocks)
        next_url = str(params.get("url_next") or "").strip()
        if not next_url:
            break
        next_abs = urljoin(final_url or current, next_url)
        next_parsed = urlparse(next_abs)
        chapter_id = chapter.chapter_id or params.get("chapterid", "")
        if not chapter_id or not re.search(
            rf"/{re.escape(str(chapter_id))}_\d+\.html?$", next_parsed.path
        ):
            break
        if next_parsed.netloc and next_parsed.netloc != urlparse(TW_LINOVELIB).netloc:
            current = TW_LINOVELIB + next_parsed.path + (
                ("?" + next_parsed.query) if next_parsed.query else ""
            )
        else:
            current = next_abs
    if not all_blocks:
        raise ChapterContentError("镜像未读取到正文")
    return all_blocks


def _download_linovelib_with_browser(
    client: SiteClient,
    book: Book,
    chapter: Chapter,
    browser: Any,
    cancel_event: Optional[Any] = None,
) -> list[Any]:
    # 桌面版 www.linovelib.com 才提供完整章节；即使元数据走了镜像，
    # 正文也优先用桌面版地址交给浏览器渲染。
    if chapter.path.startswith(("http://", "https://")):
        url = chapter.path
    else:
        url = "https://www.linovelib.com" + chapter.path
    all_blocks: list[Any] = []
    seen_pages: set[str] = set()

    def check_cancel() -> None:
        if cancel_event is not None and cancel_event.is_set():
            raise DownloadCancelled("用户已停止")

    for _ in range(MAX_CHAPTER_PAGES):
        check_cancel()
        if url in seen_pages:
            break
        seen_pages.add(url)
        page = None
        for wait_attempt in range(3):
            try:
                page = browser.render(url)
                break
            except Exception as exc:
                exc_text = str(exc).lower()
                blocked = any(
                    marker in exc_text
                    for marker in ("人机验证", "1015", "速率限制", "rate limit", "cloudflare", "challenge")
                )
                if blocked and wait_attempt < 2:
                    client.reporter.log(
                        f"  ! 主站暂时拦截访问，30 秒后自动刷新（"
                        f"{wait_attempt + 1}/2）：{url}"
                    )
                    if cancel_event is not None:
                        cancel_event.wait(30)
                        check_cancel()
                    else:
                        time.sleep(30)
                    continue
                if all_blocks:
                    raise ChapterIncompleteError(
                        f"分页正文读取不完整：{url}（{exc}）"
                    ) from exc
                if blocked:
                    raise ChapterContentError(f"站点要求人机验证：{url}") from exc
                raise ChapterContentError(
                    f"浏览器渲染章节失败：{exc}\n"
                    "  提示：请确认 Edge 能正常启动；若浏览器开得太多，先关掉再重试。"
                ) from exc
        if page is None:
            raise ChapterIncompleteError(f"分页正文未读取完整：{url}")
        for item in page.blocks:
            kind = item.get("type")
            if kind == "text":
                text = normalize_line(item.get("text", ""))
                if text and not _is_linovelib_junk(text):
                    all_blocks.append(TextBlock(text))
            elif kind == "image":
                image_url = (item.get("url") or "").strip()
                if image_url:
                    all_blocks.append(
                        ImageBlock(url=image_url, alt=normalize_line(item.get("alt", "")))
                    )
        next_url = (page.next_url or "").strip()
        if not next_url:
            break
        chapter_id = chapter.chapter_id or ""
        if not chapter_id or not re.search(
            rf"/{re.escape(chapter_id)}_\d+\.html?(?:[?#]|$)", next_url
        ):
            break
        if next_url == url:
            break
        # 分页之间也留出间隔，避免连续请求触发 1015。
        if cancel_event is not None:
            cancel_event.wait(5.0)
            check_cancel()
        else:
            time.sleep(5.0)
        url = next_url
    if not all_blocks:
        raise ChapterContentError("浏览器未读取到正文，可能是章节受限或页面改版")
    return all_blocks


# ---------------------------------------------------------------------------
# 插图存储
# ---------------------------------------------------------------------------


@dataclass
class ImageItem:
    asset_id: str
    filename: str
    media_type: str
    path: Path
    url: str
    size: int = 0
    is_cover: bool = False


def detect_image(data: bytes) -> tuple[Optional[str], Optional[str]]:
    if len(data) < 12:
        return None, None
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg", ".jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png", ".png"
    if data.startswith(b"GIF87a") or data.startswith(b"GIF89a"):
        return "image/gif", ".gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp", ".webp"
    head = data[:1024].lstrip().lower()
    if head.startswith(b"<svg") or (head.startswith(b"<?xml") and b"<svg" in head):
        return "image/svg+xml", ".svg"
    if data[4:12] in (b"ftypavif", b"ftypavis"):
        return "image/avif", ".avif"
    return None, None


class ImageStore:
    def __init__(
        self,
        root: Path,
        http: HttpClient,
        reporter: Reporter,
        enabled: bool = True,
    ) -> None:
        self.root = root
        self.http = http
        self.reporter = reporter
        self.enabled = enabled
        self.root.mkdir(parents=True, exist_ok=True)
        self.items: list[ImageItem] = []
        self.by_url: dict[str, ImageItem] = {}
        self.by_hash: dict[str, ImageItem] = {}
        self.cover: Optional[ImageItem] = None
        self.failed: set[str] = set()
        self._counter = 0
        self._lock = threading.Lock()

    def _normalize_url(self, url: str) -> str:
        url = _html.unescape(url.strip())
        if url.startswith("//"):
            url = "https:" + url
        if url.startswith("http://") and any(
            host in url for host in ("img.wenku8.com", "pic.777743.xyz", "readpai.com")
        ):
            url = "https://" + url[len("http://"):]
        return url

    def add(
        self,
        url: str,
        referer: str,
        alt: str = "",
        is_cover: bool = False,
    ) -> Optional[ImageItem]:
        if not self.enabled:
            return None
        url = self._normalize_url(url)
        if not url:
            return None
        with self._lock:
            if url in self.by_url:
                item = self.by_url[url]
                if is_cover:
                    item.is_cover = True
                    self.cover = item
                return item
            if url in self.failed:
                return None
        # 图片 CDN 在并发较高时会偶发超时 / 空响应 / 返回占位页；多试几次再放弃。
        data = b""
        media_type: Optional[str] = None
        extension: Optional[str] = None
        last_error: Any = None
        for attempt in range(4):
            try:
                data, _, headers = self.http.fetch(
                    url, referer=referer, binary=True, retries=1
                )
                if data and len(data) <= MAX_IMAGE_BYTES:
                    media_type, extension = detect_image(data)
                    if media_type and extension:
                        break
                    last_error = ValueError("不是有效图片")
                elif data:
                    last_error = ValueError("插图过大")
                else:
                    last_error = ValueError("空响应")
            except Exception as exc:
                last_error = exc
                data = b""
            if attempt < 3:
                time.sleep(0.6 * (attempt + 1))
        if not data:
            with self._lock:
                self.failed.add(url)
            self.reporter.log(f"  ! 插图下载失败：{url}（{last_error}）")
            return None
        if len(data) > MAX_IMAGE_BYTES:
            with self._lock:
                self.failed.add(url)
            self.reporter.log(f"  ! 插图过大，已跳过：{url}")
            return None
        if not media_type or not extension:
            with self._lock:
                self.failed.add(url)
            self.reporter.log(f"  ! 不是有效图片，已跳过：{url}")
            return None
        digest = hashlib.sha1(data).hexdigest()
        with self._lock:
            if url in self.by_url:
                item = self.by_url[url]
                if is_cover:
                    item.is_cover = True
                    self.cover = item
                return item
            if digest in self.by_hash:
                item = self.by_hash[digest]
                self.by_url[url] = item
                if is_cover:
                    item.is_cover = True
                    self.cover = item
                return item

            self._counter += 1
            asset_id = f"img{self._counter:04d}"
            prefix = "cover" if is_cover else "img"
            filename = f"{prefix}_{self._counter:04d}_{digest[:10]}{extension}"
            target = self.root / filename
            target.write_bytes(data)
            item = ImageItem(
                asset_id=asset_id,
                filename=filename,
                media_type=media_type,
                path=target,
                url=url,
                size=len(data),
                is_cover=is_cover,
            )
            self.items.append(item)
            self.by_url[url] = item
            self.by_hash[digest] = item
            if is_cover:
                self.cover = item
            return item


# ---------------------------------------------------------------------------
# EPUB 生成
# ---------------------------------------------------------------------------


def xml_escape(value: str, quote: bool = False) -> str:
    return _html.escape(str(value), quote=quote)


def safe_filename(value: str, fallback: str = "novel") -> str:
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", value)
    name = re.sub(r"\s+", " ", name).strip(" .")
    if not name:
        name = fallback
    if len(name) > 100:
        name = name[:100].rstrip(" .")
    reserved = {
        "CON", "PRN", "AUX", "NUL", "COM1", "COM2", "COM3", "COM4", "COM5",
        "COM6", "COM7", "COM8", "COM9", "LPT1", "LPT2", "LPT3", "LPT4",
        "LPT5", "LPT6", "LPT7", "LPT8", "LPT9",
    }
    if name.upper() in reserved:
        name = "_" + name
    return name


def volume_docx_stem(book_title: str, volume: str) -> str:
    """生成「书名 卷号.docx」；卷名已经包含书名时不再重复书名。"""
    title = str(book_title or "").strip() or "novel"
    volume_text = str(volume or "").strip()
    if not volume_text or volume_text == title:
        return safe_filename(title)
    stripped = volume_text
    for prefix in (title, safe_filename(title)):
        if prefix and volume_text.startswith(prefix):
            stripped = volume_text[len(prefix):].lstrip(" -_·:：—")
            if not stripped:
                return safe_filename(title)
            break
    if stripped != volume_text:
        return safe_filename(f"{title} {stripped}")
    return safe_filename(f"{title} - {volume_text}")


def unique_path(path: Path) -> Path:
    if not path.exists():
        return path
    stem, suffix = path.stem, path.suffix
    for index in range(1, 1000):
        candidate = path.with_name(f"{stem} ({index}){suffix}")
        if not candidate.exists():
            return candidate
    return path.with_name(f"{stem} ({uuid.uuid4().hex[:6]}){suffix}")


def _find_resumable_volume(output_dir: Path, title: str, volume: str) -> Optional[Path]:
    """续传时找到本卷上次已经生成好的 DOCX（含 unique_path 生成的 (1) 后缀）。"""
    base = volume_docx_stem(title, volume)
    candidates = list(output_dir.glob(base + ".docx")) + list(output_dir.glob(base + " (*).docx"))
    candidates.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    for candidate in candidates:
        if not candidate.is_file():
            continue
        try:
            with zipfile.ZipFile(candidate) as archive:
                if "word/document.xml" in archive.namelist():
                    return candidate
        except (OSError, zipfile.BadZipFile):
            continue
    return None


def _docx_drawing_count(path: Path) -> int:
    try:
        with zipfile.ZipFile(path) as archive:
            return archive.read("word/document.xml").count(b"<w:drawing")
    except (OSError, KeyError, zipfile.BadZipFile):
        return 0


def _docx_chapter_heading_count(path: Path) -> int:
    try:
        with zipfile.ZipFile(path) as archive:
            xml = archive.read("word/document.xml")
        return xml.count(b'w:val="Heading1"')
    except (OSError, KeyError, zipfile.BadZipFile):
        return 0


def chapter_filename(index: int) -> str:
    return f"chapter{index:04d}.xhtml"


def build_chapter_xhtml(
    book: Book,
    chapter: Chapter,
    index: int,
    image_lookup: dict[str, ImageItem],
    images_enabled: bool = True,
) -> tuple[str, int, int]:
    body: list[str] = []
    image_count = 0
    missing = 0
    only_images = True
    for block in chapter.blocks:
        if isinstance(block, TextBlock):
            only_images = False
            body.append(f"<p>{xml_escape(block.text)}</p>")
        elif isinstance(block, ImageBlock):
            item = image_lookup.get(block.url)
            if not item:
                if images_enabled:
                    missing += 1
                continue
            image_count += 1
            alt = block.alt or f"{chapter.display_title} 插图"
            body.append(
                '<figure class="illustration">'
                f'<img src="../images/{xml_escape(item.filename, True)}" '
                f'alt="{xml_escape(alt, True)}"/>'
                "</figure>"
            )
    # 只有图片的章节加 class，方便阅读器排版
    section_class = "chapter illustration-chapter" if only_images and image_count else "chapter"
    content = "\n".join(body)
    title = xml_escape(chapter.display_title)
    xhtml = f"""<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" xml:lang="zh-CN" lang="zh-CN">
<head>
  <meta charset="utf-8"/>
  <title>{title}</title>
  <link rel="stylesheet" type="text/css" href="../style.css"/>
</head>
<body>
  <section epub:type="chapter" class="{section_class}">
    <h1 class="chapter-title">{title}</h1>
{content}
  </section>
</body>
</html>
"""
    return xhtml, image_count, missing


def build_title_xhtml(book: Book) -> str:
    description_html = ""
    if book.description:
        paragraphs = [
            f"<p class=\"book-description\">{xml_escape(line)}</p>"
            for line in book.description.splitlines()
            if line.strip()
        ]
        description_html = "\n".join(paragraphs)
    meta_parts: list[str] = []
    if book.author:
        meta_parts.append(f"作者：{xml_escape(book.author)}")
    if book.category:
        meta_parts.append(f"文库：{xml_escape(book.category)}")
    if book.status:
        meta_parts.append(f"状态：{xml_escape(book.status)}")
    meta_line = "　·　".join(meta_parts)
    return f"""<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" xml:lang="zh-CN" lang="zh-CN">
<head>
  <meta charset="utf-8"/>
  <title>{xml_escape(book.title)}</title>
  <link rel="stylesheet" type="text/css" href="../style.css"/>
</head>
<body>
  <section epub:type="frontmatter" class="title-page">
    <h1 class="book-title">{xml_escape(book.title)}</h1>
    <p class="book-author">{meta_line}</p>
    <hr class="title-rule"/>
    {description_html}
    <div class="book-source">
      <p>来源：<a href="{xml_escape(book.source_url, True)}">{xml_escape(book.source_url)}</a></p>
      <p>本电子书由 {APP_NAME} 生成，仅供个人备份与试读。请支持正版。</p>
    </div>
  </section>
</body>
</html>
"""


def build_cover_xhtml(book: Book, cover: ImageItem) -> str:
    return f"""<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" xml:lang="zh-CN" lang="zh-CN">
<head>
  <meta charset="utf-8"/>
  <title>封面</title>
  <link rel="stylesheet" type="text/css" href="../style.css"/>
</head>
<body class="cover-body">
  <div class="cover-page">
    <img src="../images/{xml_escape(cover.filename, True)}" alt="{xml_escape(book.title, True)} 封面"/>
  </div>
</body>
</html>
"""


def group_chapters(chapters: list[Chapter]) -> list[tuple[str, list[Chapter]]]:
    groups: list[tuple[str, list[Chapter]]] = []
    for chapter in chapters:
        volume = chapter.volume or "正文"
        if not groups or groups[-1][0] != volume:
            groups.append((volume, []))
        groups[-1][1].append(chapter)
    return groups


def build_nav_xhtml(
    book: Book, groups: list[tuple[str, list[Chapter]]], has_cover: bool
) -> str:
    def href(chapter: Chapter) -> str:
        return f"text/{chapter_filename(chapter.number)}"

    if len(groups) == 1 and groups[0][0] in ("正文", ""):
        items = "\n".join(
            f'        <li><a href="{href(chapter)}">{xml_escape(chapter.display_title)}</a></li>'
            for chapter in groups[0][1]
        )
        toc = f"      <ol>\n{items}\n      </ol>"
    else:
        group_items: list[str] = []
        for volume, chapters in groups:
            chapter_items = "\n".join(
                f'            <li><a href="{href(chapter)}">{xml_escape(chapter.display_title)}</a></li>'
                for chapter in chapters
            )
            group_items.append(
                "        <li>\n"
                f"          <span>{xml_escape(volume)}</span>\n"
                "          <ol>\n"
                f"{chapter_items}\n"
                "          </ol>\n"
                "        </li>"
            )
        toc = "      <ol>\n" + "\n".join(group_items) + "\n      </ol>"

    landmarks = ""
    if has_cover:
        landmarks = """
    <nav epub:type="landmarks" hidden="">
      <ol>
        <li><a epub:type="cover" href="text/cover.xhtml">封面</a></li>
        <li><a epub:type="toc" href="nav.xhtml">目录</a></li>
        <li><a epub:type="bodymatter" href="text/chapter0001.xhtml">正文</a></li>
      </ol>
    </nav>"""
    return f"""<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" xml:lang="zh-CN" lang="zh-CN">
<head>
  <meta charset="utf-8"/>
  <title>目录</title>
  <link rel="stylesheet" type="text/css" href="style.css"/>
</head>
<body>
  <nav epub:type="toc" id="toc">
    <h1 class="nav-title">目录</h1>
{toc}
  </nav>{landmarks}
</body>
</html>
"""


def build_ncx(book: Book, chapters: list[Chapter]) -> str:
    points: list[str] = []
    for order, chapter in enumerate(chapters, 1):
        label = chapter.display_title
        if chapter.volume and chapter.volume != "正文":
            label = f"{chapter.volume} · {label}"
        points.append(
            f'    <navPoint id="np{order}" playOrder="{order}">\n'
            f"      <navLabel><text>{xml_escape(label)}</text></navLabel>\n"
            f'      <content src="text/{chapter_filename(chapter.number)}"/>\n'
            "    </navPoint>"
        )
    return f"""<?xml version="1.0" encoding="utf-8"?>
<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1" xml:lang="zh-CN">
  <head>
    <meta name="dtb:uid" content="urn:uuid:{uuid.uuid5(uuid.NAMESPACE_URL, book.source_url)}"/>
    <meta name="dtb:depth" content="1"/>
    <meta name="dtb:totalPageCount" content="0"/>
    <meta name="dtb:maxPageNumber" content="0"/>
    <docTitle><text>{xml_escape(book.title)}</text></docTitle>
    <docAuthor><text>{xml_escape(book.author or "未知")}</text></docAuthor>
  </head>
  <navMap>
{chr(10).join(points)}
  </navMap>
</ncx>
"""


def build_opf(
    book: Book,
    chapters: list[Chapter],
    images: list[ImageItem],
    cover: Optional[ImageItem],
    modified: str,
) -> str:
    book_uid = f"urn:uuid:{uuid.uuid5(uuid.NAMESPACE_URL, book.source_url)}"
    manifest: list[str] = [
        '    <item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>',
        '    <item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>',
        '    <item id="style" href="style.css" media-type="text/css"/>',
        '    <item id="titlepage" href="text/title.xhtml" media-type="application/xhtml+xml"/>',
    ]
    spine: list[str] = []
    if cover:
        manifest.append(
            f'    <item id="{cover.asset_id}" href="images/{xml_escape(cover.filename, True)}" '
            f'media-type="{cover.media_type}" properties="cover-image"/>'
        )
        manifest.append(
            '    <item id="coverpage" href="text/cover.xhtml" media-type="application/xhtml+xml"/>'
        )
        spine.append('    <itemref idref="coverpage"/>')
    spine.append('    <itemref idref="titlepage"/>')
    spine.append('    <itemref idref="nav" linear="no"/>')
    for chapter in chapters:
        manifest.append(
            f'    <item id="chap{chapter.number:04d}" '
            f'href="text/{chapter_filename(chapter.number)}" '
            'media-type="application/xhtml+xml"/>'
        )
        spine.append(f'    <itemref idref="chap{chapter.number:04d}"/>')
    for image in images:
        if cover and image is cover:
            continue
        manifest.append(
            f'    <item id="{image.asset_id}" href="images/{xml_escape(image.filename, True)}" '
            f'media-type="{image.media_type}"/>'
        )

    subjects = ""
    if book.category:
        subjects += f"    <dc:subject>{xml_escape(book.category)}</dc:subject>\n"
    for tag in re.split(r"[\s,，、]+", book.tags):
        if tag and tag != book.category:
            subjects += f"    <dc:subject>{xml_escape(tag)}</dc:subject>\n"
    description = ""
    if book.description:
        description = f"    <dc:description>{xml_escape(book.description)}</dc:description>\n"
    creator = ""
    if book.author:
        creator = (
            f'    <dc:creator id="creator">{xml_escape(book.author)}</dc:creator>\n'
            '    <meta refines="#creator" property="role" scheme="marc:relators">aut</meta>\n'
        )
    cover_meta = ""
    if cover:
        cover_meta = f'    <meta name="cover" content="{cover.asset_id}"/>\n'

    return f"""<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="bookid" xml:lang="zh-CN">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
    <dc:identifier id="bookid">{book_uid}</dc:identifier>
    <dc:title>{xml_escape(book.title)}</dc:title>
    <dc:language>zh-CN</dc:language>
{creator}{description}{subjects}    <dc:source>{xml_escape(book.source_url)}</dc:source>
    <meta property="dcterms:modified">{modified}</meta>
{cover_meta}  </metadata>
  <manifest>
{chr(10).join(manifest)}
  </manifest>
  <spine toc="ncx">
{chr(10).join(spine)}
  </spine>
</package>
"""


def build_css() -> str:
    return """@charset "utf-8";
html, body { margin: 0; padding: 0; }
body {
  font-family: "Noto Serif CJK SC", "Source Han Serif SC", "Songti SC",
               "STSong", "SimSun", serif;
  line-height: 1.85;
  color: #1b1b1b;
  padding: 0 0.55em;
  word-wrap: break-word;
}
p { margin: 0.25em 0; text-indent: 2em; text-align: justify; }
h1.chapter-title {
  font-size: 1.45em; line-height: 1.45; text-align: center;
  margin: 1.4em 0 1.5em; text-indent: 0; font-weight: 700;
}
p.book-description { text-indent: 0; margin: 0.5em 0; color: #444; }
.title-page { padding-top: 12vh; }
h1.book-title {
  font-size: 2em; line-height: 1.35; text-align: center;
  margin: 0 0 0.7em; letter-spacing: 0.08em;
}
p.book-author { text-align: center; text-indent: 0; color: #666; font-size: 0.9em; }
hr.title-rule { width: 32%; border: 0; border-top: 1px solid #bbb; margin: 1.7em auto; }
.book-source { margin-top: 3em; font-size: 0.75em; color: #777; }
.book-source p { text-indent: 0; margin: 0.35em 0; }
.book-source a { color: #666; word-break: break-all; }
figure.illustration { margin: 1.4em 0; padding: 0; text-align: center; page-break-inside: avoid; }
figure.illustration img { max-width: 100%; height: auto; }
.illustration-chapter { text-align: center; }
.illustration-chapter h1.chapter-title { margin-bottom: 0.9em; }
.cover-body { padding: 0; margin: 0; }
.cover-page { text-align: center; margin: 0; padding: 0; }
.cover-page img { max-width: 100%; max-height: 100vh; }
.nav-title { text-align: center; font-size: 1.5em; margin: 1em 0; }
nav ol { list-style: none; padding-left: 1.1em; }
nav li { margin: 0.4em 0; }
nav a { text-decoration: none; color: #222; }
@media (prefers-color-scheme: dark) {
  body { color: #ddd; background: #111; }
  nav a { color: #ddd; }
  p.book-description, p.book-author, .book-source { color: #aaa; }
}
"""


class EpubBuilder:
    def __init__(
        self,
        book: Book,
        chapters: list[Chapter],
        image_store: ImageStore,
        reporter: Reporter,
    ) -> None:
        self.book = book
        self.chapters = chapters
        self.images = image_store
        self.reporter = reporter
        self.image_lookup = {item.url: item for item in image_store.items}

    def write(self, destination: Path) -> tuple[int, int]:
        groups = group_chapters(self.chapters)
        nav = build_nav_xhtml(self.book, groups, has_cover=bool(self.images.cover))
        title_page = build_title_xhtml(self.book)
        ncx = build_ncx(self.book, self.chapters)
        now = _dt.datetime.now(_dt.timezone.utc)
        modified = now.strftime("%Y-%m-%dT%H:%M:%SZ")
        opf = build_opf(
            self.book,
            self.chapters,
            self.images.items,
            self.images.cover,
            modified,
        )

        destination.parent.mkdir(parents=True, exist_ok=True)
        embedded_images = 0
        missing_images = 0
        with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
            info = zipfile.ZipInfo("mimetype")
            info.compress_type = zipfile.ZIP_STORED
            info.external_attr = 0o644 << 16
            archive.writestr(info, "application/epub+zip")
            archive.writestr(
                "META-INF/container.xml",
                """<?xml version="1.0" encoding="utf-8"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
  <rootfiles>
    <rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>
  </rootfiles>
</container>
""",
            )
            archive.writestr("OEBPS/content.opf", opf)
            archive.writestr("OEBPS/nav.xhtml", nav)
            archive.writestr("OEBPS/toc.ncx", ncx)
            archive.writestr("OEBPS/style.css", build_css())
            archive.writestr("OEBPS/text/title.xhtml", title_page)
            if self.images.cover:
                archive.writestr(
                    "OEBPS/text/cover.xhtml",
                    build_cover_xhtml(self.book, self.images.cover),
                )
            for chapter in self.chapters:
                xhtml, count, missing = build_chapter_xhtml(
                    self.book,
                    chapter,
                    chapter.number,
                    self.image_lookup,
                    images_enabled=self.images.enabled,
                )
                embedded_images += count
                missing_images += missing
                archive.writestr(
                    f"OEBPS/text/{chapter_filename(chapter.number)}", xhtml
                )
            for image in self.images.items:
                archive.write(image.path, f"OEBPS/images/{image.filename}")
        return embedded_images, missing_images


# ---------------------------------------------------------------------------
# 下载总流程
# ---------------------------------------------------------------------------


@dataclass
class DownloadOptions:
    output_dir: Path
    images: bool = True
    font_size: float = DEFAULT_FONT_SIZE
    workers: int = 3
    volume_indices: Optional[list[int]] = None
    overwrite: bool = False
    timeout: float = 25.0
    delay: float = 0.3
    proxy: Optional[str] = None
    cookie: Optional[str] = None
    user_agent: Optional[str] = None
    browser: bool = True
    browser_path: Optional[str] = None
    verbose: bool = False
    resume: bool = False
    cancel_event: Optional[threading.Event] = None


@dataclass
class VolumeOutput:
    index: int
    volume: str
    path: Path
    chapter_count: int
    image_count: int
    missing_images: int


@dataclass
class DownloadResult:
    paths: list[Path]
    book: Book
    volumes: list[VolumeOutput]
    chapter_count: int
    image_count: int
    missing_images: int
    elapsed: float

    @property
    def path(self) -> Path:
        return self.paths[0] if self.paths else Path()


def _group_by_volume(chapters: list[Chapter]) -> list[tuple[str, list[Chapter]]]:
    groups: list[tuple[str, list[Chapter]]] = []
    for chapter in chapters:
        volume = normalize_line(chapter.volume) or "正文"
        if not groups or groups[-1][0] != volume:
            groups.append((volume, []))
        groups[-1][1].append(chapter)
    return groups


def _select_volume_groups(
    chapters: list[Chapter],
    volume_indices: Optional[list[int]],
) -> list[tuple[str, list[Chapter]]]:
    groups = _group_by_volume(chapters)
    if not groups:
        raise DownloadError("目录中没有找到任何分卷。")
    if volume_indices is None:
        return groups
    chosen: list[tuple[str, list[Chapter]]] = []
    for index in volume_indices:
        if 0 <= index < len(groups):
            chosen.append(groups[index])
    if not chosen:
        raise DownloadError("没有选中任何卷。")
    return chosen


def _select_chapters(chapters: list[Chapter], options: DownloadOptions) -> list[Chapter]:
    """兼容旧调用：按卷选择后返回全部章节。"""
    groups = _select_volume_groups(chapters, options.volume_indices)
    return [chapter for _volume, items in groups for chapter in items]


class _ChapterClientPool:
    """每个下载线程使用独立的 HTTP/SiteClient，避免共享状态。"""

    def __init__(
        self,
        site: str,
        options: DownloadOptions,
        reporter: Reporter,
        preferred_host: str = "",
    ) -> None:
        self.site = site
        self.options = options
        self.reporter = reporter
        self.preferred_host = preferred_host
        self._local = threading.local()

    def get(self) -> SiteClient:
        client = getattr(self._local, "client", None)
        if client is not None:
            return client
        client = SiteClient(
            self.site,
            HttpClient(
                timeout=self.options.timeout,
                delay=self.options.delay,
                proxy=self.options.proxy,
                cookie=self.options.cookie,
                user_agent=self.options.user_agent,
            ),
            self.reporter,
        )
        if self.preferred_host in client.hosts:
            client.host_index = client.hosts.index(self.preferred_host)
        self._local.client = client
        return client


class _ThreadedHttpClient:
    """为每个图片下载线程提供独立的 HTTP 客户端。"""

    def __init__(self, options: DownloadOptions) -> None:
        self.options = options
        self._local = threading.local()

    def _get(self) -> HttpClient:
        client = getattr(self._local, "client", None)
        if client is None:
            client = HttpClient(
                timeout=self.options.timeout,
                delay=self.options.delay,
                proxy=self.options.proxy,
                cookie=self.options.cookie,
                user_agent=self.options.user_agent,
            )
            self._local.client = client
        return client

    def fetch(self, *args: Any, **kwargs: Any) -> Any:
        return self._get().fetch(*args, **kwargs)


def read_wps_font_size() -> Optional[float]:
    """尝试读取当前打开的 WPS 文档光标处字号。"""
    if os.name != "nt":
        return None
    script = (
        "$ErrorActionPreference='Stop';"
        "foreach($id in @('KWPS.Application','Word.Application')){"
        "try{$a=[Runtime.InteropServices.Marshal]::GetActiveObject($id);"
        "if($a.Documents.Count -gt 0){"
        "$s=$a.Selection.Font.Size;"
        "if($s -ne $null){[Console]::Out.Write([double]$s);exit 0}"
        "}}catch{}}"
        "exit 1"
    )
    try:
        completed = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True,
            text=True,
            timeout=8,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except Exception:
        return None
    match = re.search(r"(\d+(?:\.\d+)?)", completed.stdout or "")
    if not match:
        return None
    try:
        size = float(match.group(1))
    except ValueError:
        return None
    if 6 <= size <= 72:
        return size
    return None


def _retry_chapter(
    client: SiteClient,
    book: Book,
    chapter: Chapter,
    reporter: Reporter,
    browser: Optional[Any] = None,
    cancel_event: Optional[Any] = None,
) -> list[Any]:
    def stopped() -> bool:
        return cancel_event is not None and cancel_event.is_set()

    last_error: Optional[BaseException] = None
    for attempt in range(2):
        if stopped():
            raise DownloadCancelled("用户已停止")
        try:
            if book.site == "wenku8":
                return download_wenku8_chapter(client, book, chapter)
            return download_linovelib_chapter(
                client, book, chapter, browser=browser, cancel_event=cancel_event
            )
        except ChapterContentError as exc:
            last_error = exc
            if any(
                marker in str(exc)
                for marker in ("人机验证", "1015", "速率限制", "rate limit")
            ):
                raise ChapterContentError(
                    f"第 {chapter.number} 章《{chapter.display_title}》失败：{exc}"
                ) from exc
            if attempt == 0:
                reporter.log(f"  ! 本章失败，2 秒后重试：{exc}")
                if cancel_event is not None:
                    cancel_event.wait(2.0)
                else:
                    time.sleep(2.0)
            if stopped():
                raise DownloadCancelled("用户已停止")
            continue
        except DownloadError as exc:
            last_error = exc
            if attempt == 0:
                reporter.log(f"  ! 本章访问失败，3 秒后重试：{exc}")
                if cancel_event is not None:
                    cancel_event.wait(3.0)
                else:
                    time.sleep(3.0)
            if stopped():
                raise DownloadCancelled("用户已停止")
            continue
    if stopped():
        raise DownloadCancelled("用户已停止")
    raise ChapterContentError(
        f"第 {chapter.number} 章《{chapter.display_title}》下载失败：{last_error}"
    )


def parse_novel(
    url: str,
    options: DownloadOptions,
    reporter: Reporter,
) -> Book:
    """只解析书籍信息与目录，供 GUI 展示分卷。"""
    ref = resolve_book_ref(url)
    reporter.log(f"站点：{SITE_NAMES[ref.site]}")
    http = HttpClient(
        timeout=options.timeout,
        delay=options.delay,
        proxy=options.proxy,
        cookie=options.cookie,
        user_agent=options.user_agent,
    )
    client = SiteClient(ref.site, http, reporter)
    reporter.progress(0, 1, "获取书籍信息")
    try:
        book = fetch_book(ref, client, reporter)
    finally:
        http.close()
    reporter.progress(1, 1, "解析完成")
    return book


def _checkpoint_path(output_dir: Path, book: Book, chapter: Chapter) -> Path:
    ident = chapter.chapter_id or hashlib.sha1(chapter.path.encode("utf-8")).hexdigest()[:16]
    key = re.sub(r"[^\w.-]+", "_", f"{book.site}-{book.book_id}-{ident}")
    return Path(output_dir) / ".novel_v2_checkpoints" / f"{key}.json"


def _save_chapter_checkpoint(output_dir: Path, book: Book, chapter: Chapter) -> None:
    blocks = []
    for block in chapter.blocks:
        if isinstance(block, TextBlock):
            blocks.append({"type": "text", "text": block.text})
        elif isinstance(block, ImageBlock):
            blocks.append({"type": "image", "url": block.url, "alt": block.alt})
    if not any(item.get("type") == "text" and item.get("text", "").strip() for item in blocks):
        return
    target = _checkpoint_path(output_dir, book, chapter)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(".json.tmp")
        tmp.write_text(
            json.dumps(
                {"chapter_id": chapter.chapter_id, "path": chapter.path, "blocks": blocks},
                ensure_ascii=False,
            ),
            "utf-8",
        )
        os.replace(tmp, target)
    except OSError:
        pass


def _load_chapter_checkpoint(output_dir: Path, book: Book, chapter: Chapter) -> list[Any]:
    source = _checkpoint_path(output_dir, book, chapter)
    try:
        payload = json.loads(source.read_text("utf-8"))
    except (OSError, ValueError):
        return []
    if str(payload.get("chapter_id") or "") != str(chapter.chapter_id or ""):
        return []
    if str(payload.get("path") or "") != str(chapter.path or ""):
        return []
    blocks: list[Any] = []
    for item in payload.get("blocks") or []:
        if not isinstance(item, dict):
            continue
        if item.get("type") == "text" and str(item.get("text") or "").strip():
            blocks.append(TextBlock(str(item.get("text"))))
        elif item.get("type") == "image" and str(item.get("url") or ""):
            blocks.append(ImageBlock(str(item["url"]), str(item.get("alt") or "")))
    if not any(isinstance(block, TextBlock) for block in blocks):
        return []
    return blocks


def _clear_chapter_checkpoints(
    output_dir: Path, book: Book, chapters: list[Chapter]
) -> None:
    for chapter in chapters:
        try:
            _checkpoint_path(output_dir, book, chapter).unlink(missing_ok=True)
        except OSError:
            pass


def _fetch_chapters(
    chapters: list[Chapter],
    book: Book,
    site: str,
    options: DownloadOptions,
    reporter: Reporter,
    main_client: SiteClient,
    browser: Optional[Any],
    progress_base: int,
    progress_total: int,
    images: Optional["_ImagePipeline"] = None,
) -> None:
    cancel_event = options.cancel_event

    def stopped() -> bool:
        return cancel_event is not None and cancel_event.is_set()

    # 新版固定串行：一次只抓一章，章与章之间留 5 秒。
    workers = 1
    if workers <= 1:
        for index, chapter in enumerate(chapters, 1):
            if stopped():
                raise DownloadCancelled("用户已停止")
            label = chapter.display_title
            if chapter.volume and chapter.volume != "正文":
                label = f"{chapter.volume} / {label}"
            reporter.log(f"[{index}/{len(chapters)}] {label}")
            if not options.resume:
                chapter.blocks = []
            from_disk = False
            if options.resume and not chapter.blocks:
                chapter.blocks = _load_chapter_checkpoint(options.output_dir, book, chapter)
                from_disk = bool(chapter.blocks)
            if options.resume and chapter.blocks:
                reporter.log(
                    "    ↻ 从磁盘检查点恢复正文"
                    if from_disk
                    else "    ↻ 复用已抓取的正文（续传）"
                )
            else:
                try:
                    chapter.blocks = _retry_chapter(
                        main_client, book, chapter, reporter, browser=browser,
                        cancel_event=cancel_event,
                    )
                except ChapterContentError as exc:
                    raise DownloadError(
                        f"{exc}\n\n本卷未生成；之前已完成的卷已保存在输出目录。请稍后重试。"
                    ) from exc
            _save_chapter_checkpoint(options.output_dir, book, chapter)
            text_here = sum(1 for b in chapter.blocks if isinstance(b, TextBlock))
            image_here = sum(1 for b in chapter.blocks if isinstance(b, ImageBlock))
            if images is not None:
                images.submit_chapter(chapter)
            reporter.log(f"    正文 {text_here} 段，插图 {image_here} 张")
            reporter.progress(
                progress_base + index,
                progress_total,
                f"已完成 {index}/{len(chapters)} 章",
            )
            if index < len(chapters):
                if cancel_event is not None:
                    cancel_event.wait(5.0)
                else:
                    time.sleep(5.0)
        return

    pool = _ChapterClientPool(site, options, reporter, preferred_host=main_client.host)

    def worker(chapter: Chapter) -> list[Any]:
        if stopped():
            raise DownloadCancelled("用户已停止")
        if options.resume and chapter.blocks:
            return chapter.blocks
        return _retry_chapter(
            pool.get(), book, chapter, reporter, browser=browser,
            cancel_event=cancel_event,
        )

    executor = ThreadPoolExecutor(max_workers=workers)
    futures = {}
    try:
        for chapter in chapters:
            futures[executor.submit(worker, chapter)] = chapter
        completed = 0
        for future in as_completed(futures):
            chapter = futures[future]
            if stopped():
                for pending in futures:
                    pending.cancel()
                raise DownloadCancelled("用户已停止")
            try:
                chapter.blocks = future.result()
            except DownloadCancelled:
                for pending in futures:
                    pending.cancel()
                raise
            except Exception as exc:
                for pending in futures:
                    pending.cancel()
                raise DownloadError(
                    f"第 {chapter.number} 章《{chapter.display_title}》失败：{exc}\n"
                    "本卷未生成；之前已完成的卷已保存在输出目录。"
                ) from exc
            completed += 1
            text_here = sum(1 for b in chapter.blocks if isinstance(b, TextBlock))
            image_here = sum(1 for b in chapter.blocks if isinstance(b, ImageBlock))
            if images is not None:
                images.submit_chapter(chapter)
            reporter.log(
                f"[{completed}/{len(chapters)}] {chapter.volume} / {chapter.display_title}"
                f"（{text_here} 段，{image_here} 图）"
            )
            reporter.progress(
                progress_base + completed,
                progress_total,
                f"已完成 {completed}/{len(chapters)} 章",
            )
    except Exception:
        executor.shutdown(wait=False, cancel_futures=True)
        raise
    else:
        executor.shutdown(wait=True)


class _ImagePipeline:
    """插图流水线：某章正文一到手，就立刻把该章插图丢进线程池。

    旧实现要等全书正文抓完才开始下插图，这里让两者重叠，整本书少一个
    「纯插图阶段」的等待时间。
    """

    def __init__(
        self,
        image_store: ImageStore,
        options: DownloadOptions,
        reporter: Reporter,
        site: str,
        client: SiteClient,
    ) -> None:
        self.image_store = image_store
        self.reporter = reporter
        self.site = site
        self.client = client
        self.cancel_event = options.cancel_event
        # 正文已经固定串行，插图也只用一条下载线程，避免再次触发站点限流。
        self.workers = 1
        self._executor = ThreadPoolExecutor(max_workers=self.workers)
        self._futures: list[Any] = []
        self._seen: set[str] = set()
        self._lock = threading.Lock()
        self.submitted = 0
        self._reported = 0

    def _referer(self, chapter: Chapter) -> str:
        if self.site == "linovelib":
            return (
                "https://www.linovelib.com" + chapter.path
                if chapter.path.startswith("/")
                else chapter.path
            )
        return self.client.absolute(chapter.path)

    def submit_chapter(self, chapter: Chapter) -> None:
        referer = self._referer(chapter)
        for block in chapter.blocks:
            if isinstance(block, ImageBlock):
                self.submit(block.url, referer, block.alt)

    def submit(
        self,
        url: str,
        referer: str,
        alt: str = "",
        is_cover: bool = False,
    ) -> None:
        with self._lock:
            key = ("cover|" if is_cover else "") + url
            if key in self._seen:
                return
            self._seen.add(key)
            self.submitted += 1
        self._futures.append(
            self._executor.submit(self.image_store.add, url, referer, alt, is_cover)
        )

    def wait_pending(self, label: str = "") -> None:
        """等目前已提交的插图下完；线程池留着给下一卷继续用。"""
        pending, self._futures = self._futures, []
        for future in pending:
            while not future.done():
                if self.cancel_event is not None and self.cancel_event.is_set():
                    raise DownloadCancelled("用户已停止")
                time.sleep(0.1)
            try:
                future.result()
            except Exception as exc:  # ImageStore.add 内部已捕获，这里只是兜底
                self.reporter.log(f"  ! 插图任务失败：{exc}")
        delta = self.submitted - self._reported
        if delta > 0:
            self._reported = self.submitted
            prefix = f"{label} " if label else ""
            self.reporter.log(
                f"插图：{prefix}{delta} 张（{self.workers} 线程，与正文并行）"
            )

    def close(self) -> None:
        try:
            self._executor.shutdown(wait=True, cancel_futures=True)
        except Exception:
            pass


def _pid_is_running(pid: int) -> bool:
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


class _DownloadLock:
    """输出目录级单实例锁：避免两个窗口同时往同一批文件里写。"""

    NAME = ".novel_v2.lock"

    def __init__(self, output_dir: Path) -> None:
        self.path = Path(output_dir) / self.NAME
        self.acquired = False

    def acquire(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        for _attempt in range(2):
            try:
                descriptor = os.open(
                    self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY
                )
            except FileExistsError:
                holder = 0
                try:
                    holder = int(json.loads(self.path.read_text(encoding="utf-8")).get("pid") or 0)
                except Exception:
                    holder = 0
                if holder and holder != os.getpid() and _pid_is_running(holder):
                    raise DownloadError(
                        "输出目录里已有另一个下载任务在运行"
                        f"（PID {holder}）。\n请等它结束，或关掉另一个下载器窗口后再试。"
                    )
                try:
                    self.path.unlink()
                except Exception:
                    pass
                continue
            else:
                with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
                    json.dump({"pid": os.getpid(), "ts": time.time()}, handle)
                self.acquired = True
                return
        raise DownloadError("无法获取输出目录锁，请稍后重试。")

    def release(self) -> None:
        if not self.acquired:
            return
        try:
            self.path.unlink()
        except Exception:
            pass
        self.acquired = False


def download_novel(
    url: str,
    options: DownloadOptions,
    reporter: Reporter,
    prepared_book: Optional[Book] = None,
) -> DownloadResult:
    started = time.monotonic()
    options.output_dir = Path(options.output_dir).expanduser().resolve()
    options.output_dir.mkdir(parents=True, exist_ok=True)
    lock = _DownloadLock(options.output_dir)
    lock.acquire()
    try:
        return _download_novel_locked(url, options, reporter, prepared_book, started)
    finally:
        lock.release()


def _download_novel_locked(
    url: str,
    options: DownloadOptions,
    reporter: Reporter,
    prepared_book: Optional[Book],
    started: float,
) -> DownloadResult:
    options.font_size = min(72.0, max(6.0, float(options.font_size or DEFAULT_FONT_SIZE)))
    options.workers = max(1, min(12, int(options.workers or 1)))
    cancel_event = options.cancel_event

    def check_cancel() -> None:
        if cancel_event is not None and cancel_event.is_set():
            raise DownloadCancelled("用户已停止")

    ref = resolve_book_ref(url)
    reporter.log(f"站点：{SITE_NAMES[ref.site]}")
    http = HttpClient(
        timeout=options.timeout,
        delay=options.delay,
        proxy=options.proxy,
        cookie=options.cookie,
        user_agent=options.user_agent,
    )
    client = SiteClient(ref.site, http, reporter)
    reporter.progress(0, 1, "获取书籍信息")
    if prepared_book is not None:
        book = prepared_book
        parsed = urlparse(book.book_url)
        base_host = f"{parsed.scheme}://{parsed.netloc}" if parsed.scheme else ""
        if base_host in client.hosts:
            client.host_index = client.hosts.index(base_host)
        reporter.log("复用已解析的书籍信息")
    else:
        book = fetch_book(ref, client, reporter)

    groups = _select_volume_groups(book.chapters, options.volume_indices)
    chapters = [chapter for _volume, items in groups for chapter in items]
    for _volume, items in groups:
        for index, chapter in enumerate(items, 1):
            chapter.number = index
    total_chapters = len(chapters)

    temp_root = Path(tempfile.mkdtemp(prefix="novel_dl_"))
    image_http = _ThreadedHttpClient(options)
    image_store = ImageStore(
        temp_root / "images", image_http, reporter, enabled=options.images
    )
    images_pipeline: Optional[_ImagePipeline] = None
    if options.images:
        images_pipeline = _ImagePipeline(image_store, options, reporter, ref.site, client)
    browser: Optional[Any] = None
    if ref.site == "linovelib" and options.browser:
        try:
            from novel_v2_browser_reader import BrowserPool

            pool_size = max(1, min(3, int(os.environ.get("NOVEL_V2_BROWSERS", "1") or 1)))
            browser = BrowserPool(
                size=pool_size,
                browser_path=options.browser_path,
                proxy=options.proxy,
                log=reporter.debug,
                cookie=options.cookie or "",
            )
            reporter.log(f"已启用 Headless 浏览器池（最多 {pool_size} 个会话，linovelib 正确段序）")
        except Exception as exc:
            reporter.log(f"  ! 浏览器不可用，改用普通解析（linovelib 可能出现段序问题）：{exc}")

    try:
        total_steps = total_chapters + len(groups) + 2
        reporter.progress(0, total_steps, "准备正文")
        # 封面只用于原来的卷首页；现在默认不生成卷首页，就不必再下封面
        reporter.progress(1, total_steps, "开始下载正文")

        reporter.log(
            "正文单线程串行抓取（单窗口浏览器，章节/分页间隔 5 秒）"
        )

        outputs: list[VolumeOutput] = []
        chapters_done = 0
        for volume_index, (volume, items) in enumerate(groups):
            check_cancel()
            reporter.log(
                f"开始第 {volume_index + 1}/{len(groups)} 卷：{volume}（{len(items)} 章）"
            )
            if options.resume:
                resumed_path = _find_resumable_volume(options.output_dir, book.title, volume)
                if resumed_path is not None and _docx_chapter_heading_count(resumed_path) == len(items):
                    chapters_done += len(items)
                    outputs.append(
                        VolumeOutput(
                            index=volume_index + 1,
                            volume=volume,
                            path=resumed_path,
                            chapter_count=len(items),
                            image_count=_docx_drawing_count(resumed_path),
                            missing_images=0,
                        )
                    )
                    reporter.log(
                        f"  ↻ 断点继续：跳过已完成第 {volume_index + 1}/{len(groups)} 卷："
                        f"{resumed_path.name}（{_docx_drawing_count(resumed_path)} 张插图）"
                    )
                    reporter.progress(
                        1 + total_chapters + volume_index,
                        total_steps,
                        f"已跳过第 {volume_index + 1}/{len(groups)} 卷（已完成）",
                    )
                    continue
                if resumed_path is not None:
                    reporter.log(
                        f"  ! 已有的 {resumed_path.name} 章节不完整"
                        f"（{_docx_chapter_heading_count(resumed_path)}/{len(items)} 章），重新生成本卷"
                    )
            # 逐卷处理：本卷章节抓完、插图下完就立刻生成并保存这一卷。
            # 不再等整本书，中途失败也不会丢掉前面已经完成的卷。
            _fetch_chapters(
                items,
                book,
                ref.site,
                options,
                reporter,
                client,
                browser,
                progress_base=1 + chapters_done,
                progress_total=total_steps,
                images=images_pipeline,
            )
            chapters_done += len(items)
            check_cancel()

            if images_pipeline is not None:
                images_pipeline.wait_pending(f"第 {volume_index + 1} 卷")
            check_cancel()

            reporter.progress(
                1 + total_chapters + volume_index,
                total_steps,
                f"生成第 {volume_index + 1}/{len(groups)} 卷",
            )
            filename = volume_docx_stem(book.title, volume) + ".docx"
            destination = options.output_dir / filename
            if not options.overwrite:
                destination = unique_path(destination)
            check_cancel()
            reporter.log(f"生成卷 {volume_index + 1}/{len(groups)}：{volume}")
            embedded, missing = build_docx(
                destination,
                book,
                items,
                image_store,
                reporter,
                font_size=options.font_size,
                volume_title=volume,
            )
            outputs.append(
                VolumeOutput(
                    index=volume_index + 1,
                    volume=volume,
                    path=destination,
                    chapter_count=len(items),
                    image_count=embedded,
                    missing_images=missing,
                )
            )
            reporter.log(
                f"    已保存：{destination.name}"
                f"（{destination.stat().st_size / 1024 / 1024:.2f} MB，"
                f"{len(items)} 章，{embedded} 张插图）"
            )
            # 本卷 DOCX 已经完整生成，清理对应检查点，避免以后重新下载时沿用旧正文。
            _clear_chapter_checkpoints(options.output_dir, book, items)

        check_cancel()
        elapsed = time.monotonic() - started
        reporter.progress(total_steps, total_steps, "完成")
        total_images = sum(item.image_count for item in outputs)
        total_missing = sum(item.missing_images for item in outputs)
        reporter.log(
            f"全部完成：{len(outputs)} 卷，{total_chapters} 章，"
            f"{total_images} 张插图，用时 {elapsed:.1f} 秒"
        )
        for item in outputs:
            reporter.log(f"  {item.path}")
        if total_missing:
            reporter.log(f"  ! 有 {total_missing} 张插图未能嵌入。")
        return DownloadResult(
            paths=[item.path for item in outputs],
            book=book,
            volumes=outputs,
            chapter_count=total_chapters,
            image_count=total_images,
            missing_images=total_missing,
            elapsed=elapsed,
        )
    finally:
        if images_pipeline is not None:
            images_pipeline.close()
        if browser is not None:
            try:
                browser.close()
            except Exception:
                pass
        try:
            http.close()
        except Exception:
            pass
        shutil.rmtree(temp_root, ignore_errors=True)


# ---------------------------------------------------------------------------
# 命令行
# ---------------------------------------------------------------------------


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="novel_dl.py",
        description="从 wenku8 / linovelib 下载小说，每一整卷生成一个 DOCX。",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "示例：\n"
            "  python novel_dl.py https://www.wenku8.com/book/1.htm\n"
            "  python novel_dl.py <链接> --volumes 1-3,5\n"
            "  python novel_dl.py <链接> --list-volumes\n"
        ),
    )
    parser.add_argument("url", nargs="?", help="书籍页、目录页或章节页链接")
    parser.add_argument(
        "--volumes",
        help="只下载指定卷，例如 1-3,5；不填为全部",
    )
    parser.add_argument(
        "--list-volumes",
        action="store_true",
        help="只列出分卷与章节数，不下载",
    )
    parser.add_argument("--output", "-o", help="输出目录")
    parser.add_argument("--no-images", action="store_true", help="不下载插图")
    parser.add_argument("--no-browser", action="store_true", help="不启用浏览器渲染")
    parser.add_argument("--proxy", help="代理地址，例如 http://127.0.0.1:7890")
    parser.add_argument("--cookie", help="Cookie 字符串")
    parser.add_argument("--workers", type=int, default=1, help="并发章节数（新版固定串行，保留参数兼容）")
    parser.add_argument("--resume", action="store_true", help="从检查点续传")
    parser.add_argument("--overwrite", action="store_true", help="覆盖同名输出")
    parser.add_argument("--verbose", "-v", action="store_true", help="输出调试日志")
    parser.add_argument("--version", action="version", version=f"%(prog)s {APP_VERSION}")
    return parser


def parse_volume_spec(spec: Optional[str], total: int) -> Optional[list[int]]:
    """把 '1-3,5' 解析成 0-based 索引；空值表示全部。"""
    if not spec or not spec.strip():
        return None
    result: list[int] = []
    for part in re.split(r"[,，\s]+", spec.strip()):
        if not part:
            continue
        if "-" in part:
            left, right = part.split("-", 1)
            try:
                start, end = int(left), int(right)
            except ValueError:
                raise DownloadError(f"卷范围格式不正确：{part}")
            if start > end:
                start, end = end, start
            for number in range(start, end + 1):
                if 1 <= number <= total and number - 1 not in result:
                    result.append(number - 1)
        else:
            try:
                number = int(part)
            except ValueError:
                raise DownloadError(f"卷序号格式不正确：{part}")
            if 1 <= number <= total and number - 1 not in result:
                result.append(number - 1)
    if not result:
        raise DownloadError(f"没有有效的卷序号：输入 {spec!r}，共 {total} 卷。")
    result.sort()
    return result


def run_cli(args: argparse.Namespace) -> int:
    if not args.url:
        build_arg_parser().print_help()
        return 2
    reporter = Reporter(verbose=bool(getattr(args, "verbose", False)))
    font_size = read_wps_font_size() or DEFAULT_FONT_SIZE
    reporter.log(f"字号：{font_size:g}pt（WPS 检测结果或默认值）")
    saved_output = load_settings().get("output_dir")
    output_dir = (
        Path(args.output).expanduser()
        if getattr(args, "output", None)
        else (Path(str(saved_output)).expanduser() if saved_output else Path("downloads"))
    )
    options = DownloadOptions(
        output_dir=output_dir,
        images=not getattr(args, "no_images", False),
        font_size=font_size,
        workers=int(getattr(args, "workers", 1) or 1),
        browser=not getattr(args, "no_browser", False),
        proxy=getattr(args, "proxy", None),
        cookie=getattr(args, "cookie", None),
        resume=bool(getattr(args, "resume", False)),
        overwrite=bool(getattr(args, "overwrite", False)),
        verbose=bool(getattr(args, "verbose", False)),
    )
    try:
        book = parse_novel(args.url, options, reporter)
        groups = _select_volume_groups(book.chapters, None)
        if args.list_volumes:
            print(f"《{book.title}》 {book.author or '作者未知'}：{len(groups)} 卷")
            for index, (volume, items) in enumerate(groups, 1):
                print(f"  {index:>2}. {volume}（{len(items)} 章）")
            return 0
        options.volume_indices = parse_volume_spec(args.volumes, len(groups))
        result = download_novel(args.url, options, reporter, prepared_book=book)
        for path in result.paths:
            print(path)
        print(
            f"完成：{len(result.volumes)} 卷，{result.chapter_count} 章，"
            f"{result.image_count} 张插图，用时 {result.elapsed:.1f} 秒"
        )
        return 0
    except KeyboardInterrupt:
        print("\n已取消。", file=sys.stderr)
        return 130
    except DownloadCancelled:
        print("\n已停止。", file=sys.stderr)
        return 130
    except DownloadError as exc:
        print(f"\n错误：{exc}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"\n未预期的错误：{exc}", file=sys.stderr)
        return 1


# ---------------------------------------------------------------------------
# 图形界面
# ---------------------------------------------------------------------------


def _legacy_launch_gui(initial_url: str = "") -> int:
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk
    from tkinter.scrolledtext import ScrolledText

    class App:
        def __init__(self, root: tk.Tk) -> None:
            self.root = root
            self.events: "queue.Queue[tuple[str, Any]]" = queue.Queue()
            self.worker: Optional[threading.Thread] = None
            self.last_output: Optional[Path] = None
            self._build(initial_url)
            self.root.after(100, self._poll)

        def _build(self, initial_url: str) -> None:
            self.root.title(f"{APP_NAME} {APP_VERSION} · DOCX 插图版")
            self.root.geometry("840x680")
            self.root.minsize(700, 520)
            try:
                self.root.configure(bg="#f7f7f8")
                style = ttk.Style(self.root)
                if "vista" in style.theme_names():
                    style.theme_use("vista")
                default_font = ("Microsoft YaHei UI", 10)
                self.root.option_add("*Font", default_font)
                style.configure("Title.TLabel", font=("Microsoft YaHei UI", 16, "bold"))
                style.configure("Hint.TLabel", foreground="#777")
                style.configure("Accent.TButton", font=("Microsoft YaHei UI", 10, "bold"))
            except Exception:
                pass

            outer = ttk.Frame(self.root, padding=18)
            outer.pack(fill="both", expand=True)
            outer.columnconfigure(1, weight=1)

            ttk.Label(outer, text=APP_NAME, style="Title.TLabel").grid(
                row=0, column=0, columnspan=3, sticky="w"
            )
            ttk.Label(
                outer,
                text="从 wenku8 或 linovelib 下载正文与插图，打包为黑体 11pt 的 DOCX。",
                style="Hint.TLabel",
            ).grid(row=1, column=0, columnspan=3, sticky="w", pady=(2, 14))

            ttk.Label(outer, text="书籍链接").grid(row=2, column=0, sticky="w", padx=(0, 8))
            self.url_var = tk.StringVar(value=initial_url)
            self.url_entry = ttk.Entry(outer, textvariable=self.url_var)
            self.url_entry.grid(row=2, column=1, columnspan=2, sticky="ew", ipady=4)
            ttk.Label(
                outer,
                text="支持书籍页 / 目录页 / 章节页，例如 https://www.wenku8.com/book/1.htm",
                style="Hint.TLabel",
            ).grid(row=3, column=1, columnspan=2, sticky="w", pady=(3, 10))

            ttk.Label(outer, text="保存目录").grid(row=4, column=0, sticky="w", padx=(0, 8))
            default_dir = Path.home() / "Downloads" / "轻小说"
            self.dir_var = tk.StringVar(value=str(default_dir))
            self.dir_entry = ttk.Entry(outer, textvariable=self.dir_var)
            self.dir_entry.grid(row=4, column=1, sticky="ew", ipady=4)
            ttk.Button(outer, text="选择…", command=self._choose_dir).grid(
                row=4, column=2, padx=(8, 0)
            )

            options = ttk.LabelFrame(outer, text="选项", padding=(12, 9))
            options.grid(row=5, column=0, columnspan=3, sticky="ew", pady=14)
            options.columnconfigure(3, weight=1)
            self.images_var = tk.BooleanVar(value=True)
            ttk.Checkbutton(options, text="下载并内嵌插图与封面", variable=self.images_var).grid(
                row=0, column=0, sticky="w"
            )
            ttk.Label(options, text="代理").grid(row=0, column=1, padx=(18, 5))
            self.proxy_var = tk.StringVar()
            ttk.Entry(options, textvariable=self.proxy_var, width=28).grid(
                row=0, column=2, sticky="w"
            )
            ttk.Label(
                options, text="可选，例：http://127.0.0.1:7890", style="Hint.TLabel"
            ).grid(row=0, column=3, sticky="w", padx=(8, 0))
            self.browser_var = tk.BooleanVar(value=True)
            ttk.Checkbutton(
                options,
                text="使用 Edge/Chrome 渲染 linovelib（避免段落乱序，推荐）",
                variable=self.browser_var,
            ).grid(row=1, column=0, columnspan=4, sticky="w", pady=(7, 0))

            actions = ttk.Frame(outer)
            actions.grid(row=6, column=0, columnspan=3, sticky="ew")
            actions.columnconfigure(2, weight=1)
            self.start_btn = ttk.Button(
                actions, text="开始下载", style="Accent.TButton", command=self._start
            )
            self.start_btn.grid(row=0, column=0, sticky="w")
            self.open_btn = ttk.Button(
                actions, text="打开文件夹", command=self._open_folder, state="disabled"
            )
            self.open_btn.grid(row=0, column=1, padx=(8, 0))
            self.status_var = tk.StringVar(value="就绪")
            ttk.Label(actions, textvariable=self.status_var, style="Hint.TLabel").grid(
                row=0, column=2, sticky="e"
            )

            self.progress = ttk.Progressbar(outer, mode="determinate", maximum=100)
            self.progress.grid(row=7, column=0, columnspan=3, sticky="ew", pady=(12, 8))

            self.log = ScrolledText(
                outer,
                height=15,
                wrap="word",
                font=("Microsoft YaHei UI", 9),
                bg="#ffffff",
                relief="solid",
                borderwidth=1,
                state="disabled",
            )
            self.log.grid(row=8, column=0, columnspan=3, sticky="nsew")
            outer.rowconfigure(8, weight=1)
            self.log.tag_configure("warn", foreground="#b45f06")
            self.log.tag_configure("error", foreground="#b00020")
            self.log.tag_configure("ok", foreground="#1b5e20")

            self._append_log(f"{APP_NAME} {APP_VERSION} 已就绪。")
            self.url_entry.focus_set()
            self.url_entry.bind("<Return>", lambda _event: self._start())

        def _choose_dir(self) -> None:
            folder = filedialog.askdirectory(initialdir=self.dir_var.get() or str(Path.home()))
            if folder:
                self.dir_var.set(folder)

        def _append_log(self, text: str) -> None:
            tag = None
            if text.startswith("  !") or "失败" in text:
                tag = "warn"
            if text.startswith("错误") or "错误：" in text:
                tag = "error"
            if text.startswith("完成"):
                tag = "ok"
            self.log.configure(state="normal")
            self.log.insert("end", text + "\n", tag)
            self.log.see("end")
            self.log.configure(state="disabled")

        def _set_busy(self, busy: bool) -> None:
            self.start_btn.configure(state="disabled" if busy else "normal")
            self.url_entry.configure(state="disabled" if busy else "normal")
            self.dir_entry.configure(state="disabled" if busy else "normal")
            if not busy and self.last_output:
                self.open_btn.configure(state="normal")

        def _start(self) -> None:
            if self.worker and self.worker.is_alive():
                return
            url = self.url_var.get().strip()
            if not url:
                messagebox.showwarning("缺少链接", "请先粘贴书籍链接。")
                return
            output = self.dir_var.get().strip()
            if not output:
                messagebox.showwarning("缺少目录", "请选择保存目录。")
                return
            self.last_output = None
            self.open_btn.configure(state="disabled")
            self.progress.configure(value=0)
            self.status_var.set("正在连接…")
            self._set_busy(True)
            self.log.configure(state="normal")
            self.log.delete("1.0", "end")
            self.log.configure(state="disabled")
            self._append_log("开始任务…")

            options = DownloadOptions(
                output_dir=Path(output),
                images=self.images_var.get(),
                font_size=read_wps_font_size() or DEFAULT_FONT_SIZE,
                workers=1,
                proxy=self.proxy_var.get().strip() or None,
                browser=self.browser_var.get(),
            )
            self.worker = threading.Thread(
                target=self._run, args=(url, options), daemon=True
            )
            self.worker.start()

        def _run(self, url: str, options: DownloadOptions) -> None:
            reporter = Reporter(
                log_callback=lambda message: self.events.put(("log", message)),
                progress_callback=lambda done, total, label: self.events.put(
                    ("progress", (done, total, label))
                ),
            )
            try:
                result = download_novel(url, options, reporter)
                remember_output_dir(str(options.output_dir))
            except DownloadCancelled:
                self.events.put(("cancelled", "已停止"))
            except DownloadError as exc:
                self.events.put(("error", str(exc)))
            except Exception as exc:
                self.events.put(("error", f"未预期的错误：{exc}"))
            else:
                self.events.put(("done", result))

        def _poll(self) -> None:
            try:
                while True:
                    kind, payload = self.events.get_nowait()
                    if kind == "log":
                        self._append_log(str(payload))
                    elif kind == "progress":
                        done, total, label = payload
                        percent = (done / total * 100) if total else 0
                        self.progress.configure(value=percent)
                        if label:
                            self.status_var.set(f"{label}  {percent:.0f}%")
                    elif kind == "error":
                        self._set_busy(False)
                        self.status_var.set("下载失败")
                        self._append_log("错误：" + str(payload))
                        messagebox.showerror("下载失败", str(payload))
                    elif kind == "cancelled":
                        self._set_busy(False)
                        self.status_var.set("已停止")
                        self._append_log("已停止")
                    elif kind == "done":
                        result: DownloadResult = payload
                        self.last_output = result.path
                        self._set_busy(False)
                        self.progress.configure(value=100)
                        self.status_var.set(
                            f"完成 · {result.chapter_count} 章 · {result.image_count} 张插图"
                        )
                        self._append_log(f"文件已保存：{result.path}")
                        messagebox.showinfo(
                            "下载完成",
                            f"《{result.book.title}》已生成：\n\n{result.path}\n\n"
                            f"{result.chapter_count} 章，内嵌 {result.image_count} 张插图。\n"
                            f"全文字体：{FONT_NAME}，字号：{DEFAULT_FONT_SIZE:g}pt。",
                        )
            except queue.Empty:
                pass
            self.root.after(100, self._poll)

        def _open_folder(self) -> None:
            if not self.last_output:
                return
            folder = self.last_output.parent
            try:
                if sys.platform == "win32":
                    os.startfile(str(folder))  # type: ignore[attr-defined]
                elif sys.platform == "darwin":
                    import subprocess

                    subprocess.Popen(["open", str(folder)])
                else:
                    import subprocess

                    subprocess.Popen(["xdg-open", str(folder)])
            except Exception as exc:
                messagebox.showwarning("无法打开文件夹", str(exc))

    root = tk.Tk()
    App(root)
    root.mainloop()
    return 0


# ---------------------------------------------------------------------------
# 入口
# ---------------------------------------------------------------------------


def launch_gui(initial_url: str = "") -> int:
    try:
        from gui_app import launch_gui as _launch

        return _launch(initial_url)
    except Exception as exc:
        print(f"gui_app 不可用，回退内置界面：{exc}", file=sys.stderr)
        return _legacy_launch_gui(initial_url)


def _setup_frozen_streams() -> None:
    """Windowed EXE 没有控制台，把输出写入本地日志，方便排查问题。"""
    if not getattr(sys, "frozen", False):
        return
    if sys.stdout is not None and sys.stderr is not None:
        return  # 控制台版 EXE 保留终端输出
    try:
        base = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "NovelDownloader"
        base.mkdir(parents=True, exist_ok=True)
        stream = open(base / "app.log", "a", encoding="utf-8", buffering=1)
    except Exception:
        try:
            stream = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            return
    stream.write(
        f"\n=== {_dt.datetime.now().isoformat(timespec='seconds')} "
        f"启动 {APP_NAME} {APP_VERSION} argv={sys.argv!r} ===\n"
    )
    stream.flush()
    sys.stdout = stream
    sys.stderr = stream


def main(argv: Optional[list[str]] = None) -> int:
    _setup_frozen_streams()
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    if not args.url:
        if args.list_volumes or args.volumes:
            parser.error("使用 --list-volumes / --volumes 时必须提供书籍链接。")
        try:
            return launch_gui("")
        except Exception as exc:
            print(f"无法启动图形界面：{exc}\n请使用命令行：python novel_dl.py <链接>", file=sys.stderr)
            try:
                import tkinter.messagebox as _mb

                _mb.showerror("启动失败", f"{exc}\n\n请查看日志或改用命令行。")
            except Exception:
                pass
            return 1
    return run_cli(args)


if __name__ == "__main__":
    raise SystemExit(main())
