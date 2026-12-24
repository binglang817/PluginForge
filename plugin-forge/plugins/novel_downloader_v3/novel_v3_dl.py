from __future__ import annotations

import datetime as _dt
import html as _html
import io
import json
import re
import time
import urllib.parse
import urllib.request
import uuid
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional

from novel_v3_docx import DEFAULT_FONT_SIZE, build_docx


class V3Error(Exception):
    pass


API_HOSTS = [
    "api.copy202601.com",
    "api.copy2000.online",
    "api.2026copy.com",
    "api.mangacopy.com",
    "api.copy-manga.com",
]
APP_VERSION = "3.1.1"
VERSION_CODE = "85"


def _api_headers() -> dict[str, str]:
    now = _dt.datetime.now(_dt.timezone(_dt.timedelta(hours=8)))
    return {
        "User-Agent": f"COPY/{APP_VERSION}",
        "Accept": "application/json",
        "source": "copyApp",
        "platform": "3",
        "version": APP_VERSION,
        "versioncode": VERSION_CODE,
        "region": "1",
        "webp": "1",
        "Referer": f"com.copymanga.app-{APP_VERSION}",
        "dt": now.strftime("%Y.%m.%d"),
        "Authorization": "Token ",
    }


def _api_get(path: str, params: Optional[dict[str, str]] = None) -> dict[str, Any]:
    errors: list[str] = []
    for host in list(API_HOSTS):
        query = dict(params or {})
        query.setdefault("platform", "3")
        url = f"https://{host}{path}?{urllib.parse.urlencode(query)}"
        try:
            request = urllib.request.Request(url, headers=_api_headers())
            with urllib.request.urlopen(request, timeout=25) as response:
                payload = json.loads(response.read().decode("utf-8", "replace"))
            if int(payload.get("code") or 0) != 200:
                raise V3Error(str(payload.get("message") or "CopyManga 接口返回错误"))
            # 成功的节点排到前面，下次直接使用。
            if API_HOSTS[0] != host:
                API_HOSTS.remove(host)
                API_HOSTS.insert(0, host)
            return payload.get("results") or {}
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{host}: {exc}")
    raise V3Error("CopyManga 接口暂时不可用：" + "；".join(errors[-2:]))


def _search_books(query: str) -> list[dict[str, Any]]:
    result = _api_get(
        "/api/v3/search/books",
        {"q": query, "q_type": "", "limit": "20", "offset": "0"},
    )
    rows = result.get("list") or []
    return [row for row in rows if isinstance(row, dict) and row.get("path_word")]


_QUOTE_PLACEHOLDERS = {
    "「": "\ue000",
    "」": "\ue001",
    "『": "\ue002",
    "』": "\ue003",
}


def to_simplified(text: str) -> str:
    value = str(text or "")
    try:
        from zhconv import convert  # noqa: PLC0415

        for src, dst in _QUOTE_PLACEHOLDERS.items():
            value = value.replace(src, dst)
        value = convert(value, "zh-cn")
        for src, dst in _QUOTE_PLACEHOLDERS.items():
            value = value.replace(dst, src)
        return value
    except Exception:
        return value


def _find_path_word_from_url(value: str) -> str:
    parsed = urllib.parse.urlparse(value)
    path = parsed.path or ""
    match = re.search(r"/(?:book|books|comic)/([^/?#]+)", path, re.I)
    if match:
        return urllib.parse.unquote(match.group(1))
    query = urllib.parse.parse_qs(parsed.query)
    for key in ("path_word", "book", "book_path_word"):
        if query.get(key):
            return str(query[key][0])
    return ""


def _linovelib_title(book_id: str) -> str:
    """只把 linovelib 链接当作书名入口；不读取它的小说正文。"""
    for url in (
        f"https://www.linovelib.com/novel/{book_id}.html",
        f"https://www.linovelib.com/novel/{book_id}/catalog",
    ):
        try:
            request = urllib.request.Request(
                url,
                headers={
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131 Safari/537.36",
                    "Referer": "https://www.linovelib.com/",
                },
            )
            with urllib.request.urlopen(request, timeout=18) as response:
                raw = response.read().decode("utf-8", "ignore")
        except Exception:
            continue
        candidates: list[str] = []
        for pattern in (
            r'<meta[^>]+property=["\']og:novel:book_name["\'][^>]+content=["\']([^"\']+)',
            r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:novel:book_name',
            r"<h1[^>]*>(.*?)</h1>",
            r"<title[^>]*>(.*?)</title>",
        ):
            for match in re.finditer(pattern, raw, re.I | re.S):
                title = _html.unescape(re.sub(r"<[^>]+>", "", match.group(1))).strip()
                title = title.split("小说在线阅读")[0].split("_哔哩")[0].strip()
                if title:
                    candidates.append(title)
        if candidates:
            return max(candidates, key=lambda item: -abs(len(item) - 12))
    raise V3Error("无法从 linovelib 链接读取书名，请直接输入书名或 CopyManga pathWord。")


