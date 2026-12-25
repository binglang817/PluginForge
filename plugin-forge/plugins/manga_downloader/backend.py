"""瓜子漫画 / 包子漫画下载器（PluginForge 动态插件后端）。

只依赖 Python 标准库；PDF 输出遇到非 JPEG 图片时才尝试使用随包 ffmpeg 转换。
"""
from __future__ import annotations

import hashlib
import html
import http.cookiejar
import json
import os
import re
import shutil
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path


UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
GZ_HOST = "guazimanhua.com"
BZ_HOSTS = (
    "baozimh.com",
    "bzmgcn.com",
    "cnbzmg.com",
    "twbzmg.com",
    "twmanga.com",
)
SOURCE_NAMES = {"guazi": "瓜子漫画", "bzmg": "包子漫画"}


class Cancelled(RuntimeError):
    pass


def _is_bz_host(host: str) -> bool:
    host = (host or "").lower().split(":")[0]
    return any(host == item or host.endswith("." + item) for item in BZ_HOSTS)


def _prefix(host: str) -> str:
    host = (host or "").lower().split(":")[0]
    return "guazi" if (host == GZ_HOST or host.endswith("." + GZ_HOST)) else ("bzmg" if _is_bz_host(host) else "")


def _attr(tag: str, name: str) -> str:
    m = re.search(r'\b' + re.escape(name) + r'\s*=\s*(?:"([^"]*)"|\'([^\']*)\'|([^\s>]+))', tag, re.I | re.S)
    if not m:
        return ""
    return html.unescape(m.group(1) or m.group(2) or m.group(3) or "").strip()


def _text(fragment: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", fragment or ""))).strip()


def _safe_name(value: str, limit: int = 80) -> str:
    value = re.sub(r'[\\/:*?"<>|\r\n\t]+', " ", str(value or ""))
    value = re.sub(r"\s+", " ", value).strip(" .")
    return (value or "未命名")[:limit].rstrip(" .") or "未命名"


def _bit_prefix_size(data: bytes) -> int:
    count = 0
    for byte in data:
        if byte == 0:
            count += 8
            continue
        count += 8 - byte.bit_length()
        break
    return count


class _Http:
    """带 Cookie、重试和 gatekeeper SHA-256 PoW 的轻量 HTTP 客户端。"""

    def __init__(self, timeout: int = 35):
        self.timeout = timeout
        self.cookie_jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.cookie_jar))
        self._challenges: set[str] = set()

    def _raw(self, url: str, data: bytes | None = None, headers: dict | None = None, timeout: int | None = None):
        request_headers = {
            "User-Agent": UA,
            "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,zh-TW;q=0.8",
        }
        if headers:
            request_headers.update(headers)
        request = urllib.request.Request(url, data=data, headers=request_headers)
        try:
            with self.opener.open(request, timeout=timeout or self.timeout) as response:
                return response.status, response.geturl(), response.headers, response.read()
        except urllib.error.HTTPError as exc:
            return exc.code, exc.geturl(), exc.headers, exc.read()

    def _solve_gatekeeper(self, page_url: str, body: bytes) -> None:
        text = body.decode("utf-8", "replace")
        match = re.search(r"g\.start\(\{(.*?)\}\);", text, re.S)
        if not match:
            raise RuntimeError("包子漫画访问验证页面格式变化")
        cfg = match.group(1)

        def field(name: str) -> str:
            found = re.search(re.escape(name) + r'\s*:\s*"([^"]+)"', cfg)
            if not found:
                raise RuntimeError(f"包子漫画访问验证缺少字段：{name}")
            return found.group(1)

        challenge_id = field("challengeId")
        ticket = field("ticket")
        verify_url = urllib.parse.urljoin(page_url, field("verifyUrl"))
        bits_match = re.search(r"difficultyBits\s*:\s*(\d+)", cfg)
        bits = int(bits_match.group(1)) if bits_match else 16
        if bits > 24:
            raise RuntimeError("包子漫画访问验证难度异常")
        nonce = 0
        started = time.time()
        while True:
            digest = hashlib.sha256(
                ("gatekeeper-pow-v1:" + challenge_id + ":" + str(nonce)).encode("utf-8")
            ).digest()
            if _bit_prefix_size(digest) >= bits:
                break
            nonce += 1
            if nonce % 20000 == 0 and time.time() - started > 25:
                raise RuntimeError("包子漫画访问验证计算超时")
        payload = json.dumps(
            {"challenge_id": challenge_id, "ticket": ticket, "nonce": str(nonce)}
        ).encode("utf-8")
        parsed = urllib.parse.urlsplit(page_url)
        origin = parsed.scheme + "://" + parsed.netloc
        status, _, _, answer = self._raw(
            verify_url,
            data=payload,
            headers={
                "Content-Type": "application/json",
                "Origin": origin,
                "Referer": page_url,
            },
            timeout=20,
        )
        try:
            result = json.loads(answer)
        except Exception:
            result = {}
        if status != 200 or result.get("status") != "passed":
            raise RuntimeError("包子漫画访问验证未通过，请稍后重试")

    def get(
        self,
        url: str,
        referer: str | None = None,
        headers: dict | None = None,
        retries: int = 3,
        allow_challenge: bool = True,
    ):
        last_error = ""
        for attempt in range(retries):
            request_headers = dict(headers or {})
            if referer:
                request_headers.setdefault("Referer", referer)
            try:
                status, final_url, response_headers, body = self._raw(url, headers=request_headers)
            except Exception as exc:  # noqa: BLE001
                last_error = str(exc)
                if attempt + 1 < retries:
                    time.sleep(0.8 * (attempt + 1))
                    continue
                raise RuntimeError(f"网络请求失败：{last_error}") from exc

            if status == 403 and allow_challenge:
                challenge_url = ""
                challenge_body = b""
                if b"gatekeeperChallenge" in body:
                    challenge_url, challenge_body = final_url, body
                elif b"challenge_required" in body:
                    try:
                        info = json.loads(body)
                        challenge_url = urllib.parse.urljoin(final_url, info["challenge_url"])
                    except Exception:
                        pass
                if challenge_url:
                    try:
                        challenge_page, challenge_body = self._challenge_page(challenge_url, request_headers)
                        self._solve_gatekeeper(challenge_page, challenge_body)
                        continue
                    except Exception as exc:  # noqa: BLE001
                        last_error = str(exc)
                        if attempt + 1 < retries:
                            time.sleep(1.0)
                            continue
                        raise RuntimeError(str(exc)) from exc

            if status == 429 or status >= 500:
                last_error = f"HTTP {status}"
                if attempt + 1 < retries:
                    time.sleep(1.2 * (attempt + 1))
                    continue
                raise RuntimeError(f"站点暂时不可用（HTTP {status}）")
            if status >= 400:
                raise RuntimeError(f"请求失败（HTTP {status}）：{url}")
            return final_url, response_headers, body
        raise RuntimeError(f"请求失败：{last_error or url}")

    def _challenge_page(self, url: str, headers: dict):
        # 不跟随到别的路径，直接读取验证页；Cookie 由同一个 CookieJar 保存。
        request_headers = dict(headers)
        request_headers["Accept"] = "text/html,application/xhtml+xml"
        request = urllib.request.Request(url, headers=request_headers)
        try:
            with self.opener.open(request, timeout=self.timeout) as response:
                return response.geturl(), response.read()
        except urllib.error.HTTPError as exc:
            return exc.geturl(), exc.read()


