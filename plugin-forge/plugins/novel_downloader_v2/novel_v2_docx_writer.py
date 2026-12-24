#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成带内嵌插图的 DOCX（纯标准库，无第三方依赖）。

全文使用黑体、11pt（Word 的 22 半点）。图片按原始比例缩放，页面为 A4。
"""

from __future__ import annotations

import datetime as _dt
import html as _html
import os
import re
import struct
import uuid
import zipfile
from pathlib import Path
from typing import Any, Optional

FONT_NAME = "黑体"
DEFAULT_FONT_SIZE = 11.0
PAGE_WIDTH_EMU = 6.1 * 914400
PAGE_HEIGHT_EMU = 8.4 * 914400
EMU_PER_PIXEL = 9525  # 96 dpi
SUPPORTED_EXTENSIONS = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".gif": "image/gif"}


class _DocxStyle:
    def __init__(self, font_size: float = DEFAULT_FONT_SIZE) -> None:
        try:
            size = float(font_size)
        except (TypeError, ValueError):
            size = DEFAULT_FONT_SIZE
        self.font_size = min(72.0, max(6.0, size))
        self.half_points = max(2, int(round(self.font_size * 2)))
        self.rpr = (
            f'<w:rFonts w:ascii="{FONT_NAME}" w:hAnsi="{FONT_NAME}" '
            f'w:eastAsia="{FONT_NAME}" w:cs="{FONT_NAME}" w:hint="eastAsia"/>'
            f'<w:sz w:val="{self.half_points}"/>'
            f'<w:szCs w:val="{self.half_points}"/>'
            '<w:lang w:val="en-US" w:eastAsia="zh-CN"/>'
        )


def _xml_text(value: Any) -> str:
    text = str(value or "")
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", text)
    return _html.escape(text, quote=False)


def _xml_attr(value: Any) -> str:
    text = str(value or "")
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", text)
    return _html.escape(text, quote=True)


def _run(
    text: str,
    style: _DocxStyle,
    bold: bool = False,
    italic: bool = False,
) -> str:
    props = style.rpr
    if bold:
        props += "<w:b/><w:bCs/>"
    if italic:
        props += "<w:i/><w:iCs/>"
    return (
        "<w:r><w:rPr>"
        + props
        + '</w:rPr><w:t xml:space="preserve">'
        + _xml_text(text)
        + "</w:t></w:r>"
    )


def _paragraph(
    text: str = "",
    style: str = "BodyText",
    style_obj: Optional[_DocxStyle] = None,
    bold: bool = False,
    indent: bool = False,
    align: Optional[str] = None,
    before: int = 0,
    after: int = 0,
    keep_next: bool = False,
) -> str:
    if style_obj is None:
        style_obj = _DocxStyle()
    ppr = [f'<w:pStyle w:val="{style}"/>']
    if align:
        ppr.append(f'<w:jc w:val="{align}"/>')
    if indent:
        ppr.append('<w:ind w:firstLine="440"/>')
    if before or after:
        ppr.append(f'<w:spacing w:before="{before}" w:after="{after}"/>')
    if keep_next:
        ppr.append("<w:keepNext/>")
    content = _run(text, style_obj, bold=bold) if text else ""
    return "<w:p><w:pPr>" + "".join(ppr) + "</w:pPr>" + content + "</w:p>"


def _page_break() -> str:
    return '<w:p><w:r><w:br w:type="page"/></w:r></w:p>'


def _heading(text: str, level: int, style_obj: _DocxStyle) -> str:
    style = "Heading1" if level <= 1 else "Heading2"
    return _paragraph(
        text,
        style=style,
        style_obj=style_obj,
        bold=True,
        align="center",
        before=260 if level <= 1 else 180,
        after=140,
        keep_next=True,
    )


def _image_dimensions(data: bytes) -> tuple[int, int]:
    try:
        if data.startswith(b"\xff\xd8\xff"):
            offset = 2
            while offset + 4 < len(data):
                if data[offset] != 0xFF:
                    offset += 1
                    continue
                marker = data[offset + 1]
                offset += 2
                if marker in (0xD8, 0xD9) or 0xD0 <= marker <= 0xD7:
                    continue
                if offset + 2 > len(data):
                    break
                length = int.from_bytes(data[offset:offset + 2], "big")
                if length < 2:
                    break
                if marker in {
                    0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7,
                    0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF,
                }:
                    if offset + 7 <= len(data):
                        height = int.from_bytes(data[offset + 3:offset + 5], "big")
                        width = int.from_bytes(data[offset + 5:offset + 7], "big")
                        return width, height
                    break
                offset += length
            return 0, 0
        if data.startswith(b"\x89PNG\r\n\x1a\n") and len(data) >= 24:
            width, height = struct.unpack(">II", data[16:24])
            return int(width), int(height)
        if data[:6] in (b"GIF87a", b"GIF89a") and len(data) >= 10:
            width, height = struct.unpack("<HH", data[6:10])
            return int(width), int(height)
        if data[:4] == b"RIFF" and data[8:12] == b"WEBP" and len(data) >= 30:
            fourcc = data[12:16]
            if fourcc == b"VP8X":
                width = 1 + int.from_bytes(data[24:27], "little")
                height = 1 + int.from_bytes(data[27:30], "little")
                return width, height
            if fourcc == b"VP8 ":
                idx = data.find(b"\x9d\x01\x2a", 20, 40)
                if idx >= 0 and idx + 7 <= len(data):
                    width = int.from_bytes(data[idx + 3:idx + 5], "little") & 0x3FFF
                    height = int.from_bytes(data[idx + 5:idx + 7], "little") & 0x3FFF
                    return width, height
            if fourcc == b"VP8L":
                bits = int.from_bytes(data[21:25], "little")
                width = (bits & 0x3FFF) + 1
                height = ((bits >> 14) & 0x3FFF) + 1
                return width, height
    except Exception:
        pass
    return 0, 0


def _display_size(
    data: bytes, max_width: float, max_height: float, allow_upscale: bool = False
) -> tuple[int, int]:
    width_px, height_px = _image_dimensions(data)
    if width_px <= 0 or height_px <= 0:
        width_px, height_px = 600, 800
    cx = width_px * EMU_PER_PIXEL
    cy = height_px * EMU_PER_PIXEL
    limit_w = int(max_width * 914400)
    limit_h = int(max_height * 914400)
    scale = min(limit_w / cx if cx else 1.0, limit_h / cy if cy else 1.0)
    if not allow_upscale:
        scale = min(1.0, scale)
    return max(1, int(cx * scale)), max(1, int(cy * scale))


class _MediaRegistry:
    def __init__(self) -> None:
        self.by_object: dict[int, tuple[str, str, str]] = {}
        self.entries: list[tuple[str, str, Path, str]] = []
        self._counter = 0

    def get(self, item: Any) -> Optional[tuple[str, str, str]]:
        key = id(item)
        if key in self.by_object:
            return self.by_object[key]
        filename = str(getattr(item, "filename", "") or "")
        path = Path(getattr(item, "path", ""))
        ext = path.suffix.lower()
        if not path.is_file() or ext not in SUPPORTED_EXTENSIONS:
            return None
        self._counter += 1
        media_name = f"image{self._counter}{ext}"
        rel_id = f"rId{self._counter + 3}"
        media_type = SUPPORTED_EXTENSIONS[ext]
        self.by_object[key] = (rel_id, media_name, media_type)
        self.entries.append((rel_id, media_name, path, media_type))
        return self.by_object[key]


class _DrawingIds:
    def __init__(self) -> None:
        self._next = 1

    def take(self) -> int:
        value = self._next
        self._next += 1
        return value


def _image_paragraph(
    item: Any,
    media: _MediaRegistry,
    ids: _DrawingIds,
    alt: str,
    max_width: float = 6.1,
    max_height: float = 8.2,
    allow_upscale: bool = False,
    before: int = 160,
) -> str:
    resolved = media.get(item)
    if not resolved:
        return ""
    rel_id, media_name, _media_type = resolved
    try:
        data = Path(item.path).read_bytes()
    except OSError:
        return ""
    cx, cy = _display_size(data, max_width, max_height, allow_upscale=allow_upscale)
    drawing_id = ids.take()
    descr = _xml_attr(alt)
    return f"""<w:p>
  <w:pPr><w:pStyle w:val="Illustration"/><w:jc w:val="center"/><w:spacing w:before="{before}" w:after="160"/></w:pPr>
  <w:r><w:drawing>
    <wp:inline distT="0" distB="0" distL="0" distR="0">
      <wp:extent cx="{cx}" cy="{cy}"/>
      <wp:effectExtent l="0" t="0" r="0" b="0"/>
      <wp:docPr id="{drawing_id}" name="插图{drawing_id}" descr="{descr}"/>
      <wp:cNvGraphicFramePr><a:graphicFrameLocks noChangeAspect="1"/></wp:cNvGraphicFramePr>
      <a:graphic>
        <a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">
          <pic:pic>
            <pic:nvPicPr>
              <pic:cNvPr id="{drawing_id}" name="{_xml_attr(media_name)}" descr="{descr}"/>
              <pic:cNvPicPr/>
            </pic:nvPicPr>
            <pic:blipFill>
              <a:blip r:embed="{rel_id}"/>
              <a:stretch><a:fillRect/></a:stretch>
            </pic:blipFill>
            <pic:spPr>
              <a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>
              <a:prstGeom prst="rect"><a:avLst/></a:prstGeom>
            </pic:spPr>
          </pic:pic>
        </a:graphicData>
      </a:graphic>
    </wp:inline>
  </w:drawing></w:r>