def resolve_path_word(query: str) -> str:
    value = str(query or "").strip()
    if not value:
        raise V3Error("请输入书名、pathWord 或书籍链接")
    if re.match(r"^https?://", value, re.I):
        parsed = urllib.parse.urlparse(value)
        host = (parsed.hostname or "").lower()
        if "linovelib" in host or "bilinovel" in host:
            match = re.search(r"/novel/(\d+)", parsed.path)
            if not match:
                raise V3Error("无法从链接中识别书号")
            value = _linovelib_title(match.group(1))
        else:
            path_word = _find_path_word_from_url(value)
            if path_word:
                return path_word
            raise V3Error("无法从链接中识别 CopyManga 的 pathWord")
    # 纯 pathWord 先直接查一次详细资料；不匹配再按书名搜索。
    if re.fullmatch(r"[A-Za-z0-9_-]{3,}", value):
        try:
            _api_get(f"/api/v3/book/{urllib.parse.quote(value, safe='')}")
            return value
        except V3Error:
            pass
    rows = _search_books(value)
    if not rows:
        raise V3Error(f"CopyManga 中没有搜索到「{value}」")
    normalized = re.sub(r"\s+", "", value).lower()
    exact = next(
        (
            row
            for row in rows
            if re.sub(r"\s+", "", to_simplified(str(row.get("name") or ""))).lower() == normalized
        ),
        None,
    )
    chosen = exact or rows[0]
    return str(chosen["path_word"])


@dataclass
class TextBlock:
    text: str


@dataclass
class ImageBlock:
    url: str
    alt: str = ""


@dataclass
class Chapter:
    title: str
    blocks: list[Any] = field(default_factory=list)

    @property
    def display_title(self) -> str:
        return self.title


@dataclass
class ImageItem:
    asset_id: str
    filename: str
    path: Path
    url: str
    media_type: str = "image/jpeg"
    size: int = 0
    is_cover: bool = False


@dataclass
class ImageStore:
    items: list[ImageItem] = field(default_factory=list)
    enabled: bool = True
    cover: Any = None


@dataclass
class Volume:
    index: int
    id: str
    name: str
    txt_addr: str
    txt_encoding: str
    contents: list[dict[str, Any]]
    text_chapters: int
    image_count: int


@dataclass
class Book:
    path_word: str
    title: str
    author: str
    description: str
    cover: str
    source_url: str
    volumes: list[Volume]
    chapter_count: int = 0

    @property
    def volume_count(self) -> int:
        return len(self.volumes)


def fetch_book(query: str) -> Book:
    path_word = resolve_path_word(query)
    detail = _api_get(f"/api/v3/book/{urllib.parse.quote(path_word, safe='')}")
    info = detail.get("book") or detail
    title = to_simplified(str(info.get("name") or path_word)).strip()
    authors = []
    for item in info.get("author") or []:
        if isinstance(item, dict) and item.get("name"):
            authors.append(to_simplified(str(item["name"])).strip())
    if authors:
        author = "、".join(authors)
    description = to_simplified(str(info.get("brief") or "")).strip()
    volumes_data = _api_get(
        f"/api/v3/book/{urllib.parse.quote(path_word, safe='')}/volumes"
    )
    rows = volumes_data.get("list") or []
    volumes: list[Volume] = []
    for index, row in enumerate(rows):
        volume_id = str(row.get("id") or "")
        if not volume_id:
            continue
        volume_detail = _api_get(
            f"/api/v3/book/{urllib.parse.quote(path_word, safe='')}/volume/{urllib.parse.quote(volume_id, safe='')}"
        )
        vol = volume_detail.get("volume") or volume_detail
        if volume_detail.get("is_lock") or vol.get("is_lock"):
            raise V3Error(f"《{title}》的《{to_simplified(str(row.get('name') or volume_id))}》需要登录或未解锁，无法下载")
        contents = vol.get("contents") or []
        text_chapters = sum(1 for item in contents if int(item.get("content_type") or 0) == 1)
        image_count = sum(1 for item in contents if int(item.get("content_type") or 0) == 2)
        volumes.append(
            Volume(
                index=len(volumes),
                id=volume_id,
                name=to_simplified(str(row.get("name") or vol.get("name") or f"第{index + 1}卷")).strip(),
                txt_addr=str(vol.get("txt_addr") or "").strip(),
                txt_encoding=str(vol.get("txt_encoding") or "utf-8").strip() or "utf-8",
                contents=contents,
                text_chapters=text_chapters,
                image_count=image_count,
            )
        )
    if not volumes:
        raise V3Error("CopyManga 接口没有返回分卷")
    return Book(
        path_word=path_word,
        title=title,
        author=author,
        description=description,
        cover=to_simplified(str(info.get("cover") or "")),
        source_url=f"https://www.copy4000.com/book/{path_word}",
        volumes=volumes,
        chapter_count=sum(v.text_chapters for v in volumes),
    )


