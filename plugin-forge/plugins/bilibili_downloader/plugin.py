from __future__ import annotations

import re
import threading
import time
from pathlib import Path
from urllib.parse import urlparse

from PySide6.QtCore import QObject, QSize, Qt, Signal
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QProgressBar,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from pluginforge.icons import icon
from pluginforge.plugin_api import PluginBase, open_path
from pluginforge.theme import Theme
from pluginforge.ui_kit import Card, LogView, PathPicker, button, label

from yt_dlp import YoutubeDL
from yt_dlp.utils import DownloadError

HOSTS = ("bilibili.com", "b23.tv", "bili2233.cn", "bilibili.tv")
QUALITIES = [
    ("最佳画质", "bestvideo*+bestaudio/best"),
    ("2160P", "bestvideo*[height<=2160]+bestaudio/best[height<=2160]"),
    ("1080P", "bestvideo*[height<=1080]+bestaudio/best[height<=1080]"),
    ("720P", "bestvideo*[height<=720]+bestaudio/best[height<=720]"),
    ("480P", "bestvideo*[height<=480]+bestaudio/best[height<=480]"),
    ("360P", "bestvideo*[height<=360]+bestaudio/best[height<=360]"),
    ("仅音频（M4A）", "bestaudio/best"),
]
COOKIE_LABELS = [
    "不使用（匿名清晰度）",
    "从 Edge 读取",
    "从 Chrome 读取",
    "从 Firefox 读取",
    "Cookies 文件（Netscape 格式）",
]
BV_RE = re.compile(r"^BV[0-9A-Za-z]{10}$")
AV_RE = re.compile(r"^av\d+$", re.IGNORECASE)


class DownloadCancelled(Exception):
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
    parsed = urlparse(text)
    if parsed.scheme.lower() not in ("http", "https"):
        raise ValueError("只支持 http / https 链接")
    host = (parsed.hostname or "").lower()
    if not any(host == allowed or host.endswith("." + allowed) for allowed in HOSTS):
        raise ValueError("只支持 bilibili.com / b23.tv 等 B 站链接")
    return text


def fmt_duration(seconds) -> str:
    try:
        total = int(float(seconds or 0))
    except Exception:
        return "--:--"
    if total <= 0:
        return "--:--"
    hours, rest = divmod(total, 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes:02d}:{secs:02d}"


def fmt_speed(value) -> str:
    try:
        speed = float(value or 0)
    except Exception:
        return ""
    if speed <= 0:
        return ""
    for unit in ("B/s", "KB/s", "MB/s", "GB/s"):
        if speed < 1024 or unit == "GB/s":
            return f"{speed:.0f} {unit}" if unit == "B/s" else f"{speed:.1f} {unit}"
        speed /= 1024
    return ""


def clean_message(exc) -> str:
    text = re.sub(r"\x1b\[[0-9;]*m", "", str(exc or ""))
    text = re.sub(r"\s+", " ", text).strip()
    return text[:900] or type(exc).__name__


def ffmpeg_path() -> str:
    try:
        import imageio_ffmpeg

        path = imageio_ffmpeg.get_ffmpeg_exe()
        return path if path and Path(path).exists() else ""
    except Exception:
        return ""


class YtdlpLogger:
    def __init__(self, emit) -> None:
        self.emit = emit
        self.debug_messages: list[str] = []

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


def compact_info(info: dict, source_url: str) -> dict:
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
            entries.append(
                {
                    "title": str(entry.get("title") or f"P{index}"),
                    "url": str(url),
                    "duration": entry.get("duration"),
                    "id": str(entry.get("id") or ""),
                }
            )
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
        "duration": info.get("duration"),
        "id": str(info.get("id") or ""),
        "description": description[:500],
        "is_playlist": is_playlist,
        "entries": entries,
    }


class Bridge(QObject):
    parse_done = Signal(dict)
    parse_error = Signal(str)
    log = Signal(str)
    progress = Signal(int, str)
    download_done = Signal(dict)
    download_error = Signal(str)
    download_cancelled = Signal()