def _decode(body: bytes) -> str:
    return body.decode("utf-8", "replace")


def _json_ld(html_text: str) -> list:
    result = []
    for match in re.finditer(
        r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
        html_text,
        re.S | re.I,
    ):
        try:
            value = json.loads(match.group(1))
        except Exception:
            continue
        if isinstance(value, dict) and isinstance(value.get("@graph"), list):
            result.extend(value["@graph"])
        elif isinstance(value, dict):
            result.append(value)
    return result


def _guazi_search(http: _Http, job, query: str) -> dict:
    url = "https://www.guazimanhua.com/category.php?keyword=" + urllib.parse.quote(query)
    final_url, _, body = http.get(url)
    page = _decode(body)
    items = []
    for block in re.findall(r'<article class="card">(.*?)</article>', page, re.S | re.I):
        href = re.search(r'<h3>\s*<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', block, re.S | re.I)
        title_a = re.search(r'<h3>\s*<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', block, re.S | re.I)
        if not title_a:
            continue
        href = html.unescape(title_a.group(1))
        title = _text(title_a.group(2))
        comic_id = urllib.parse.parse_qs(urllib.parse.urlsplit(href).query).get("id", [""])[0]
        cover_m = re.search(r'<img[^>]+class="cover"[^>]*>', block, re.I) or re.search(r'<img[^>]+src="([^"]+)"', block, re.I)
        if cover_m and cover_m.lastindex:
            cover = html.unescape(cover_m.group(1))
        else:
            cover = _attr(cover_m.group(0), "src") if cover_m else ""
        meta_m = re.search(r'<div class="meta">(.*?)</div>', block, re.S | re.I)
        meta_parts = [part.strip() for part in _text(meta_m.group(1)).split("·") if part.strip()] if meta_m else []
        score_m = re.search(r'<span class="score">(.*?)</span>', block, re.S | re.I)
        genre_m = re.search(r'<span class="genre">(.*?)</span>', block, re.S | re.I)
        items.append({
            "source": "guazi",
            "source_name": SOURCE_NAMES["guazi"],
            "title": title,
            "url": urllib.parse.urljoin(final_url, href),
            "cover": cover,
            "author": meta_parts[0] if meta_parts else "",
            "tags": meta_parts[1:] if len(meta_parts) > 1 else [],
            "status": _text(genre_m.group(1)) if genre_m else "",
            "score": _text(score_m.group(1)) if score_m else "",
            "comic_id": comic_id,
        })
    total_m = re.search(r"共\s*<b>(\d+)</b>\s*部", page)
    return {
        "source": "guazi",
        "query": query,
        "items": items,
        "total": int(total_m.group(1)) if total_m else len(items),
    }