</w:p>"""


def _styles_xml(style_obj: Optional[_DocxStyle] = None) -> str:
    if style_obj is None:
        style_obj = _DocxStyle()
    font = style_obj.rpr
    return f"""<?xml version="1.0" encoding="utf-8" standalone="yes"?>
<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:docDefaults>
    <w:rPrDefault><w:rPr>{font}</w:rPr></w:rPrDefault>
    <w:pPrDefault><w:pPr><w:spacing w:line="360" w:lineRule="auto"/></w:pPr></w:pPrDefault>
  </w:docDefaults>
  <w:style w:type="paragraph" w:default="1" w:styleId="Normal">
    <w:name w:val="Normal"/><w:qFormat/>
    <w:pPr><w:spacing w:line="360" w:lineRule="auto"/><w:jc w:val="both"/></w:pPr>
    <w:rPr>{font}</w:rPr>
  </w:style>
  <w:style w:type="paragraph" w:styleId="BodyText">
    <w:name w:val="Body Text"/><w:basedOn w:val="Normal"/><w:next w:val="BodyText"/><w:qFormat/>
    <w:pPr>
      <w:spacing w:line="360" w:lineRule="auto" w:before="0" w:after="0"/>
      <w:ind w:firstLine="440"/>
      <w:jc w:val="both"/>
    </w:pPr>
    <w:rPr>{font}</w:rPr>
  </w:style>
  <w:style w:type="paragraph" w:styleId="BookDescription">
    <w:name w:val="Book Description"/><w:basedOn w:val="Normal"/><w:next w:val="BookDescription"/>
    <w:pPr><w:spacing w:line="360" w:lineRule="auto" w:before="40" w:after="40"/><w:jc w:val="left"/></w:pPr>
    <w:rPr>{font}</w:rPr>
  </w:style>
  <w:style w:type="paragraph" w:styleId="Title">
    <w:name w:val="Title"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:qFormat/>
    <w:pPr>
      <w:spacing w:before="1200" w:after="240" w:line="360" w:lineRule="auto"/>
      <w:jc w:val="center"/>
    </w:pPr>
    <w:rPr>{font}<w:b/><w:bCs/></w:rPr>
  </w:style>
  <w:style w:type="paragraph" w:styleId="Subtitle">
    <w:name w:val="Subtitle"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:qFormat/>
    <w:pPr><w:spacing w:before="0" w:after="120"/><w:jc w:val="center"/></w:pPr>
    <w:rPr>{font}</w:rPr>
  </w:style>
  <w:style w:type="paragraph" w:styleId="Heading1">
    <w:name w:val="Heading 1"/><w:basedOn w:val="Normal"/><w:next w:val="BodyText"/><w:qFormat/>
    <w:pPr>
      <w:keepNext/><w:keepLines/>
      <w:spacing w:before="300" w:after="160" w:line="360" w:lineRule="auto"/>
      <w:jc w:val="center"/><w:outlineLvl w:val="0"/>
    </w:pPr>
    <w:rPr>{font}<w:b/><w:bCs/></w:rPr>
  </w:style>
  <w:style w:type="paragraph" w:styleId="Heading2">
    <w:name w:val="Heading 2"/><w:basedOn w:val="Normal"/><w:next w:val="BodyText"/><w:qFormat/>
    <w:pPr>
      <w:keepNext/><w:keepLines/>
      <w:spacing w:before="240" w:after="120" w:line="360" w:lineRule="auto"/>
      <w:jc w:val="center"/><w:outlineLvl w:val="1"/>
    </w:pPr>
    <w:rPr>{font}<w:b/><w:bCs/></w:rPr>
  </w:style>
  <w:style w:type="paragraph" w:styleId="Illustration">
    <w:name w:val="Illustration"/><w:basedOn w:val="Normal"/>
    <w:pPr><w:spacing w:before="160" w:after="160"/><w:jc w:val="center"/></w:pPr>
    <w:rPr>{font}</w:rPr>
  </w:style>
  <w:style w:type="paragraph" w:styleId="Source">
    <w:name w:val="Source"/><w:basedOn w:val="Normal"/>
    <w:pPr><w:spacing w:before="120" w:after="80"/><w:jc w:val="left"/></w:pPr>
    <w:rPr>{font}</w:rPr>
  </w:style>
  <w:style w:type="paragraph" w:styleId="Footer">
    <w:name w:val="Footer"/><w:basedOn w:val="Normal"/>
    <w:pPr><w:spacing w:line="240" w:lineRule="auto"/><w:jc w:val="center"/></w:pPr>
    <w:rPr>{font}</w:rPr>
  </w:style>