class Plugin(PluginBase):
    def __init__(self, context) -> None:
        super().__init__(context)
        self._theme = context.theme
        self._alive = True
        self.busy: str | None = None
        self.parsed: dict | None = None
        self.parsed_url = ""
        self.cancel_event = threading.Event()
        self._thread: threading.Thread | None = None
        self.last_dir = ""
        self._bridge = Bridge()
        self._bridge.parse_done.connect(self._on_parse_done)
        self._bridge.parse_error.connect(self._on_parse_error)
        self._bridge.log.connect(self._append_log)
        self._bridge.progress.connect(self._on_progress)
        self._bridge.download_done.connect(self._on_download_done)
        self._bridge.download_error.connect(self._on_download_error)
        self._bridge.download_cancelled.connect(self._on_download_cancelled)
        self._build()
        self._restore()

    def create_widget(self):
        return self.page

    # ------------------------------------------------------------------ build
    def _build(self) -> None:
        self.page, body, layout = self.make_page()
        theme = self._theme
        settings = self.ctx.settings

        self.source_card = Card(
            "视频链接",
            "支持 bilibili.com 的视频 / 番剧 / 分P / 合集，以及 b23.tv 短链。",
            "play",
        )
        layout.addWidget(self.source_card)
        url_row = QHBoxLayout()
        url_row.setSpacing(8)
        self.url_edit = QLineEdit()
        self.url_edit.setPlaceholderText("粘贴 Bilibili 链接或 BV 号，例如 https://www.bilibili.com/video/BV1GJ411x7h7")
        self.url_edit.returnPressed.connect(self._parse)
        self.paste_btn = button("粘贴", theme, "secondary", "file")
        self.paste_btn.clicked.connect(self._paste)
        self.parse_btn = button("解析", theme, "primary", "refresh")
        self.parse_btn.clicked.connect(self._parse)
        url_row.addWidget(self.url_edit, 1)
        url_row.addWidget(self.paste_btn)
        url_row.addWidget(self.parse_btn)
        self.source_card.add(url_row)
        self.source_card.add(
            label(
                "清晰度受视频本身和登录状态限制：匿名通常只能取到 480P/720P；更高画质请在下方选择浏览器 Cookie。",
                "caption",
            )
        )
        layout.addWidget(self.source_card)

        columns = QHBoxLayout()
        columns.setSpacing(15)
        layout.addLayout(columns, 1)
        left = QVBoxLayout()
        left.setSpacing(15)
        columns.addLayout(left, 3)
        right = QVBoxLayout()
        right.setSpacing(15)
        columns.addLayout(right, 2)

        self.info_card = Card("解析结果", "粘贴链接后点击「解析」", "file")
        left.addWidget(self.info_card)
        self.info_title = label("尚未解析", "h2")
        self.info_title.setWordWrap(True)
        self.info_meta = label("未读取到视频信息。", "muted")
        self.info_meta.setWordWrap(True)
        self.info_desc = label("", "caption")
        self.info_desc.setWordWrap(True)
        self.info_desc.setMaximumHeight(52)
        self.info_card.add(self.info_title)
        self.info_card.add(self.info_meta)
        self.info_card.add(self.info_desc)

        self.parts_box = QWidget()
        parts_layout = QVBoxLayout(self.parts_box)
        parts_layout.setContentsMargins(0, 2, 0, 0)
        parts_layout.setSpacing(6)
        self.parts_list = QListWidget()
        self.parts_list.setMinimumHeight(112)
        self.parts_list.setMaximumHeight(186)
        self.parts_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.parts_list.itemChanged.connect(self._parts_changed)
        parts_layout.addWidget(self.parts_list)
        parts_row = QHBoxLayout()
        parts_row.setSpacing(8)
        self.parts_all_btn = button("全选", theme, "ghost")
        self.parts_all_btn.clicked.connect(lambda: self._set_all_parts(True))
        self.parts_none_btn = button("全不选", theme, "ghost")
        self.parts_none_btn.clicked.connect(lambda: self._set_all_parts(False))
        self.parts_hint = label("", "caption")
        parts_row.addWidget(self.parts_all_btn)
        parts_row.addWidget(self.parts_none_btn)
        parts_row.addStretch(1)
        parts_row.addWidget(self.parts_hint)
        parts_layout.addLayout(parts_row)
        self.parts_box.hide()
        self.info_card.add(self.parts_box)

        self.settings_card = Card("下载设置", "yt-dlp + 内置 ffmpeg", "settings")
        left.addWidget(self.settings_card)
        self.settings_card.add(label("输出目录", "h3"))
        self.out_picker = PathPicker(theme, "dir", "选择保存文件夹")
        self.out_picker.set_path(
            str(settings.get("bili.output_dir", str(Path.home() / "Videos" / "Bilibili下载")))
        )
        self.settings_card.add(self.out_picker)

        self.settings_card.add(label("清晰度", "h3"))
        self.quality_combo = QComboBox()
        for name, selector in QUALITIES:
            self.quality_combo.addItem(name, selector)
        self.quality_combo.setCurrentIndex(
            max(0, min(len(QUALITIES) - 1, int(settings.get("bili.quality", 0) or 0)))
        )
        self.quality_combo.currentIndexChanged.connect(self._quality_changed)
        self.settings_card.add(self.quality_combo)

        self.settings_card.add(label("封装格式", "h3"))
        self.container_combo = QComboBox()
        self.container_combo.addItems(["MP4", "MKV"])
        self.container_combo.setCurrentIndex(max(0, min(1, int(settings.get("bili.container", 0) or 0))))
        self.settings_card.add(self.container_combo)

        self.settings_card.add(label("Cookie（用于登录后才能看的高画质）", "h3"))
        self.cookie_combo = QComboBox()
        self.cookie_combo.addItems(COOKIE_LABELS)
        self.cookie_combo.setCurrentIndex(
            max(0, min(len(COOKIE_LABELS) - 1, int(settings.get("bili.cookie", 0) or 0)))
        )
        self.cookie_combo.currentIndexChanged.connect(self._cookie_changed)
        self.settings_card.add(self.cookie_combo)
        self.cookie_box = QWidget()
        cookie_layout = QVBoxLayout(self.cookie_box)
        cookie_layout.setContentsMargins(0, 0, 0, 0)
        cookie_layout.setSpacing(6)
        self.cookie_picker = PathPicker(
            theme, "file", "选择导出的 cookies.txt", "Cookies 文件 (*.txt);;所有文件 (*.*)"
        )
        self.cookie_picker.set_path(str(settings.get("bili.cookie_file", "")))
        cookie_layout.addWidget(self.cookie_picker)
        self.settings_card.add(self.cookie_box)

        option_row = QHBoxLayout()
        option_row.setSpacing(16)
        self.subtitles_box = QCheckBox("下载字幕（如有，转为 SRT）")
        self.subtitles_box.setChecked(bool(settings.get("bili.subtitles", True)))
        option_row.addWidget(self.subtitles_box)
        self.cover_box = QCheckBox("保存封面图")
        self.cover_box.setChecked(bool(settings.get("bili.cover", False)))
        option_row.addWidget(self.cover_box)
        option_row.addStretch(1)
        self.settings_card.add(option_row)
        note = label(
            "Cookie 只在本机读取，用于向 B 站请求有权限的清晰度，不会写入日志或上传。"
            "从浏览器读取 Cookie 时建议先关闭对应浏览器；Chrome 新版本可能限制读取，此时请改用 cookies.txt。",
            "caption",
        )
        note.setWordWrap(True)
        note.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.settings_card.add(note)
        left.addStretch(1)

        self.task_card = Card("下载任务", "解析完成后开始下载", "play")
        right.addWidget(self.task_card)
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setTextVisible(False)
        self.task_card.add(self.progress)
        self.stage_label = label("等待解析", "muted")
        self.stage_label.setWordWrap(True)
        self.task_card.add(self.stage_label)
        action_row = QHBoxLayout()
        action_row.setSpacing(8)
        self.start_btn = button("开始下载", theme, "primary", "play")
        self.start_btn.setEnabled(False)
        self.start_btn.clicked.connect(self._start_or_stop)
        action_row.addWidget(self.start_btn, 1)
        self.open_btn = button("打开目录", theme, "secondary", "folder")
        self.open_btn.clicked.connect(lambda: open_path(self.out_picker.path()))
        self.open_btn.setEnabled(False)
        action_row.addWidget(self.open_btn)
        self.task_card.add(action_row)
        self.result_label = label("", "caption")
        self.result_label.setWordWrap(True)
        self.task_card.add(self.result_label)

        self.log_card = Card("日志", "解析、下载与合并过程", "file")
        right.addWidget(self.log_card, 1)
        self.log = LogView(min_height=250)
        self.log_card.add(self.log)

        self._cookie_changed()
        self._quality_changed()

    def _restore(self) -> None:
        last_url = str(self.ctx.settings.get("bili.last_url", "") or "")
        if last_url:
            self.url_edit.setText(last_url)

    # ------------------------------------------------------------------ helpers
    def _cookie_options(self) -> dict:
        index = self.cookie_combo.currentIndex()
        if index == 1:
            return {"cookiesfrombrowser": ("edge",)}
        if index == 2:
            return {"cookiesfrombrowser": ("chrome",)}
        if index == 3:
            return {"cookiesfrombrowser": ("firefox",)}
        if index == 4:
            path = self.cookie_picker.path()
            if not path or not Path(path).exists():
                raise ValueError("请选择存在的 cookies.txt 文件")
            return {"cookiefile": path}
        return {}

    def _selected_items(self) -> list[dict]:
        if not self.parsed:
            return []
        if self.parsed.get("is_playlist") and not self.parts_box.isHidden():
            items: list[dict] = []
            for index in range(self.parts_list.count()):
                row = self.parts_list.item(index)
                if row.checkState() == Qt.CheckState.Checked:
                    data = row.data(Qt.ItemDataRole.UserRole)
                    if isinstance(data, dict):
                        items.append(data)
            return items
        return [{"title": self.parsed["title"], "url": self.parsed["url"]}]

    def _parts_changed(self, *_args) -> None:
        self._update_parts_hint()
        if self.busy is None:
            self.start_btn.setEnabled(bool(self._selected_items()))

    def _update_parts_hint(self) -> None:
        total = self.parts_list.count()
        selected = sum(
            1
            for i in range(total)
            if self.parts_list.item(i).checkState() == Qt.CheckState.Checked
        )
        self.parts_hint.setText(f"已选 {selected} / {total}")
        if self.busy is None:
            self.start_btn.setEnabled(bool(self._selected_items()))

    def _set_all_parts(self, checked: bool) -> None:
        self.parts_list.blockSignals(True)
        for index in range(self.parts_list.count()):
            self.parts_list.item(index).setCheckState(
                Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
            )
        self.parts_list.blockSignals(False)
        self._update_parts_hint()

    def _quality_changed(self, *_args) -> None:
        if hasattr(self, "container_combo"):
            self.container_combo.setEnabled(self.quality_combo.currentIndex() != len(QUALITIES) - 1)

    def _cookie_changed(self, *_args) -> None:
        if hasattr(self, "cookie_box"):
            self.cookie_box.setVisible(self.cookie_combo.currentIndex() == 4)

    def _set_variant(self, widget, variant: str, icon_name: str) -> None:
        widget.setProperty("variant", variant)
        widget.style().unpolish(widget)
        widget.style().polish(widget)
        color = self._theme.on_accent if variant == "primary" else self._theme.text
        widget.setIcon(icon(icon_name, color, 32))
        widget.setIconSize(QSize(16, 16))

    def _enter_parse(self) -> None:
        self.busy = "parse"
        self.parse_btn.setEnabled(False)
        self.parse_btn.setText("解析中…")
        self.url_edit.setEnabled(False)
        self.settings_card.setEnabled(False)
        self.parts_list.setEnabled(False)
        self.start_btn.setEnabled(False)

    def _enter_download(self) -> None:
        self.busy = "download"
        self.parse_btn.setEnabled(False)
        self.url_edit.setEnabled(False)
        self.settings_card.setEnabled(False)
        self.parts_list.setEnabled(False)
        self.start_btn.setEnabled(True)
        self.start_btn.setText("停止")
        self._set_variant(self.start_btn, "danger", "stop")

    def _leave_busy(self) -> None:
        self.busy = None
        self.parse_btn.setEnabled(True)
        self.parse_btn.setText("解析")
        self.url_edit.setEnabled(True)
        self.settings_card.setEnabled(True)
        self.parts_list.setEnabled(True)
        self.start_btn.setText("开始下载")
        self._set_variant(self.start_btn, "primary", "play")
        self.start_btn.setEnabled(bool(self._selected_items()))

    # ------------------------------------------------------------------ actions
    def _paste(self) -> None:
        text = QApplication.clipboard().text().strip()
        if text:
            self.url_edit.setText(text)
        else:
            self.ctx.notify("剪贴板里没有文本")

    def _parse(self) -> None:
        if self.busy:
            return
        try:
            url = normalize_bilibili_url(self.url_edit.text())
            cookie_options = self._cookie_options()
        except ValueError as exc:
            QMessageBox.warning(self.page, "链接不可用", str(exc))
            return
        self.url_edit.setText(url)
        self._enter_parse()
        self.parsed = None
        self.parsed_url = ""
        self.info_title.setText("正在解析…")
        self.info_meta.setText(url)
        self.info_desc.setText("")
        self.parts_box.hide()
        self.progress.setValue(0)
        self.stage_label.setText("正在读取视频信息…")
        self.log.clear_log()
        self.log.append_line(f"解析：{url}")
        self.ctx.settings.set("bili.last_url", url)

        bridge = self._bridge
        alive = lambda: self._alive

        def work() -> None:
            options = {
                "quiet": True,
                "no_warnings": True,
                "skip_download": True,
                "noplaylist": False,
                "extract_flat": False,
                "logger": YtdlpLogger(lambda message: bridge.log.emit(message) if alive() else None),
                "socket_timeout": 20,
                "retries": 2,
            }
            options.update(cookie_options)
            try:
                with YoutubeDL(options) as ydl:
                    info = ydl.extract_info(url, download=False)
                data = compact_info(info or {}, url)
            except Exception as exc:
                if alive():
                    bridge.parse_error.emit(clean_message(exc))
            else:
                if alive():
                    bridge.parse_done.emit(data)

        self._thread = threading.Thread(target=work, daemon=True)
        self._thread.start()

    def _on_parse_done(self, data: dict) -> None:
        self.parsed = data
        self.parsed_url = data.get("url", "")
        self._leave_busy()
        self.info_title.setText(data.get("title") or "未命名视频")
        meta = []
        if data.get("uploader"):
            meta.append(data["uploader"])
        if data.get("duration"):
            meta.append(fmt_duration(data["duration"]))
        if data.get("id"):
            meta.append(data["id"])
        if data.get("is_playlist"):
            meta.append(f"{len(data.get('entries') or [])} 个分P / 条目")
        self.info_meta.setText("  ·  ".join(meta) if meta else "未读取到作者信息")
        description = " ".join(str(data.get("description") or "").split())
        self.info_desc.setText(description[:260] + ("…" if len(description) > 260 else ""))
        self.log.append_line(f"解析完成：{data.get('title', '')}")

        entries = data.get("entries") or []
        self.parts_list.blockSignals(True)
        self.parts_list.clear()
        if entries:
            for index, entry in enumerate(entries, 1):
                part_title = str(entry.get("title", ""))
                if len(part_title) > 64:
                    part_title = part_title[:63] + "…"
                row = QListWidgetItem(
                    f"{index:02d}. {part_title}    {fmt_duration(entry.get('duration'))}"
                )
                row.setFlags(row.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                row.setCheckState(Qt.CheckState.Checked)
                row.setData(Qt.ItemDataRole.UserRole, entry)
                row.setToolTip(entry.get("url", ""))
                self.parts_list.addItem(row)
            self.parts_box.show()
        else:
            self.parts_box.hide()
        self.parts_list.blockSignals(False)
        self._update_parts_hint()
        self.progress.setValue(0)
        self.stage_label.setText("解析完成，可以开始下载")
        self.start_btn.setEnabled(bool(self._selected_items()))

    def _on_parse_error(self, message: str) -> None:
        self._leave_busy()
        self.info_title.setText("解析失败")
        self.info_meta.setText(message)
        self.stage_label.setText("解析失败")
        self.log.append_line(f"错误：{message}")
        QMessageBox.warning(self.page, "解析失败", message)

    def _start_or_stop(self) -> None:
        if self.busy == "download":
            self.cancel_event.set()
            self.stage_label.setText("正在停止…")
            self.start_btn.setEnabled(False)
            return
        self._start_download()

    def _start_download(self) -> None:
        if not self.parsed:
            QMessageBox.information(self.page, "尚未解析", "请先点击「解析」。")
            return
        try:
            current_url = normalize_bilibili_url(self.url_edit.text())
            cookie_options = self._cookie_options()
        except ValueError as exc:
            QMessageBox.warning(self.page, "参数不可用", str(exc))
            return
        if current_url != self.parsed_url:
            QMessageBox.warning(self.page, "链接已改变", "链接已更改，请重新点击「解析」。")
            return
        items = self._selected_items()
        if not items:
            QMessageBox.warning(self.page, "未选择条目", "请至少勾选一个分P / 条目。")
            return
        output = self.out_picker.path()
        if not output:
            QMessageBox.warning(self.page, "缺少输出目录", "请选择保存目录。")
            return
        try:
            Path(output).mkdir(parents=True, exist_ok=True)
        except Exception as exc:
            QMessageBox.warning(self.page, "输出目录不可用", str(exc))
            return

        quality = str(self.quality_combo.currentData())
        audio_only = quality == "bestaudio/best"
        container = self.container_combo.currentText().lower()
        subtitles = self.subtitles_box.isChecked()
        cover = self.cover_box.isChecked()
        self._save_settings()
        self.cancel_event = threading.Event()
        self.last_dir = output
        self._enter_download()
        self.progress.setValue(0)
        self.stage_label.setText(f"准备下载 {len(items)} 个条目…")
        self.result_label.setText("")
        self.log.append_line(
            f"开始下载 {len(items)} 个条目  ·  清晰度：{self.quality_combo.currentText()}"
            + (f"  ·  容器：{container.upper()}" if not audio_only else "")
        )

        bridge = self._bridge
        alive = lambda: self._alive
        cancel_event = self.cancel_event

        def work() -> None:
            total = len(items)
            completed = 0
            for index, item in enumerate(items):
                if cancel_event.is_set():
                    if alive():
                        bridge.download_cancelled.emit()
                    return
                title = str(item.get("title") or f"条目 {index + 1}")
                if alive():
                    bridge.log.emit(f"[{index + 1}/{total}] 开始：{title}")
                if alive():
                    bridge.progress.emit(
                        int(index / total * 100), f"第 {index + 1}/{total} 个 · {title[:36]}"
                    )
                last_update = {"time": 0.0}

                def progress_hook(data, idx=index, item_title=title):
                    if cancel_event.is_set():
                        raise DownloadCancelled()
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
                            percent = min(
                                99.0,
                                (data.get("fragment_index") or 0)
                                / max(1, data.get("fragment_count") or 1)
                                * 100,
                            )
                        overall = int((idx + percent / 100.0) / max(1, total) * 100)
                        now = time.monotonic()
                        if now - last_update["time"] < 0.18 and percent < 99.9:
                            return
                        last_update["time"] = now
                        parts = [f"第 {idx + 1}/{total} 个", item_title[:30], f"{percent:.0f}%"]
                        speed = fmt_speed(data.get("speed"))
                        if speed:
                            parts.append(speed)
                        eta = data.get("eta")
                        if eta is not None:
                            parts.append(f"剩余 {fmt_duration(eta)}")
                        if alive():
                            bridge.progress.emit(overall, " · ".join(parts))
                    elif status == "finished":
                        if alive():
                            bridge.progress.emit(
                                int((idx + 1) / max(1, total) * 100),
                                f"第 {idx + 1}/{total} 个 · 下载完成，准备合并/转码…",
                            )

                def postprocessor_hook(data, idx=index, item_title=title):
                    if cancel_event.is_set():
                        raise DownloadCancelled()
                    status = data.get("status")
                    name = data.get("postprocessor") or "后处理"
                    if status == "started" and alive():
                        bridge.progress.emit(
                            int((idx + 0.99) / max(1, total) * 100),
                            f"第 {idx + 1}/{total} 个 · {name} 处理中…",
                        )

                options = {
                    "quiet": True,
                    "no_warnings": True,
                    "noprogress": True,
                    "noplaylist": True,
                    "format": quality,
                    "outtmpl": str(Path(output) / "%(title).120s [%(id)s].%(ext)s"),
                    "windowsfilenames": True,
                    "trim_file_name": 140,
                    "retries": 5,
                    "fragment_retries": 5,
                    "socket_timeout": 20,
                    "concurrent_fragment_downloads": 4,
                    "logger": YtdlpLogger(
                        lambda message: bridge.log.emit(message) if alive() else None
                    ),
                    "progress_hooks": [progress_hook],
                    "postprocessor_hooks": [postprocessor_hook],
                }
                if container and not audio_only:
                    options["merge_output_format"] = container
                ffmpeg = ffmpeg_path()
                if ffmpeg:
                    options["ffmpeg_location"] = ffmpeg
                if subtitles:
                    options.update(
                        {
                            "writesubtitles": True,
                            "writeautomaticsub": True,
                            "subtitleslangs": ["zh-Hans", "zh-CN", "zh-Hant", "zh-TW", "ai-zh"],
                            "convertsubtitles": "srt",
                        }
                    )
                if cover:
                    options["writethumbnail"] = True
                options.update(cookie_options)
                try:
                    with YoutubeDL(options) as ydl:
                        ydl.download([str(item.get("url") or current_url)])
                except DownloadCancelled:
                    if alive():
                        bridge.download_cancelled.emit()
                    return
                except DownloadError as exc:
                    if cancel_event.is_set():
                        if alive():
                            bridge.download_cancelled.emit()
                    elif alive():
                        bridge.download_error.emit(f"第 {index + 1} 个《{title}》失败：{clean_message(exc)}")
                    return
                except Exception as exc:
                    if cancel_event.is_set():
                        if alive():
                            bridge.download_cancelled.emit()
                    elif alive():
                        bridge.download_error.emit(f"第 {index + 1} 个《{title}》失败：{clean_message(exc)}")
                    return
                completed += 1
                if alive():
                    bridge.log.emit(f"[{index + 1}/{total}] 完成：{title}")
            if alive():
                bridge.download_done.emit(
                    {"count": completed, "url": current_url, "dir": output, "items": total}
                )

        self._thread = threading.Thread(target=work, daemon=True)
        self._thread.start()

    def _on_progress(self, value: int, text: str) -> None:
        self.progress.setValue(max(0, min(100, value)))
        self.stage_label.setText(text)

    def _on_download_done(self, result: dict) -> None:
        self._leave_busy()
        self.progress.setValue(100)
        self.stage_label.setText(f"完成 {result.get('count', 0)} / {result.get('items', 0)} 个条目")
        self.result_label.setText(f"保存目录：{result.get('dir', self.last_dir)}")
        self.log.append_line(f"全部完成：{result.get('count', 0)} 个条目")
        self.open_btn.setEnabled(True)

    def _on_download_error(self, message: str) -> None:
        self._leave_busy()
        self.stage_label.setText("下载失败")
        self.log.append_line(f"错误：{message}")
        QMessageBox.warning(self.page, "下载失败", message)

    def _on_download_cancelled(self) -> None:
        self._leave_busy()
        self.stage_label.setText("已停止，已完成的文件会保留")
        self.log.append_line("任务已停止，已下载/已完成的文件会保留。")

    def _append_log(self, message: str) -> None:
        if self._alive:
            self.log.append_line(message)

    # ------------------------------------------------------------------ theme
    def apply_theme(self, theme: Theme) -> None:
        self._theme = theme
        if getattr(self, "page", None) is None:
            return
        self.page.setPalette(theme.palette())
        self.page.setStyleSheet(theme.qss(scope=f"PluginPage_{self.manifest.id}"))
        for card in (self.source_card, self.info_card, self.settings_card, self.task_card, self.log_card):
            card.apply_theme(theme)
        self.paste_btn.setIcon(icon("file", theme.text, 32))
        self.parse_btn.setIcon(icon("refresh", theme.on_accent, 32))
        for widget in (self.paste_btn, self.parse_btn):
            widget.setIconSize(QSize(16, 16))
        self.open_btn.setIcon(icon("folder", theme.text, 32))
        self.open_btn.setIconSize(QSize(16, 16))
        if self.busy == "download":
            self._set_variant(self.start_btn, "danger", "stop")
        else:
            self._set_variant(self.start_btn, "primary", "play")

    def _save_settings(self) -> None:
        settings = self.ctx.settings
        settings.set("bili.last_url", self.url_edit.text().strip(), save=False)
        settings.set("bili.output_dir", self.out_picker.path(), save=False)
        settings.set("bili.quality", self.quality_combo.currentIndex(), save=False)
        settings.set("bili.container", self.container_combo.currentIndex(), save=False)
        settings.set("bili.cookie", self.cookie_combo.currentIndex(), save=False)
        settings.set("bili.cookie_file", self.cookie_picker.path(), save=False)
        settings.set("bili.subtitles", self.subtitles_box.isChecked(), save=False)
        settings.set("bili.cover", self.cover_box.isChecked(), save=True)

    def shutdown(self) -> None:
        self._alive = False
        self.cancel_event.set()
        try:
            self._save_settings()
        except Exception:
            pass