def _bzmg_search(http: _Http, job, query: str) -> dict:
    url = "https://cn.cnbzmg.com/search?q=" + urllib.parse.quote(query)
    final_url, _, body = http.get(url)
    page = _decode(body)
    starts = [m.start() for m in re.finditer(r'<div class="comics-card\b[^"]*"', page, re.I)]
    items = []
    for idx, start in enumerate(starts):
        end = starts[idx + 1] if idx + 1 < len(starts) else min(len(page), start + 12000)
        block = page[start:end]
        anchor = re.search(r'<a[^>]+href="(/comic/[^"#?]+)"[^>]*>', block, re.I)
        if not anchor:
            continue
        href = html.unescape(anchor.group(1))
        title = _attr(anchor.group(0), "title") or _attr(anchor.group(0), "aria-label")
        if not title:
            h3 = re.search(r"<h3[^>]*>(.*?)</h3>", block, re.S | re.I)
            title = _text(h3.group(1)) if h3 else ""
        cover_m = re.search(r'<amp-img[^>]+src="([^"]+)"', block, re.I)
        cover = html.unescape(cover_m.group(1)) if cover_m else ""
        author_m = re.search(r'<small class="tags[^"]*"[^>]*>(.*?)</small>', block, re.S | re.I)
        author = _text(author_m.group(1)) if author_m else ""
        tags = [_text(x) for x in re.findall(r'<span class="tab[^"]*"[^>]*>(.*?)</span>', block, re.S | re.I)]
        items.append({
            "source": "bzmg",
            "source_name": SOURCE_NAMES["bzmg"],
            "title": title,
            "url": urllib.parse.urljoin(final_url, href),
            "cover": cover,
            "author": author,
            "tags": tags,
            "status": "",
            "score": "",
            "slug": href.rstrip("/").rsplit("/", 1)[-1],
        })
    total_m = re.search(r"相近搜尋結果\s*\((\d+)\)", page) or re.search(r"搜尋結果\s*\((\d+)\)", page)
    return {
        "source": "bzmg",
        "query": query,
        "items": items,
        "total": int(total_m.group(1)) if total_m else len(items),
    }


def _guazi_cover_from_tag(tag: str) -> str:
    return _attr(tag, "src")


def _guazi_chapters(page: str) -> list[dict]:
    marker = page.find("data-chapter-list")
    if marker < 0:
        return []
    open_end = page.find(">", marker)
    close = page.find("</div>", open_end)
    if open_end < 0 or close < 0:
        return []
    block = page[open_end + 1:close]
    anchors = []
    for match in re.finditer(r'<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', block, re.S | re.I):
        href = html.unescape(match.group(1))
        title = _text(match.group(2))
        m = re.search(r"[?&]id=(\d+)", href)
        if not m:
            continue
        anchors.append((m.group(1), title, href))
    anchors.reverse()  # 页面是新话在前，界面按第 1 话到最新话排列
    chapters = []
    seen = set()
    for chapter_id, title, href in anchors:
        if chapter_id in seen:
            continue
        seen.add(chapter_id)
        chapters.append({
            "index": len(chapters) + 1,
            "id": chapter_id,
            "title": title or f"第{len(chapters) + 1}话",
            "url": "https://www.guazimanhua.com/chapter.php?id=" + chapter_id,
        })
    return chapters


def _get_guazi_comic_id(http: _Http, job, raw_url: str) -> str:
    url = raw_url if re.match(r"^https?://", raw_url, re.I) else "https://" + raw_url
    parsed = urllib.parse.urlsplit(url)
    host = parsed.netloc.lower()
    if not (host == GZ_HOST or host.endswith("." + GZ_HOST)):
        raise ValueError("目前只支持瓜子漫画（guazimanhua.com）和包子漫画（cn.cnbzmg.com）链接")
    ids = urllib.parse.parse_qs(parsed.query).get("id", [])
    if "chapter.php" in parsed.path and ids:
        page = _decode(http.get(url)[2])
        m = re.search(r'comic\.php\?id=(\d+)', page)
        if not m:
            raise RuntimeError("无法从章节页找到所属漫画")
        return m.group(1)
    if "comic.php" in parsed.path and ids:
        return ids[0]
    raise ValueError("请粘贴瓜子漫画的作品链接或章节链接")


