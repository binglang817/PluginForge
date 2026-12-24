from __future__ import annotations

import html as html_lib
import os
import re
from pathlib import Path
from urllib.parse import unquote

import markdown
from PySide6.QtCore import QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QDesktopServices,
    QImage,
    QKeySequence,
    QShortcut,
    QTextCursor,
)
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QSizePolicy,
    QSplitter,
    QStackedWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from pluginforge.icons import icon
from pluginforge.plugin_api import PluginBase
from pluginforge.theme import Theme
from pluginforge.ui_kit import Card, button, label

MARKDOWN_EXTS = {".md", ".markdown", ".mdown", ".mkd", ".txt"}
FENCE_RE = re.compile(r"^\s*(```+|~~~+)")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")


def _decode_file(path: Path) -> tuple[str, str]:
    raw = path.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw[3:].decode("utf-8", "replace"), "utf-8-bom"
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16", "replace").lstrip("\ufeff"), "utf-16"
    for encoding in ("utf-8", "gb18030"):
        try:
            return raw.decode(encoding), encoding
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace"), "utf-8"


def _clean_heading(text: str) -> str:
    text = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"`([^`]*)`", r"\1", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"[*_~]", "", text)
    return re.sub(r"\s+", " ", text).strip()


def _headings(text: str) -> list[tuple[int, str]]:
    result: list[tuple[int, str]] = []
    in_fence = False
    fence = ""
    for line in text.splitlines():
        match = FENCE_RE.match(line)
        if match:
            token = match.group(1)[:3]
            if not in_fence:
                in_fence, fence = True, token
            elif token == fence:
                in_fence, fence = False, ""
            continue
        if in_fence:
            continue
        heading = HEADING_RE.match(line)
        if heading:
            title = _clean_heading(heading.group(2))
            if title:
                result.append((len(heading.group(1)), title))
    return result


class MarkdownView(QTextBrowser):
    filesDropped = Signal(list)
    zoomRequested = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setOpenLinks(False)
        self.setOpenExternalLinks(False)
        self.setFrameShape(QFrame.Shape.NoFrame)

    @staticmethod
    def _valid(path: str) -> bool:
        return Path(path).suffix.lower() in MARKDOWN_EXTS

    def dragEnterEvent(self, event):  # noqa: N802
        if event.mimeData().hasUrls():
            if any(
                url.isLocalFile() and self._valid(url.toLocalFile())
                for url in event.mimeData().urls()
            ):
                event.acceptProposedAction()
                return
        event.ignore()

    def dropEvent(self, event):  # noqa: N802
        files = [
            url.toLocalFile()
            for url in event.mimeData().urls()
            if url.isLocalFile() and self._valid(url.toLocalFile())
        ]
        if files:
            self.filesDropped.emit(files)
            event.acceptProposedAction()
            return
        event.ignore()

    def wheelEvent(self, event):  # noqa: N802
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.zoomRequested.emit(1 if event.angleDelta().y() > 0 else -1)
            event.accept()
            return
        super().wheelEvent(event)


class EmptyPage(QWidget):
    filesDropped = Signal(list)
    openClicked = Signal()

    def __init__(self, theme: Theme, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setAcceptDrops(True)
        self._theme = theme
        self.setMinimumHeight(420)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 30, 30, 30)
        layout.setSpacing(10)
        layout.addStretch(1)
        self.icon_label = QLabel()
        self.icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.icon_label)
        title = label("打开一份 Markdown", "h1")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)
        hint = label("拖入 .md / .markdown 文件，或点击下方按钮选择。", "muted")
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.open_btn = button("选择文件", theme, "primary", "file")
        self.open_btn.clicked.connect(lambda: self.openClicked.emit())
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(self.open_btn)
        row.addStretch(1)
        layout.addLayout(row)
        layout.addStretch(1)
        self.apply_theme(theme)

    def apply_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.icon_label.setPixmap(icon("book", theme.accent_text, 120).pixmap(52, 52))
        self.open_btn.setIcon(icon("file", theme.on_accent, 32))
        self.open_btn.setIconSize(QSize(16, 16))

    def dragEnterEvent(self, event):  # noqa: N802
        if event.mimeData().hasUrls():
            if any(
                url.isLocalFile()
                and Path(url.toLocalFile()).suffix.lower() in MARKDOWN_EXTS
                for url in event.mimeData().urls()
            ):
                event.acceptProposedAction()
                return
        event.ignore()

    def dropEvent(self, event):  # noqa: N802
        files = [
            url.toLocalFile()
            for url in event.mimeData().urls()
            if url.isLocalFile()
            and Path(url.toLocalFile()).suffix.lower() in MARKDOWN_EXTS
        ]
        if files:
            self.filesDropped.emit(files)
            event.acceptProposedAction()
            return
        event.ignore()