</w:styles>
"""


def _content_types(has_images: bool) -> str:
    image_defaults = ""
    if has_images:
        image_defaults = (
            '  <Default Extension="jpg" ContentType="image/jpeg"/>\n'
            '  <Default Extension="jpeg" ContentType="image/jpeg"/>\n'
            '  <Default Extension="png" ContentType="image/png"/>\n'
            '  <Default Extension="gif" ContentType="image/gif"/>\n'
        )
    return f"""<?xml version="1.0" encoding="utf-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
{image_defaults}  <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
  <Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>
  <Override PartName="/word/settings.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.settings+xml"/>
  <Override PartName="/word/footer1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml"/>
  <Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>
  <Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>
</Types>
"""


def _document_relationships(media: _MediaRegistry) -> str:
    rels = [
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>',
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/settings" Target="settings.xml"/>',
        '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/footer" Target="footer1.xml"/>',
    ]
    for rel_id, media_name, _path, _media_type in media.entries:
        rels.append(
            f'<Relationship Id="{rel_id}" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" '
            f'Target="media/{media_name}"/>'
        )
    return (
        '<?xml version="1.0" encoding="utf-8" standalone="yes"?>\n'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">\n  '
        + "\n  ".join(rels)
        + "\n</Relationships>\n"
    )


def _root_relationships() -> str:
    return """<?xml version="1.0" encoding="utf-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>
  <Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/>