def _detail_guazi(http: _Http, job, raw_url: str) -> dict:
    comic_id = _get_guazi_comic_id(http, job, raw_url)
    url = "https://www.guazimanhua.com/comic.php?id=" + comic_id
    final_url, _, body = http.get(url)
    page = _decode(body)
    graph = _json_ld(page)
    story = next((item for item in graph if item.get("@type") == "ComicStory"), {})
    if not story:
        raise RuntimeError("瓜子漫画详情页解析失败（未找到作品信息）")
    author = story.get("author") or {}
    if isinstance(author, dict):
        author = author.get("name") or ""
    status_m = re.search(r'<p class="mobile-comic-meta">\s*([^<]+)', page)
    status = _text(status_m.group(1)) if status_m else ""
    if not status:
        status_m = re.search(r"当前状态为([^，。]+)", page)
        status = _text(status_m.group(1)) if status_m else ""
    chapters = _guazi_chapters(page)
    if not chapters:
        raise RuntimeError("没有解析到章节目录")
    return {
        "source": "guazi",
        "source_name": SOURCE_NAMES["guazi"],
        "title": str(story.get("name") or "").strip(),
        "author": _text(str(author)),
        "cover": story.get("image") or "",
        "description": html.unescape(str(story.get("description") or "")).strip(),
        "tags": list(story.get("genre") or []),
        "status": status,
        "url": final_url,
        "comic_id": comic_id,
        "chapters": chapters,
        "chapter_count": len(chapters),
    }


def _bzmg_slug_from_url(raw_url: str) -> tuple[str, str]:
    url = raw_url if re.match(r"^https?://", raw_url, re.I) else "https://" + raw_url
    parsed = urllib.parse.urlsplit(url)
    host = parsed.netloc.lower()
    if not _is_bz_host(host):
        raise ValueError("目前只支持瓜子漫画（guazimanhua.com）和包子漫画（cn.cnbzmg.com）链接")
    path_parts = [part for part in parsed.path.split("/") if part]
    if len(path_parts) >= 2 and path_parts[0] == "comic" and path_parts[1] != "chapter":
        return path_parts[1], url
    if len(path_parts) >= 3 and path_parts[0] == "comic" and path_parts[1] == "chapter":
        return path_parts[2], urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, f"/comic/{path_parts[2]}", "", ""))
    if path_parts and path_parts[0] == "user":
        comic_id = urllib.parse.parse_qs(parsed.query).get("comic_id", [""])[0]
        if comic_id:
            return comic_id, urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, f"/comic/{comic_id}", "", ""))
    # 也可能是只给了 /comic/<slug> 的绝对地址但带查询串；或省略了协议。
    if len(path_parts) >= 2 and path_parts[0] == "comic":
        return path_parts[1], url
    raise ValueError("请粘贴包子漫画的作品链接或章节链接")