def book_public(book: Book) -> dict[str, Any]:
    return {
        "title": book.title,
        "author": book.author,
        "description": book.description,
        "site": "CopyManga 官方接口",
        "volume_count": book.volume_count,
        "chapter_count": book.chapter_count,
        "volumes": [
            {
                "index": volume.index,
                "name": volume.name,
                "chapters": volume.text_chapters,
                "image_count": volume.image_count,
            }
            for volume in book.volumes
        ],
    }


def _download_bytes(url: str, user_agent: str = "COPY/" + APP_VERSION) -> bytes:
    if not url:
        raise V3Error("图片地址为空")
    request = urllib.request.Request(
        url, headers={"User-Agent": user_agent, "Accept": "*/*"}
    )
    try:
        with urllib.request.urlopen(request, timeout=40) as response:
            return response.read()
    except Exception as exc:  # noqa: BLE001
        raise V3Error(f"下载失败：{exc}") from exc


def _decode_text(raw: bytes, encoding: str) -> str:
    for candidate in (encoding, "utf-8-sig", "utf-8", "gb18030"):
        try:
            return raw.decode(candidate or "utf-8").lstrip("\ufeff")
        except (LookupError, UnicodeDecodeError):
            continue
    return raw.decode("utf-8", "replace").lstrip("\ufeff")


def _clean_text_line(line: str) -> str:
    return to_simplified(_html.unescape(line or "")).strip()


def _clean_entry_title(raw: str, volume_name: str) -> str:
    title = _html.unescape(str(raw or "")).strip()
    if volume_name and title.startswith(volume_name):
        title = title[len(volume_name):].strip()
    title = to_simplified(title)
    title = re.sub(r"^第[一二三四五六七八九十百0-9]+卷\s+", "", title).strip()
    return title or "未命名章节"


def _volume_chapters(volume: Volume, report: Callable[[str], None]) -> list[Chapter]:
    if not volume.txt_addr:
        raise V3Error("该卷没有正文地址，可能未解锁")
    report(f"下载正文：{volume.name}")
    raw = _download_bytes(volume.txt_addr)
    text = _decode_text(raw, volume.txt_encoding)
    lines = text.splitlines()
    chapters: list[Chapter] = []
    image_nodes: list[ImageBlock] = []
    for item in volume.contents:
        kind = int(item.get("content_type") or 0)
        name = str(item.get("name") or "")
        if kind == 1:
            start = max(0, int(item.get("start_lines") or 0))
            end = min(len(lines), int(item.get("end_lines") or 0))
            blocks: list[Any] = []
            for line in lines[start:end]:
                cleaned = _clean_text_line(line)
                if not cleaned:
                    continue
                # 站点 txt 在“后记”范围内附带了一个章节标题行，插图我们按用户选择统一放在卷末。
                if re.fullmatch(r"第[^\s]{0,12}卷\s*插图", cleaned):
                    continue
                blocks.append(TextBlock(cleaned))
            if blocks:
                chapters.append(Chapter(_clean_entry_title(name, volume.name), blocks))
        elif kind == 2:
            url = str(item.get("content") or "").strip()
            if url:
                image_nodes.append(ImageBlock(url, to_simplified(name).strip()))
    if image_nodes:
        chapters.append(Chapter("插图", image_nodes))
    if not chapters:
        raise V3Error("该卷没有可用正文")
    return chapters


def _docx_heading_count(path: Path) -> int:
    try:
        with zipfile.ZipFile(path) as archive:
            xml = archive.read("word/document.xml")
        return xml.count(b'w:val="Heading1"')
    except (OSError, KeyError, zipfile.BadZipFile):
        return 0


def _docx_drawing_count(path: Path) -> int:
    try:
        with zipfile.ZipFile(path) as archive:
            return archive.read("word/document.xml").count(b"<w:drawing")
    except (OSError, KeyError, zipfile.BadZipFile):
        return 0


def _safe_filename(name: str) -> str:
    name = re.sub(r'[\\/:*?"<>|\r\n]+', "_", str(name)).strip().strip(".")
    return name[:120] or "novel"


def _image_extension(data: bytes) -> str:
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if data.startswith(b"GIF87a") or data.startswith(b"GIF89a"):
        return ".gif"
    return ""