</Relationships>
"""


def _core_properties(book: Any, modified: str, volume_title: str = "") -> str:
    title_text = str(getattr(book, "title", "") or "")
    if volume_title:
        title_text = f"{title_text} - {volume_title}"
    title = _xml_text(title_text)
    author = _xml_text(getattr(book, "author", "")) or "未知"
    return f"""<?xml version="1.0" encoding="utf-8" standalone="yes"?>
<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties"
 xmlns:dc="http://purl.org/dc/elements/1.1/"
 xmlns:dcterms="http://purl.org/dc/terms/"
 xmlns:dcmitype="http://purl.org/dc/dcmitype/"
 xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
  <dc:title>{title}</dc:title>
  <dc:creator>{author}</dc:creator>
  <cp:lastModifiedBy>轻小说下载器</cp:lastModifiedBy>
  <dcterms:created xsi:type="dcterms:W3CDTF">{modified}</dcterms:created>
  <dcterms:modified xsi:type="dcterms:W3CDTF">{modified}</dcterms:modified>
</cp:coreProperties>
"""


def _app_properties() -> str:
    return """<?xml version="1.0" encoding="utf-8" standalone="yes"?>
<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"
 xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">
  <Application>轻小说下载器</Application>
  <DocSecurity>0</DocSecurity>
  <ScaleCrop>false</ScaleCrop>
  <Company></Company>
  <AppVersion>1.0</AppVersion>