def _detail_bzmg(http: _Http, job, raw_url: str) -> dict:
    slug, detail_url = _bzmg_slug_from_url(raw_url)
    final_url, _, body = http.get(detail_url)
    page = _decode(body)
    title_m = re.search(r'<h1 class="comics-detail__title"[^>]*>(.*?)</h1>', page, re.S | re.I)
    if not title_m:
        raise RuntimeError("包子漫画详情页解析失败（未找到作品信息）")
    title = _text(title_m.group(1))
    author_m = re.search(r'<div class="comics-detail__author"[^>]*>(.*?)</div>', page, re.S | re.I)
    author = _text(author_m.group(1)) if author_m else ""
    desc_m = re.search(r'<p class="comics-detail__desc[^"]*"[^>]*>(.*?)</p>', page, re.S | re.I)
    description = _text(desc_m.group(1)) if desc_m else ""
    tag_m = re.search(r'<div class="tag-list"[^>]*>(.*?)</div>', page, re.S | re.I)
    tags = [_text(x) for x in re.findall(r"<span[^>]*>(.*?)</span>", tag_m.group(1), re.S | re.I)] if tag_m else []
    tags = [tag for tag in tags if tag]
    status = ""
    if tags and any(word in tags[0] for word in ("連載", "连载", "完結", "完结", "已完")):
        status = tags.pop(0)
    cover_m = re.search(r'<meta[^>]+property="og:image"[^>]+content="([^"]+)"', page, re.I)
    cover = html.unescape(cover_m.group(1)) if cover_m else ""
    chapters_by_key = {}
    for match in re.finditer(
        r'<a[^>]+href="([^"]*page_direct[^"]*)"[^>]*>(.*?)</a>', page, re.S | re.I
    ):
        href = html.unescape(match.group(1))
        parsed = urllib.parse.urlsplit(href)
        query = urllib.parse.parse_qs(parsed.query)
        try:
            section = int((query.get("section_slot") or [""])[0])
            chapter = int((query.get("chapter_slot") or [""])[0])
        except ValueError:
            continue
        chapter_title = _text(match.group(2))
        if not chapter_title:
            continue
        key = (section, chapter)
        if key in chapters_by_key:
            continue
        chapters_by_key[key] = {
            "section": section,
            "chapter": chapter,
            "title": chapter_title,
            "url": urllib.parse.urljoin(final_url, href),
        }
    chapters = []
    for key in sorted(chapters_by_key):
        item = chapters_by_key[key]
        item["index"] = len(chapters) + 1
        item["id"] = f"{item['section']}_{item['chapter']}"
        chapters.append(item)
    if not chapters:
        raise RuntimeError("没有解析到章节目录")
    return {
        "source": "bzmg",
        "source_name": SOURCE_NAMES["bzmg"],
        "title": title,
        "author": author,
        "cover": cover,
        "description": description,
        "tags": tags,
        "status": status,
        "url": final_url,
        "slug": slug,
        "chapters": chapters,
        "chapter_count": len(chapters),
    }


def search(job, body):
    query = str((body or {}).get("query") or "").strip()
    if not query:
        raise ValueError("请输入漫画名或作者")
    source = str((body or {}).get("source") or "guazi").lower()
    job.log(f"搜索：{query}（{SOURCE_NAMES.get(source, source)}）")
    job.set_progress(20, "请求搜索页…")
    http = _Http()
    if source == "bzmg":
        result = _bzmg_search(http, job, query)
    elif source == "guazi":
        result = _guazi_search(http, job, query)
    else:
        raise ValueError("未知漫画来源")
    job.log(f"找到 {len(result['items'])} 个结果（共 {result['total']} 个）")
    job.set_progress(100, "搜索完成")
    return result


def detail(job, body):
    raw_url = str((body or {}).get("url") or "").strip()
    if not raw_url:
        raise ValueError("请粘贴漫画链接")
    parsed = urllib.parse.urlsplit(raw_url if re.match(r"^https?://", raw_url, re.I) else "https://" + raw_url)
    host = parsed.netloc.lower()
    job.log(f"解析：{raw_url}")
    job.set_progress(20, "获取作品信息…")
    http = _Http()
    if host == GZ_HOST or host.endswith("." + GZ_HOST):
        comic = _detail_guazi(http, job, raw_url)
    elif _is_bz_host(host):
        comic = _detail_bzmg(http, job, raw_url)
    else:
        raise ValueError("目前只支持瓜子漫画和包子漫画链接")
    job.log(f"《{comic['title']}》· {comic['author'] or '作者未知'} · {comic['chapter_count']} 话")
    job.set_progress(100, "目录解析完成")
    return comic


def _guazi_image_urls(page: str, base_url: str) -> list[str]:
    urls = []
    for match in re.finditer(r'<img\b[^>]*>', page, re.I | re.S):
        tag = match.group(0)
        if not re.search(r'class\s*=\s*"[^"]*\breading-image\b', tag, re.I):
            continue
        src = _attr(tag, "src") or _attr(tag, "data-src") or _attr(tag, "data-original")
        if src and not src.startswith("data:"):
            urls.append(urllib.parse.urljoin(base_url, src))
    return urls


def _bzmg_image_urls(page: str, base_url: str) -> list[str]:
    urls = []
    for match in re.finditer(r'<amp-img\b[^>]*\bid="chapter-img-[^"]*"[^>]*>', page, re.I | re.S):
        tag = match.group(0)
        src = _attr(tag, "src") or _attr(tag, "data-src")
        if src and not src.startswith("data:"):
            urls.append(urllib.parse.urljoin(base_url, src))
    return urls


def _bzmg_next_page(page: str, base_url: str) -> str:
    for match in re.finditer(r'<a\b[^>]*href="([^"]+)"[^>]*>(.*?)</a>', page, re.S | re.I):
        text = _text(match.group(2))
        if ("下一頁" in text or "下一页" in text) and "話" not in text and "话" not in text:
            href = html.unescape(match.group(1))
            if href and not href.lower().startswith("javascript:"):
                return urllib.parse.urljoin(base_url, href)
    return ""