def _download_volume(
    book: Book,
    volume: Volume,
    destination: Path,
    tmp_root: Path,
    reporter: Any,
    font_size: float,
    cancel_event: Any,
    progress: Optional[Callable[[int, int, str], None]] = None,
    progress_base: int = 0,
    progress_total: int = 1,
) -> tuple[int, int, int]:
    def log(message: str) -> None:
        if hasattr(reporter, "log"):
            reporter.log(message)
        else:
            reporter(message)

    def check_cancel() -> None:
        if cancel_event is not None and cancel_event.is_set():
            raise RuntimeError("已停止")

    chapters = _volume_chapters(volume, log)
    check_cancel()
    image_blocks: list[ImageBlock] = []
    for chapter in chapters:
        for block in chapter.blocks:
            if isinstance(block, ImageBlock):
                image_blocks.append(block)
    image_store = ImageStore()
    images_dir = tmp_root / f"images-{volume.index}"
    images_dir.mkdir(parents=True, exist_ok=True)
    for number, block in enumerate(image_blocks, 1):
        check_cancel()
        data = _download_bytes(block.url)
        suffix = _image_extension(data)
        if not suffix:
            log(f"  ! 跳过无法识别的图片：{block.url}")
            continue
        filename = f"image_{number:03d}{suffix}"
        path = images_dir / filename
        path.write_bytes(data)
        image_store.items.append(
            ImageItem(
                asset_id=f"img{number:04d}",
                filename=filename,
                path=path,
                url=block.url,
                size=len(data),
            )
        )
        if progress is not None:
            progress(progress_base + 1, progress_total, f"已下载第 {volume.index + 1} 卷插图 {number}/{len(image_blocks)}")
    check_cancel()
    embedded, missing = build_docx(
        destination,
        book,
        chapters,
        image_store,
        reporter,
        font_size=font_size,
        volume_title=volume.name,
    )
    return sum(1 for c in chapters if c.title != "插图"), embedded, missing


def download_book(
    book: Book,
    volume_indices: list[int],
    output_dir: Path,
    font_size: float = DEFAULT_FONT_SIZE,
    images: bool = True,
    resume: bool = False,
    cancel_event: Any = None,
    reporter: Any = None,
    progress: Optional[Callable[[int, int, str], None]] = None,
) -> dict[str, Any]:
    started = time.monotonic()
    output_dir = Path(output_dir).expanduser()
    output_dir.mkdir(parents=True, exist_ok=True)
    tmp_root = output_dir / ".novel_v3_tmp"
    tmp_root.mkdir(parents=True, exist_ok=True)
    paths: list[Path] = []
    all_chapters = 0
    all_images = 0
    chosen = []
    for index in volume_indices:
        if 0 <= index < len(book.volumes):
            chosen.append(book.volumes[index])
    if not chosen:
        raise V3Error("请至少选择一卷")
    for position, volume in enumerate(chosen):
        if cancel_event is not None and cancel_event.is_set():
            raise RuntimeError("已停止")
        destination = output_dir / _safe_filename(f"{book.title} {volume.index + 1}.docx")
        if resume and destination.is_file():
            expected = volume.text_chapters + (1 if volume.image_count else 0)
            if (
                _docx_heading_count(destination) == expected
                and _docx_drawing_count(destination) == volume.image_count
            ):
                paths.append(destination)
                all_chapters += volume.text_chapters
                all_images += volume.image_count
                if reporter is not None and hasattr(reporter, "log"):
                    reporter.log(f"  ↻ 跳过已完成：{destination.name}")
                continue
        if destination.exists() and not resume:
            base = destination
            for count in range(1, 1000):
                candidate = base.with_name(f"{base.stem} ({count}){base.suffix}")
                if not candidate.exists():
                    destination = candidate
                    break
        if destination.exists() and resume and _docx_heading_count(destination) != (
            volume.text_chapters + (1 if volume.image_count else 0)
        ):
            base = destination
            for count in range(1, 1000):
                candidate = base.with_name(f"{base.stem} ({count}){base.suffix}")
                if not candidate.exists():
                    destination = candidate
                    break
        if reporter is not None and hasattr(reporter, "log"):
            reporter.log(f"开始第 {volume.index + 1}/{len(book.volumes)} 卷：{volume.name}")
        chapter_count, embedded, missing = _download_volume(
            book,
            volume,
            destination,
            tmp_root,
            reporter,
            font_size,
            cancel_event,
            progress=progress,
            progress_base=position,
            progress_total=len(chosen),
        )
        paths.append(destination)
        all_chapters += chapter_count
        all_images += embedded
        if reporter is not None and hasattr(reporter, "log"):
            reporter.log(f"  已保存：{destination.name}（{chapter_count} 章，{embedded} 张插图）")
    return {
        "paths": [str(path) for path in paths],
        "volumes": len(paths),
        "chapter_count": all_chapters,
        "image_count": all_images,
        "elapsed": round(time.monotonic() - started, 1),
    }