</Properties>
"""


def _settings_xml() -> str:
    return """<?xml version="1.0" encoding="utf-8" standalone="yes"?>
<w:settings xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:zoom w:percent="100"/>
  <w:defaultTabStop w:val="420"/>
  <w:characterSpacingControl w:val="doNotCompress"/>
  <w:compat>
    <w:compatSetting w:name="compatibilityMode" w:uri="http://schemas.microsoft.com/office/word" w:val="15"/>
  </w:compat>
</w:settings>
"""


def _footer_xml(style_obj: Optional[_DocxStyle] = None) -> str:
    if style_obj is None:
        style_obj = _DocxStyle()
    rpr = f"<w:rPr>{style_obj.rpr}</w:rPr>"
    return f"""<?xml version="1.0" encoding="utf-8" standalone="yes"?>
<w:ftr xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:p>
    <w:pPr><w:pStyle w:val="Footer"/><w:jc w:val="center"/></w:pPr>
    <w:r>{rpr}<w:fldChar w:fldCharType="begin"/></w:r>
    <w:r>{rpr}<w:instrText xml:space="preserve"> PAGE </w:instrText></w:r>
    <w:r>{rpr}<w:fldChar w:fldCharType="separate"/></w:r>
    <w:r>{rpr}<w:t>1</w:t></w:r>
    <w:r>{rpr}<w:fldChar w:fldCharType="end"/></w:r>
  </w:p>