def _chapter_images(job, http: _Http, source: str, chapter_url: str) -> list[str]:
    urls: list[str] = []
    seen_pages = set()
    page_url = chapter_url
    part = 0
    while page_url and page_url not in seen_pages and part < 400:
        if job.cancel_event.is_set():
            raise Cancelled("已停止")
        part += 1
        seen_pages.add(page_url)
        final_url, _, body = http.get(page_url, referer=chapter_url)
        page = _decode(body)
        if source == "guazi":
            found = _guazi_image_urls(page, final_url)
            next_url = ""
        else:
            found = _bzmg_image_urls(page, final_url)
            next_url = _bzmg_next_page(page, final_url)
        if not found:
            hint = text_snippet = _text(page)[:120]
            raise RuntimeError(f"章节中没有解析到图片：{hint}")
        urls.extend(found)
        page_url = next_url
    return urls


def _image_kind(data: bytes, header_value: str = "") -> str:
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    if data.startswith(b"GIF8"):
        return ".gif"
    return ""


def _download_image(job, http: _Http, url: str, referer: str):
    last_error = ""
    for attempt in range(3):
        if job.cancel_event.is_set():
            raise Cancelled("已停止")
        try:
            final_url, headers, data = http.get(
                url,
                referer=referer,
                headers={"Accept": "image/avif,image/webp,image/apng,image/svg+xml,image/*,*/*;q=0.8"},
                retries=2,
            )
            kind = _image_kind(data, headers.get("Content-Type", ""))
            if not kind or len(data) < 100:
                raise RuntimeError("返回内容不是图片")
            return data, kind
        except Exception as exc:  # noqa: BLE001
            last_error = str(exc)
            if attempt < 2:
                time.sleep(0.7 * (attempt + 1))
    raise RuntimeError(f"图片下载失败：{last_error}")


def _download_images(
    job, urls: list[str], referer: str, progress_start: float, progress_end: float, label: str
) -> list[tuple[bytes, str]]:
    """并发抓取一章的图片；每个线程用自己的 HTTP 会话，结果仍按页码顺序返回。"""
    if not urls:
        return []
    local = threading.local()

    def fetch(index: int, url: str):
        if job.cancel_event.is_set():
            raise Cancelled("已停止")
        client = getattr(local, "http", None)
        if client is None:
            client = _Http()
            local.http = client
        return index, _download_image(job, client, url, referer)

    results: dict[int, tuple[bytes, str]] = {}
    workers = min(6, len(urls))
    with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="pf-manga") as pool:
        futures = {pool.submit(fetch, index, url): index for index, url in enumerate(urls)}
        done = 0
        for future in as_completed(futures):
            if job.cancel_event.is_set():
                for item in futures:
                    item.cancel()
                raise Cancelled("已停止")
            index, image = future.result()
            results[index] = image
            done += 1
            percent = int(progress_start + (progress_end - progress_start) * done / len(urls))
            job.set_progress(percent, f"{label} · {done}/{len(urls)} 张")
    return [results[index] for index in range(len(urls))]


def _jpeg_dimensions(data: bytes):
    if not data.startswith(b"\xff\xd8"):
        return None
    i = 2
    markers = {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}
    while i + 4 <= len(data):
        if data[i] != 0xFF:
            i += 1
            continue
        while i < len(data) and data[i] == 0xFF:
            i += 1
        if i >= len(data):
            break
        marker = data[i]
        i += 1
        if marker in (0xD8, 0xD9) or 0xD0 <= marker <= 0xD7:
            continue
        if i + 2 > len(data):
            break
        length = int.from_bytes(data[i:i + 2], "big")
        if marker in markers and i + 7 < len(data):
            height = int.from_bytes(data[i + 3:i + 5], "big")
            width = int.from_bytes(data[i + 5:i + 7], "big")
            components = data[i + 7]
            return width, height, components
        if length < 2:
            break
        i += length
    return None