class Plugin(PluginBase):
    def __init__(self, context) -> None:
        super().__init__(context)
        self.current_path = ""
        self.current_text = ""
        self.current_encoding = "utf-8"
        self.headings: list[tuple[int, str, int]] = []
        self._theme = context.theme
        self.font_pt = max(9, min(22, int(context.settings.get("markdown.font_size", 12) or 12)))
        self._build()
        QTimer.singleShot(0, self._restore_last)

    def create_widget(self):
        return self.page

    # ------------------------------------------------------------------ build
    def _build(self) -> None:
        self.page, body, layout = self.make_page()
        theme = self._theme
        layout.setSpacing(13)

        self.toolbar = QFrame()
        self.toolbar.setProperty("card", "true")
        row = QHBoxLayout(self.toolbar)
        row.setContentsMargins(14, 9, 12, 9)
        row.setSpacing(8)
        self.open_btn = button("打开 Markdown", theme, "primary", "file")
        self.open_btn.clicked.connect(self._pick_file)
        row.addWidget(self.open_btn)
        self.path_label = label("尚未打开文件", "muted")
        self.path_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        row.addWidget(self.path_label, 1)
        self.reload_btn = button("", theme, "ghost", "refresh")
        self.reload_btn.setFixedSize(32, 30)
        self.reload_btn.setToolTip("重新加载")
        self.reload_btn.setEnabled(False)
        self.reload_btn.clicked.connect(self._reload)
        row.addWidget(self.reload_btn)
        self.zoom_out = button("A−", theme, "secondary")
        self.zoom_out.setFixedSize(48, 30)
        self.zoom_out.setToolTip("缩小字号（Ctrl+-）")
        self.zoom_out.clicked.connect(lambda: self._zoom(-1))
        row.addWidget(self.zoom_out)
        self.zoom_in = button("A+", theme, "secondary")
        self.zoom_in.setFixedSize(48, 30)
        self.zoom_in.setToolTip("放大字号（Ctrl++）")
        self.zoom_in.clicked.connect(lambda: self._zoom(1))
        row.addWidget(self.zoom_in)
        self.source_btn = button("源码", theme, "secondary", "file")
        self.source_btn.setCheckable(True)
        self.source_btn.setFixedHeight(30)
        self.source_btn.setEnabled(False)
        self.source_btn.setToolTip("在渲染视图和原始 Markdown 之间切换")
        self.source_btn.toggled.connect(self._toggle_source)
        row.addWidget(self.source_btn)
        layout.addWidget(self.toolbar)

        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setHandleWidth(10)
        self.splitter.setMinimumHeight(440)
        self.outline_card = Card("目录", "标题大纲", "book")
        self.outline_card.setMinimumWidth(190)
        self.outline_card.setMaximumWidth(300)
        self.outline = QListWidget()
        self.outline.setSpacing(1)
        self.outline.itemClicked.connect(self._outline_clicked)
        self.outline_card.add(self.outline)
        self.splitter.addWidget(self.outline_card)

        self.reader_frame = QFrame()
        self.reader_frame.setProperty("card", "true")
        reader_layout = QVBoxLayout(self.reader_frame)
        reader_layout.setContentsMargins(9, 9, 9, 7)
        reader_layout.setSpacing(5)
        self.stack = QStackedWidget()
        self.empty_page = EmptyPage(theme)
        self.empty_page.openClicked.connect(self._pick_file)
        self.empty_page.filesDropped.connect(self._drop_files)
        self.viewer = MarkdownView()
        self.viewer.filesDropped.connect(self._drop_files)
        self.viewer.anchorClicked.connect(self._anchor_clicked)
        self.viewer.zoomRequested.connect(self._zoom)
        self.source_view = QPlainTextEdit()
        self.source_view.setReadOnly(True)
        self.source_view.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.stack.addWidget(self.empty_page)
        self.stack.addWidget(self.viewer)
        self.stack.addWidget(self.source_view)
        reader_layout.addWidget(self.stack, 1)
        self.stats_label = label("拖入或打开 Markdown 文件", "caption")
        reader_layout.addWidget(self.stats_label)
        self.splitter.addWidget(self.reader_frame)
        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setSizes([230, 780])
        layout.addWidget(self.splitter, 1)

        QShortcut(QKeySequence.StandardKey.Open, self.page, activated=self._pick_file)
        QShortcut(QKeySequence.StandardKey.Refresh, self.page, activated=self._reload)
        QShortcut(QKeySequence("Ctrl++"), self.page, activated=lambda: self._zoom(1))
        QShortcut(QKeySequence("Ctrl+="), self.page, activated=lambda: self._zoom(1))
        QShortcut(QKeySequence("Ctrl+-"), self.page, activated=lambda: self._zoom(-1))

    # ------------------------------------------------------------------ open
    def _pick_file(self) -> None:
        start = ""
        if self.current_path:
            start = str(Path(self.current_path).parent)
        else:
            last = str(self.ctx.settings.get("markdown.last_file", "") or "")
            if last:
                start = str(Path(last).parent)
        file, _ = QFileDialog.getOpenFileName(
            self.page,
            "打开 Markdown 文件",
            start,
            "Markdown (*.md *.markdown *.mdown *.mkd *.txt);;所有文件 (*.*)",
        )
        if file:
            self._open_file(file)

    def _drop_files(self, files: list[str]) -> None:
        if files:
            self._open_file(files[0])

    def _open_file(self, path: str | Path, quiet: bool = False) -> None:
        file_path = Path(path).expanduser()
        if not file_path.exists() or not file_path.is_file():
            if not quiet:
                QMessageBox.warning(self.page, "无法打开", f"文件不存在：\n{file_path}")
            return
        try:
            text, encoding = _decode_file(file_path)
        except Exception as exc:
            if not quiet:
                QMessageBox.warning(self.page, "读取失败", str(exc))
            return
        self.current_path = str(file_path.resolve())
        self.current_text = text
        self.current_encoding = encoding
        self.path_label.setText(self._short_path(self.current_path))
        self.path_label.setToolTip(self.current_path)
        self.source_view.setPlainText(text)
        self.reload_btn.setEnabled(True)
        self.source_btn.setEnabled(True)
        self.ctx.settings.set("markdown.last_file", self.current_path)
        if self.source_btn.isChecked():
            self.stack.setCurrentWidget(self.source_view)
        else:
            self.stack.setCurrentWidget(self.viewer)
        self._render_document()
        self._update_stats()

    def _restore_last(self) -> None:
        last = str(self.ctx.settings.get("markdown.last_file", "") or "")
        if last and Path(last).exists():
            self._open_file(last, quiet=True)

    def _reload(self) -> None:
        if self.current_path:
            self._open_file(self.current_path)

    # ------------------------------------------------------------------ render
    def _render_document(self) -> None:
        if not self.current_text:
            self.stack.setCurrentWidget(self.empty_page)
            return
        base_dir = Path(self.current_path).parent if self.current_path else Path.cwd()
        max_width = max(360, self.viewer.viewport().width() - 72)
        html = self._markdown_html(self.current_text, base_dir, max_width)
        scroll = self.viewer.verticalScrollBar().value()
        self.viewer.document().setBaseUrl(QUrl.fromLocalFile(str(base_dir) + os.sep))
        self.viewer.setSearchPaths([str(base_dir)])
        self.viewer.setHtml(html)
        self.viewer.document().setBaseUrl(QUrl.fromLocalFile(str(base_dir) + os.sep))
        self.viewer.document().setDocumentMargin(22)
        self.viewer.setOpenLinks(False)
        self.viewer.setOpenExternalLinks(False)
        QTimer.singleShot(0, lambda: self.viewer.verticalScrollBar().setValue(scroll))
        self._populate_outline()
        if not self.source_btn.isChecked():
            self.stack.setCurrentWidget(self.viewer)

    def _markdown_html(self, text: str, base_dir: Path, max_width: int) -> str:
        try:
            body = markdown.markdown(
                text,
                extensions=["extra", "sane_lists", "toc"],
                output_format="html5",
            )
        except Exception as exc:
            body = f"<p>Markdown 渲染失败：{html_lib.escape(str(exc))}</p>"
        c = self._theme
        font = self.font_pt
        text_color = c.text
        muted = c.muted
        accent = c.accent_text
        border = c.border
        code_bg = c.surface_alt
        pre_bg = c.log_bg
        pre_color = c.log_text
        mono = "Cascadia Mono, Consolas, monospace"

        # 标题
        specs = {
            1: (font + 11, f"border-bottom:1px solid {border}; padding-bottom:4px;"),
            2: (font + 7, ""),
            3: (font + 3, ""),
            4: (font + 1, ""),
            5: (font, ""),
            6: (font, f"color:{muted};"),
        }
        for level, (size, extra) in specs.items():
            style = (
                f"color:{text_color}; font-size:{size}pt; font-weight:700; "
                f"margin-top:{max(12, 24 - level * 2)}px; margin-bottom:8px; {extra}"
            )
            body = re.sub(
                rf"<h{level}([^>]*)>",
                lambda m, lvl=level, st=style: f'<h{lvl}{m.group(1)} style="{st}">',
                body,
            )
        body = re.sub(
            r"<p>",
            f'<p style="color:{text_color}; font-size:{font}pt; margin:9px 0; line-height:1.7;">',
            body,
        )
        body = re.sub(
            r"<blockquote>",
            f'<blockquote style="color:{muted}; border-left:4px solid {accent}; '
            f'margin:10px 0; padding-left:14px;">',
            body,
        )
        body = re.sub(
            r"<pre><code([^>]*)>",
            lambda m: f'<pre style="background:{pre_bg}; color:{pre_color}; '
            f'border:1px solid {border}; padding:10px; font-family:{mono}; '
            f'font-size:{max(9, font - 1)}pt; white-space:pre-wrap;">'
            f'<code{m.group(1)} style="background:transparent; color:{pre_color}; '
            f'font-family:{mono}; font-size:{max(9, font - 1)}pt;">',
            body,
        )
        body = re.sub(
            r"<pre>",
            f'<pre style="background:{pre_bg}; color:{pre_color}; '
            f'border:1px solid {border}; padding:10px; font-family:{mono}; '
            f'font-size:{max(9, font - 1)}pt; white-space:pre-wrap;">',
            body,
        )
        body = re.sub(
            r"<code>",
            f'<code style="background:{code_bg}; color:{pre_color}; '
            f'font-family:{mono}; font-size:{max(9, font - 1)}pt; padding:1px 3px;">',
            body,
        )
        body = re.sub(
            r"<a ([^>]*?)>",
            lambda m: f'<a {m.group(1)} style="color:{accent}; text-decoration:none;">',
            body,
        )
        body = re.sub(
            r"<strong>", f'<strong style="font-weight:700; color:{text_color};">', body
        )
        body = re.sub(
            r"<ul>", f'<ul style="margin:7px 0; padding-left:26px; color:{text_color};">', body
        )
        body = re.sub(
            r"<ol>", f'<ol style="margin:7px 0; padding-left:26px; color:{text_color};">', body
        )
        body = re.sub(
            r"<li>", f'<li style="color:{text_color}; font-size:{font}pt; margin:3px 0;">', body
        )
        body = re.sub(
            r"<hr\s*/?>",
            f'<hr style="border:none; border-top:1px solid {border}; margin:18px 0;" />',
            body,
        )
        body = re.sub(
            r"<table>",
            f'<table style="border-collapse:collapse; margin:12px 0;" cellspacing="0" cellpadding="5">',
            body,
        )
        body = re.sub(
            r"<th>",
            f'<th style="background:{code_bg}; color:{text_color}; '
            f'border:1px solid {border}; padding:6px 9px; text-align:left;">',
            body,
        )
        body = re.sub(
            r"<td>",
            f'<td style="color:{text_color}; border:1px solid {border}; padding:6px 9px;">',
            body,
        )
        body = self._style_images(body, base_dir, max_width)
        return (
            "<html><head><meta charset='utf-8'>"
            f"<style>body {{ background:{c.surface}; }}</style></head>"
            f'<body style="background:{c.surface}; color:{text_color}; '
            f"font-family:'Microsoft YaHei UI'; font-size:{font}pt;\">{body}</body></html>"
        )

    def _style_images(self, body: str, base_dir: Path, max_width: int) -> str:
        def repl(match: re.Match) -> str:
            attrs = match.group(1)
            style = "max-width:100%;"
            src_match = re.search(r'src="([^"]+)"', attrs)
            if src_match:
                src = html_lib.unescape(src_match.group(1))
                if not src.lower().startswith(("http://", "https://", "data:")):
                    image_path = Path(unquote(src))
                    if not image_path.is_absolute():
                        image_path = base_dir / image_path
                    image = QImage(str(image_path))
                    if not image.isNull() and image.width() > max_width:
                        height = max(1, int(image.height() * max_width / image.width()))
                        attrs += f' width="{max_width}" height="{height}"'
            return f'<img{attrs} style="{style}">'

        return re.sub(r"<img([^>]*?)>", repl, body)

    # ---------------------------------------------------------------- outline
    def _populate_outline(self) -> None:
        self.outline.clear()
        self.headings = []
        if not self.current_text:
            return
        raw_headings = _headings(self.current_text)
        doc = self.viewer.document()
        search_pos = 0
        for level, title in raw_headings:
            cursor = doc.find(title, search_pos)
            if cursor.isNull():
                cursor = doc.find(title)
            position = cursor.selectionStart() if not cursor.isNull() else -1
            if position >= 0:
                search_pos = position + 1
            self.headings.append((level, title, position))
            item = QListWidgetItem("  " * (level - 1) + title)
            item.setData(Qt.ItemDataRole.UserRole, position)
            item.setData(Qt.ItemDataRole.UserRole + 1, level)
            item.setToolTip(title)
            font = item.font()
            font.setBold(level <= 2)
            item.setFont(font)
            self.outline.addItem(item)
        if not self.headings:
            item = QListWidgetItem("（没有标题）")
            item.setFlags(Qt.ItemFlag.NoItemFlags)
            self.outline.addItem(item)
        self._color_outline()

    def _color_outline(self) -> None:
        for index in range(self.outline.count()):
            item = self.outline.item(index)
            level = item.data(Qt.ItemDataRole.UserRole + 1)
            if level is None:
                continue
            color = self._theme.text if level <= 2 else self._theme.muted
            item.setForeground(QBrush(QColor(color)))

    def _outline_clicked(self, item: QListWidgetItem) -> None:
        position = item.data(Qt.ItemDataRole.UserRole)
        if not isinstance(position, int) or position < 0:
            return
        if self.source_btn.isChecked():
            self.source_btn.setChecked(False)
            self.stack.setCurrentWidget(self.viewer)
        cursor = QTextCursor(self.viewer.document())
        cursor.setPosition(position)
        self.viewer.setTextCursor(cursor)
        self.viewer.ensureCursorVisible()

    # ----------------------------------------------------------------- source
    def _toggle_source(self, checked: bool) -> None:
        self.source_btn.setText("渲染" if checked else "源码")
        self.source_btn.setIcon(
            icon("book" if checked else "file", self._theme.text, 32)
        )
        if checked:
            self.stack.setCurrentWidget(self.source_view)
        elif self.current_text:
            self.stack.setCurrentWidget(self.viewer)

    def _zoom(self, delta: int) -> None:
        new_size = max(9, min(22, self.font_pt + int(delta)))
        if new_size == self.font_pt:
            return
        self.font_pt = new_size
        self.ctx.settings.set("markdown.font_size", new_size)
        if self.current_text:
            self._render_document()
        self._style_text_widgets()

    # ------------------------------------------------------------------ links
    def _anchor_clicked(self, url: QUrl) -> None:
        if url.scheme in ("http", "https", "mailto"):
            QDesktopServices.openUrl(url)
            return
        if url.isLocalFile():
            target = Path(url.toLocalFile())
            if target.suffix.lower() in MARKDOWN_EXTS:
                self._open_file(target)
            else:
                QDesktopServices.openUrl(url)
            return
        if url.hasFragment():
            self.viewer.scrollToAnchor(url.fragment())

    # ------------------------------------------------------------------- misc
    @staticmethod
    def _short_path(path: str, limit: int = 68) -> str:
        text = str(path)
        if len(text) <= limit:
            return text
        keep = max(8, (limit - 3) // 2)
        return text[:keep] + "..." + text[-keep:]

    def _update_stats(self) -> None:
        if not self.current_text:
            self.stats_label.setText("拖入或打开 Markdown 文件")
            return
        cjk = len(re.findall(r"[\u4e00-\u9fff]", self.current_text))
        words = len(re.findall(r"[A-Za-z0-9_]+", self.current_text))
        self.stats_label.setText(
            f"{cjk + words:,} 字    ·    {len(self.headings)} 个标题    ·    "
            f"{self.current_encoding.upper()}"
        )

    # ------------------------------------------------------------------ theme
    def apply_theme(self, theme: Theme) -> None:
        self._theme = theme
        if getattr(self, "page", None) is None:
            return
        self.page.setPalette(theme.palette())
        self.page.setStyleSheet(theme.qss(scope=f"PluginPage_{self.manifest.id}"))
        self.outline_card.apply_theme(theme)
        self.empty_page.apply_theme(theme)
        self.open_btn.setIcon(icon("file", theme.on_accent, 32))
        self.reload_btn.setIcon(icon("refresh", theme.muted, 32))
        for widget in (self.open_btn, self.reload_btn):
            widget.setIconSize(QSize(16, 16))
        self.source_btn.setIcon(icon("book" if self.source_btn.isChecked() else "file", theme.text, 32))
        self.source_btn.setIconSize(QSize(15, 15))
        self.splitter.setStyleSheet(
            f"QSplitter::handle {{ background: {theme.bg}; }}"
        )
        self._style_text_widgets()
        self._color_outline()
        if self.current_text:
            self._render_document()
            self._update_stats()

    def _style_text_widgets(self) -> None:
        c = self._theme
        self.viewer.setStyleSheet(
            f"QTextBrowser {{ background: {c.surface}; color: {c.text}; border: none; }}"
        )
        self.source_view.setStyleSheet(
            f"QPlainTextEdit {{ background: {c.surface}; color: {c.text}; "
            f"border: none; padding: 18px; "
            f"font-family: 'Cascadia Mono','Consolas',monospace; "
            f"font-size: {max(9, self.font_pt)}pt; "
            f"selection-background-color: {c.accent}; "
            f"selection-color: {c.on_accent}; }}"
        )
        self.empty_page.apply_theme(c)

    def shutdown(self) -> None:
        pass