</w:ftr>
"""


def build_docx(
    destination: Path,
    book: Any,
    chapters: list[Any],
    image_store: Any,
    reporter: Any,
    font_size: float = DEFAULT_FONT_SIZE,
    volume_title: str = "",
    include_cover: bool = False,
    include_intro: bool = False,
) -> tuple[int, int]:
    """写入单卷 DOCX，返回 (嵌入图片次数, 缺失图片次数)。

    默认不生成封面页和书名页，正文直接从该卷第一章开始。
    """
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    style_obj = _DocxStyle(font_size)
    media = _MediaRegistry()
    drawing_ids = _DrawingIds()
    body: list[str] = []
    embedded = 0
    missing = 0
    images_enabled = bool(getattr(image_store, "enabled", True))
    image_lookup = {item.url: item for item in getattr(image_store, "items", [])}
    cover = getattr(image_store, "cover", None)

    if include_cover and images_enabled and cover is not None:
        cover_xml = _image_paragraph(
            cover, media, drawing_ids, f"{getattr(book, 'title', '')} 封面",
            max_width=5.8, max_height=8.0, allow_upscale=True, before=700,
        )
        if cover_xml:
            body.append(cover_xml)
            body.append(_page_break())

    if include_intro:
        # 书名/卷名/作者/简介页（不含封面）
        title = str(getattr(book, "title", "") or "未命名")
        body.append(
            _paragraph(title, style="Title", style_obj=style_obj, bold=True, align="center")
        )
        if volume_title:
            body.append(
                _paragraph(
                    volume_title,
                    style="Subtitle",
                    style_obj=style_obj,
                    bold=True,
                    align="center",
                )
            )
        meta_parts: list[str] = []
        author = str(getattr(book, "author", "") or "")
        category = str(getattr(book, "category", "") or "")
        status = str(getattr(book, "status", "") or "")
        if author:
            meta_parts.append(f"作者：{author}")
        if category:
            meta_parts.append(f"文库：{category}")
        if status:
            meta_parts.append(f"状态：{status}")
        if meta_parts:
            body.append(
                _paragraph(
                    "　·　".join(meta_parts),
                    style="Subtitle",
                    style_obj=style_obj,
                    align="center",
                )
            )
        # 站点给的简介经常被截断，看起来像半句话，这里不再输出
        source = str(getattr(book, "source_url", "") or "")
        if source:
            body.append(
                _paragraph("来源：" + source, style="Source", style_obj=style_obj)
            )
        body.append(
            _paragraph(
                "本电子书仅供个人备份与试读，请支持正版。",
                style="Source",
                style_obj=style_obj,
            )
        )
        body.append(_page_break())

    # 每份 DOCX 只包含一卷，章节标题统一为一级标题。
    for index, chapter in enumerate(chapters):
        if index > 0:
            body.append(_page_break())
        chapter_title = str(
            getattr(chapter, "display_title", "") or getattr(chapter, "title", "")
        )
        body.append(_heading(chapter_title, 1, style_obj))

        for block in getattr(chapter, "blocks", []):
            block_type = block.__class__.__name__
            if block_type == "TextBlock":
                text = str(getattr(block, "text", "") or "")
                if text.strip():
                    body.append(
                        _paragraph(
                            text,
                            style="BodyText",
                            style_obj=style_obj,
                            indent=True,
                        )
                    )
            elif block_type == "ImageBlock":
                if not images_enabled:
                    continue
                url = str(getattr(block, "url", "") or "")
                item = image_lookup.get(url)
                if item is None:
                    missing += 1
                    continue
                image_xml = _image_paragraph(
                    item, media, drawing_ids,
                    str(getattr(block, "alt", "") or f"{chapter_title} 插图"),
                )
                if image_xml:
                    body.append(image_xml)
                    embedded += 1
                else:
                    missing += 1

    sect = """<w:sectPr>
  <w:footerReference w:type="default" r:id="rId3"/>
  <w:pgSz w:w="11906" w:h="16838"/>
  <w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440" w:header="851" w:footer="992" w:gutter="0"/>
  <w:cols w:space="425"/>
  <w:docGrid w:type="lines" w:linePitch="312"/>
</w:sectPr>"""
    document = (
        '<?xml version="1.0" encoding="utf-8" standalone="yes"?>\n'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture">'
        "<w:body>"
        + "".join(body)
        + sect
        + "</w:body></w:document>"
    )

    modified = _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    has_images = bool(media.entries)
    # 先写到临时文件，成功后再原子替换：中途崩溃/断电不会留下半个坏 DOCX
    temp_path = destination.with_name(
        f".{destination.name}.{os.getpid()}.part"
    )
    try:
        with zipfile.ZipFile(
            temp_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6
        ) as archive:
            archive.writestr("[Content_Types].xml", _content_types(has_images))
            archive.writestr("_rels/.rels", _root_relationships())
            archive.writestr("docProps/core.xml", _core_properties(book, modified, volume_title))
            archive.writestr("docProps/app.xml", _app_properties())
            archive.writestr("word/document.xml", document)
            archive.writestr("word/styles.xml", _styles_xml(style_obj))
            archive.writestr("word/settings.xml", _settings_xml())
            archive.writestr("word/footer1.xml", _footer_xml(style_obj))
            archive.writestr("word/_rels/document.xml.rels", _document_relationships(media))
            for _rel_id, media_name, path, _media_type in media.entries:
                archive.write(path, f"word/media/{media_name}")
        os.replace(temp_path, destination)
    finally:
        try:
            temp_path.unlink(missing_ok=True)
        except Exception:
            pass

    if reporter is not None:
        try:
            reporter.debug(
                f"DOCX：{len(media.entries)} 个媒体文件，{embedded} 处插图，"
                f"字体 {FONT_NAME} {style_obj.font_size:g}pt"
            )
        except Exception:
            pass
    return embedded, missing