def _to_jpeg(data: bytes, kind: str, workdir: Path, stem: str) -> bytes:
    if kind == ".jpg" or data.startswith(b"\xff\xd8"):
        return data
    source = workdir / (stem + kind)
    target = workdir / (stem + ".converted.jpg")
    source.write_bytes(data)
    try:
        import imageio_ffmpeg  # noqa: PLC0415

        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError("PDF 输出需要把非 JPEG 图片转为 JPEG；请改用 CBZ 格式") from exc
    result = subprocess.run(
        [ffmpeg, "-y", "-loglevel", "error", "-i", str(source), "-q:v", "2", str(target)],
        capture_output=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if result.returncode != 0 or not target.is_file():
        raise RuntimeError("图片转 JPEG 失败，请改用 CBZ 格式")
    converted = target.read_bytes()
    source.unlink(missing_ok=True)
    target.unlink(missing_ok=True)
    return converted


def _write_pdf(path: Path, pages: list[tuple[bytes, int, int, int]], title: str = "") -> None:
    objects: list[bytes] = []

    def add(body: bytes) -> int:
        objects.append(body)
        return len(objects)

    catalog_id = add(b"")
    pages_id = add(b"")
    page_ids = []
    for data, width, height, components in pages:
        color = b"/DeviceGray" if components == 1 else b"/DeviceRGB"
        image_body = (
            b"<< /Type /XObject /Subtype /Image /Width %d /Height %d /ColorSpace %s "
            b"/BitsPerComponent 8 /Filter /DCTDecode /Length %d >>\nstream\n"
            % (width, height, color, len(data))
            + data
            + b"\nendstream"
        )
        image_id = add(image_body)
        content = f"q\n{width} 0 0 {height} 0 0 cm\n/Im0 Do\nQ\n".encode("ascii")
        content_id = add(b"<< /Length %d >>\nstream\n" % len(content) + content + b"endstream")
        page_id = add(
            (
                "<< /Type /Page /Parent %d 0 R /MediaBox [0 0 %d %d] "
                "/Resources << /XObject << /Im0 %d 0 R >> >> /Contents %d 0 R >>"
                % (pages_id, width, height, image_id, content_id)
            ).encode("ascii")
        )
        page_ids.append(page_id)
    objects[catalog_id - 1] = b"<< /Type /Catalog /Pages %d 0 R >>" % pages_id
    kids = " ".join(f"{item} 0 R" for item in page_ids)
    objects[pages_id - 1] = f"<< /Type /Pages /Kids [ {kids} ] /Count {len(page_ids)} >>".encode("ascii")

    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out.extend(f"{number} 0 obj\n".encode("ascii"))
        out.extend(body)
        out.extend(b"\nendobj\n")
    xref = len(out)
    out.extend(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode("ascii"))
    for offset in offsets[1:]:
        out.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    out.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root {catalog_id} 0 R >>\n"
            f"startxref\n{xref}\n%%EOF\n"
        ).encode("ascii")
    )
    path.write_bytes(out)


def _write_cbz(path: Path, images: list[tuple[bytes, str]], comic_title: str, chapter_title: str, number: int) -> None:
    xml_escape = lambda value: html.escape(str(value or ""), quote=True)
    info = (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        "<ComicInfo>\n"
        f"  <Title>{xml_escape(chapter_title)}</Title>\n"
        f"  <Series>{xml_escape(comic_title)}</Series>\n"
        f"  <Number>{number}</Number>\n"
        f"  <PageCount>{len(images)}</PageCount>\n"
        "</ComicInfo>\n"
    ).encode("utf-8")
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("ComicInfo.xml", info, compress_type=zipfile.ZIP_DEFLATED)
        for index, (data, kind) in enumerate(images, 1):
            archive.writestr(f"{index:03d}{kind}", data, compress_type=zipfile.ZIP_STORED)


def download(job, body):
    source = str((body or {}).get("source") or "guazi").lower()
    if source not in SOURCE_NAMES:
        raise ValueError("未知漫画来源")
    title = str((body or {}).get("title") or "漫画").strip() or "漫画"
    author = str((body or {}).get("author") or "").strip()
    chapters = [item for item in (body or {}).get("chapters") or [] if item.get("url")]
    if not chapters:
        raise ValueError("请至少选择一话")
    fmt = str((body or {}).get("format") or "cbz").lower()
    if fmt not in ("cbz", "pdf"):
        raise ValueError("不支持的输出格式")
    try:
        group_size = int((body or {}).get("group_size") or 1)
    except (TypeError, ValueError):
        group_size = 1
    if fmt != "pdf":
        group_size = 1
    if group_size < 1 or group_size > 50:
        raise ValueError("每册话数需在 1-50 之间")
    raw_output = str((body or {}).get("output_dir") or "").strip()
    if not raw_output:
        raise ValueError("请选择输出目录")
    output_dir = Path(raw_output).expanduser()
    # 文件名已包含漫画名和话数范围，直接输出到用户选择的输出目录。
    folder = output_dir
    folder.mkdir(parents=True, exist_ok=True)
    chapter_numbers = []
    for position, chapter in enumerate(chapters, 1):
        try:
            chapter_numbers.append(int(chapter.get("index") or position))
        except (TypeError, ValueError):
            chapter_numbers.append(position)
    digits = max(3, len(str(max(chapter_numbers))))
    suffix = ".cbz" if fmt == "cbz" else ".pdf"
    entries = [
        {"chapter": chapter, "number": chapter_numbers[index], "position": index + 1}
        for index, chapter in enumerate(chapters)
    ]
    units = [entries[i:i + group_size] for i in range(0, len(entries), group_size)]
    total_units = len(units)
    files = []
    total_images = 0
    skipped = 0
    http = _Http()
    job.log(f"输出目录：{folder}")
    group_note = f"，每 {group_size} 话合并一个 PDF" if fmt == "pdf" and group_size > 1 else ""
    job.log(f"计划下载 {len(chapters)} 话，格式 {fmt.upper()}{group_note}")
    try:
        for unit_position, unit in enumerate(units, 1):
            if job.cancel_event.is_set():
                raise Cancelled("已停止")
            first = unit[0]
            first_title = str(first["chapter"].get("title") or f"第{first['number']}话").strip()
            first_number = first["number"]
            last_number = unit[-1]["number"]
            is_group = len(unit) > 1
            comic_part = _safe_name(title, 60)
            if is_group:
                unit_desc = f"第 {first_number}-{last_number} 话（共 {len(unit)} 话）"
            else:
                unit_desc = first_title
            # 单话：漫画名 N话；多话合并：漫画名 起始-结束话
            if is_group:
                name = f"{comic_part} {first_number}-{last_number}话{suffix}"
            else:
                name = f"{comic_part} {first_number}话{suffix}"
            destination = folder / name
            unit_label = "册" if is_group else "话"
            job.set_progress(int((unit_position - 1) / total_units * 100), f"第 {unit_position}/{total_units} {unit_label}：{unit_desc}")
            if destination.is_file() and destination.stat().st_size > 0:
                skipped += 1
                files.append(str(destination))
                job.log(f"跳过已存在：{name}")
                continue
            tmp_dir = folder / (".tmp-" + uuid.uuid4().hex)
            tmp_dir.mkdir(parents=True, exist_ok=True)
            try:
                unit_images: list[tuple[bytes, str]] = []
                for chapter_index, entry in enumerate(unit):
                    if job.cancel_event.is_set():
                        raise Cancelled("已停止")
                    chapter = entry["chapter"]
                    chapter_title = str(chapter.get("title") or f"第{entry['number']}话").strip()
                    chapter_number = entry["number"]
                    if is_group:
                        job.log(f"下载：第 {chapter_number} 话 {chapter_title}")
                    else:
                        job.log(f"下载：{chapter_title}")
                    urls = _chapter_images(job, http, source, str(chapter["url"]))
                    progress_start = ((unit_position - 1) + chapter_index / len(unit)) / total_units * 100
                    progress_end = ((unit_position - 1) + (chapter_index + 1) / len(unit)) / total_units * 100
                    stage_label = (
                        f"第 {unit_position}/{total_units} 册 · 第 {chapter_number} 话"
                        if is_group
                        else f"第 {unit_position}/{total_units} 话"
                    )
                    images = _download_images(job, urls, str(chapter.get("url") or ""), progress_start, progress_end, stage_label)
                    unit_images.extend(images)
                part = folder / (name + ".part")
                if fmt == "cbz":
                    first_chapter = first["chapter"]
                    _write_cbz(
                        part,
                        unit_images,
                        title,
                        str(first_chapter.get("title") or first_title),
                        first_number,
                    )
                else:
                    pdf_pages = []
                    for image_index, (data, kind) in enumerate(unit_images, 1):
                        jpeg = _to_jpeg(data, kind, tmp_dir, f"p{image_index:04d}")
                        info = _jpeg_dimensions(jpeg)
                        if not info or info[0] <= 0 or info[1] <= 0:
                            raise RuntimeError("无法读取图片尺寸，不能生成 PDF")
                        pdf_pages.append((jpeg, info[0], info[1], info[2]))
                    _write_pdf(part, pdf_pages, unit_desc)
                os.replace(part, destination)
                total_images += len(unit_images)
                files.append(str(destination))
                job.set_progress(int(unit_position / total_units * 100), f"完成第 {unit_position}/{total_units} {unit_label}")
                if is_group:
                    job.log(f"完成：{name}（{len(unit)} 话 / {len(unit_images)} 张）")
                else:
                    job.log(f"完成：{name}（{len(unit_images)} 张）")
            finally:
                shutil.rmtree(tmp_dir, ignore_errors=True)
        job.log(f"全部完成：{len(files)} 个文件，{total_images} 张图片，跳过 {skipped} 个已有文件")
        job.set_progress(100, "全部完成")
        return {"folder": str(folder), "files": files, "image_count": total_images, "skipped": skipped}
    except Exception:
        # 清理半成品；已完成的文件保留，方便再次点击下载时续传。
        for item in folder.glob("*.part"):
            try:
                item.unlink()
            except OSError:
                pass
        raise
