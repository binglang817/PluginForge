from __future__ import annotations

import threading
from pathlib import Path
from typing import Any

from PySide6.QtCore import QObject, QSize, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QDoubleSpinBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QProgressBar,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from pluginforge.icons import icon
from pluginforge.plugin_api import PluginBase, open_path
from pluginforge.theme import Theme
from pluginforge.ui_kit import Card, LogView, PathPicker, button, label

from novel_v2_dl import (
    DEFAULT_FONT_SIZE,
    SITE_NAMES,
    DownloadError,
    DownloadOptions,
    Reporter,
    _group_by_volume,
    download_novel,
    parse_novel,
    remember_output_dir,
)


class Bridge(QObject):
    log = Signal(str)
    progress = Signal(int, int, str)
    parsed = Signal(object)
    parse_failed = Signal(str)
    downloaded = Signal(object)
    download_failed = Signal(str)


class Plugin(PluginBase):
    def __init__(self, context) -> None:
        super().__init__(context)
        self.book: Any = None
        self.parsed_url = ""
        self.volume_groups: list[tuple[str, list[Any]]] = []
        self.busy = False
        self._alive = True
        self._theme = context.theme
        self._thread: threading.Thread | None = None
        self._bridge = Bridge()
        self._bridge.log.connect(self._append_log)
        self._bridge.progress.connect(self._on_progress)
        self._bridge.parsed.connect(self._on_parsed)
        self._bridge.parse_failed.connect(self._on_parse_failed)
        self._bridge.downloaded.connect(self._on_downloaded)
        self._bridge.download_failed.connect(self._on_download_failed)
        self._build()

    def create_widget(self):
        return self.page

    # ------------------------------------------------------------------ build
    def _build(self) -> None:
        self.page, body, layout = self.make_page()
        theme = self._theme

        source = Card("书籍来源", "支持书籍页 / 目录页 / 章节页链接", "book")
        self.source_card = source
        layout.addWidget(source)
        url_row = QHBoxLayout()
        url_row.setSpacing(8)
        self.url_edit = QLineEdit()
        self.url_edit.setPlaceholderText("https://www.wenku8.com/book/1.htm  或  https://www.linovelib.com/novel/2334.html")
        self.url_edit.setText(str(self.ctx.settings.get("novel.last_url", "")))
        self.url_edit.returnPressed.connect(self._parse)
        self.parse_btn = button("解析目录", theme, "primary", "refresh")
        self.parse_btn.clicked.connect(self._parse)
        url_row.addWidget(self.url_edit, 1)
        url_row.addWidget(self.parse_btn)
        source.add(url_row)
        source.add(
            label(
                "wenku8.com / wenku8.cc / wenku8.net    ·    linovelib.com / bilinovel.com    ·    "
                "linovelib 默认使用本机 Edge/Chrome 渲染，段落顺序更可靠。",
                "caption",
            )
        )

        columns = QHBoxLayout()
        columns.setSpacing(15)
        layout.addLayout(columns, 1)

        left = QVBoxLayout()
        left.setSpacing(15)
        columns.addLayout(left, 3)

        self.info_card = Card("书籍信息", "解析后显示书名、作者与目录概况", "book")
        left.addWidget(self.info_card)
        self.info_title = label("尚未解析", "h2")
        self.info_meta = label("粘贴链接后点击「解析目录」。", "muted")
        self.info_meta.setWordWrap(True)
        self.info_desc = label("", "caption")
        self.info_desc.setWordWrap(True)
        self.info_desc.setMaximumHeight(50)
        self.info_card.add(self.info_title)
        self.info_card.add(self.info_meta)
        self.info_card.add(self.info_desc)

        self.volumes_card = Card("分卷选择", "每个勾选的卷会生成一个 DOCX 文件", "file")
        left.addWidget(self.volumes_card, 1)
        self.volume_list = QListWidget()
        self.volume_list.setMinimumHeight(180)
        self.volume_list.itemChanged.connect(self._update_volume_hint)
        self.volumes_card.add(self.volume_list)
        volume_actions = QHBoxLayout()
        volume_actions.setSpacing(8)
        select_all = button("全选", theme, "ghost")
        select_all.clicked.connect(lambda: self._set_all_volumes(True))
        select_none = button("全不选", theme, "ghost")
        select_none.clicked.connect(lambda: self._set_all_volumes(False))
        self.volume_hint = label("尚未解析", "caption")
        volume_actions.addWidget(select_all)
        volume_actions.addWidget(select_none)
        volume_actions.addStretch(1)
        volume_actions.addWidget(self.volume_hint)
        self.volumes_card.add(volume_actions)

        self.output_card = Card("输出设置", "只使用 Python 标准库生成 DOCX", "settings")
        left.addWidget(self.output_card)
        self.out_picker = PathPicker(theme, "dir", "选择保存文件夹")
        self.out_picker.set_path(
            str(
                self.ctx.settings.get(
                    "novel.output_dir", str(Path.home() / "Downloads" / "轻小说")
                )
            )
        )
        self.output_card.add(label("保存目录", "h3"))
        self.output_card.add(self.out_picker)
        options_row = QHBoxLayout()
        options_row.setSpacing(14)
        font_col = QVBoxLayout()
        font_col.setSpacing(5)
        font_col.addWidget(label("全文字号", "h3"))
        self.font_spin = QDoubleSpinBox()
        self.font_spin.setRange(6, 72)
        self.font_spin.setDecimals(1)
        self.font_spin.setSingleStep(0.5)
        self.font_spin.setSuffix(" pt")
        self.font_spin.setValue(float(self.ctx.settings.get("novel.font_size", DEFAULT_FONT_SIZE)))
        font_col.addWidget(self.font_spin)
        options_row.addLayout(font_col, 1)
        worker_col = QVBoxLayout()
        worker_col.setSpacing(5)
        worker_col.addWidget(label("并发章节", "h3"))
        self.workers_spin = QSpinBox()
        self.workers_spin.setRange(1, 8)
        self.workers_spin.setValue(int(self.ctx.settings.get("novel.workers", 3)))
        worker_col.addWidget(self.workers_spin)
        options_row.addLayout(worker_col, 1)
        self.output_card.add(options_row)
        self.browser_box = QCheckBox("使用 Edge / Chrome 渲染 linovelib（推荐）")
        self.browser_box.setChecked(bool(self.ctx.settings.get("novel.browser", True)))
        self.output_card.add(self.browser_box)

        right = QVBoxLayout()
        right.setSpacing(15)
        columns.addLayout(right, 2)

        self.task_card = Card("下载任务", "解析完成后即可开始生成", "play")
        right.addWidget(self.task_card)
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setTextVisible(False)
        self.task_card.add(self.progress)
        self.stage_label = label("等待解析", "muted")
        self.stage_label.setWordWrap(True)
        self.task_card.add(self.stage_label)
        task_actions = QHBoxLayout()
        task_actions.setSpacing(8)
        self.start_btn = button("开始生成", theme, "primary", "play")
        self.start_btn.setEnabled(False)
        self.start_btn.clicked.connect(self._start)
        task_actions.addWidget(self.start_btn, 1)
        self.open_btn = button("打开目录", theme, "secondary", "folder")
        self.open_btn.clicked.connect(lambda: open_path(self.out_picker.path()))
        task_actions.addWidget(self.open_btn)
        self.task_card.add(task_actions)
        self.task_card.add(
            label("每卷生成一个文件；中途失败不会删除此前已完成的卷。", "caption")
        )

        self.log_card = Card("日志", "解析与下载过程", "file")
        right.addWidget(self.log_card, 1)
        self.log = LogView(min_height=280)
        self.log_card.add(self.log)

    # ---------------------------------------------------------------- parse
    def _options(self) -> DownloadOptions:
        return DownloadOptions(
            output_dir=Path(self.out_picker.path() or Path.home() / "Downloads" / "轻小说"),
            images=True,
            font_size=float(self.font_spin.value()),
            workers=int(self.workers_spin.value()),
            browser=self.browser_box.isChecked(),
            timeout=25.0,
            delay=0.3,
        )

    def _parse(self) -> None:
        if self.busy:
            return
        url = self.url_edit.text().strip()
        if not url:
            QMessageBox.information(self.page, "缺少链接", "请先粘贴书籍链接。")
            return
        self._save_settings()
        self.busy = True
        self.parse_btn.setEnabled(False)
        self.parse_btn.setText("解析中…")
        self.start_btn.setEnabled(False)
        self.progress.setValue(0)
        self.stage_label.setText("正在获取书籍信息…")
        self.log.append_line(f"解析：{url}")
        options = self._options()
        bridge = self._bridge

        def work() -> None:
            reporter = Reporter(
                log_callback=lambda text: bridge.log.emit(str(text)) if self._alive else None,
                progress_callback=lambda done, total, text: bridge.progress.emit(done, total, text)
                if self._alive
                else None,
            )
            try:
                book = parse_novel(url, options, reporter)
            except DownloadError as exc:
                bridge.parse_failed.emit(str(exc))
            except Exception as exc:
                bridge.parse_failed.emit(f"未预期的错误：{exc}")
            else:
                if self._alive:
                    bridge.parsed.emit(book)

        self._thread = threading.Thread(target=work, daemon=True)
        self._thread.start()

    def _on_parsed(self, book: Any) -> None:
        self.busy = False
        self.book = book
        self.parsed_url = self.url_edit.text().strip()
        self._populate_volumes()
        self.parse_btn.setEnabled(True)
        self.parse_btn.setText("解析目录")
        self.progress.setValue(100)
        self.stage_label.setText("解析完成，请选择分卷后开始生成")
        self.log.append_line(f"解析完成：《{book.title}》 {len(self.volume_groups)} 卷")

    def _on_parse_failed(self, message: str) -> None:
        self.busy = False
        self.parse_btn.setEnabled(True)
        self.parse_btn.setText("解析目录")
        self.stage_label.setText("解析失败")
        self.log.append_line(f"错误：{message}")
        QMessageBox.warning(self.page, "解析失败", message)

    def _populate_volumes(self) -> None:
        book = self.book
        self.volume_groups = _group_by_volume(book.chapters)
        self.volume_list.blockSignals(True)
        self.volume_list.clear()
        for index, (volume, chapters) in enumerate(self.volume_groups):
            item = QListWidgetItem(f"{volume}    ·    {len(chapters)} 章")
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked)
            item.setData(Qt.ItemDataRole.UserRole, index)
            self.volume_list.addItem(item)
        self.volume_list.blockSignals(False)
        self.info_title.setText(f"《{book.title}》")
        self.info_meta.setText(
            f"{book.author or '作者未知'}    ·    {SITE_NAMES.get(book.site, book.site)}"
            f"    ·    {len(self.volume_groups)} 卷 / {len(book.chapters)} 章"
        )
        description = " ".join(str(book.description or "").split())
        self.info_desc.setText(description[:180] + ("…" if len(description) > 180 else ""))
        self._update_volume_hint()
        self.start_btn.setEnabled(bool(self.volume_groups))

    def _update_volume_hint(self, *_args) -> None:
        selected = 0
        chapters = 0
        for index in range(self.volume_list.count()):
            item = self.volume_list.item(index)
            if item.checkState() == Qt.CheckState.Checked:
                selected += 1
                idx = item.data(Qt.ItemDataRole.UserRole)
                if 0 <= idx < len(self.volume_groups):
                    chapters += len(self.volume_groups[idx][1])
        self.volume_hint.setText(f"已选 {selected} 卷 · {chapters} 章")
        if not self.busy and self.book is not None:
            self.start_btn.setEnabled(selected > 0)

    def _set_all_volumes(self, checked: bool) -> None:
        self.volume_list.blockSignals(True)
        for index in range(self.volume_list.count()):
            self.volume_list.item(index).setCheckState(
                Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
            )
        self.volume_list.blockSignals(False)
        self._update_volume_hint()

    # ---------------------------------------------------------------- download
    def _start(self) -> None:
        if self.busy:
            return
        if self.book is None:
            QMessageBox.information(self.page, "尚未解析", "请先点击「解析目录」。")
            return
        url = self.url_edit.text().strip()
        if url != self.parsed_url:
            QMessageBox.warning(self.page, "链接已改变", "链接已更改，请重新解析目录。")
            return
        indices = [
            self.volume_list.item(i).data(Qt.ItemDataRole.UserRole)
            for i in range(self.volume_list.count())
            if self.volume_list.item(i).checkState() == Qt.CheckState.Checked
        ]
        if not indices:
            QMessageBox.warning(self.page, "未选择分卷", "请至少勾选一卷。")
            return
        try:
            options = self._options()
            options.volume_indices = indices
            options.output_dir.mkdir(parents=True, exist_ok=True)
        except Exception as exc:
            QMessageBox.warning(self.page, "输出目录不可用", str(exc))
            return
        self._save_settings()
        remember_output_dir(str(options.output_dir))
        self.busy = True
        self.parse_btn.setEnabled(False)
        self.start_btn.setEnabled(False)
        self.start_btn.setText("下载中…")
        self.progress.setValue(0)
        self.stage_label.setText(f"准备下载 {len(indices)} 卷…")
        self.log.append_line(f"开始生成 {len(indices)} 卷，字号 {options.font_size:g}pt")
        bridge = self._bridge

        def work() -> None:
            reporter = Reporter(
                log_callback=lambda text: bridge.log.emit(str(text)) if self._alive else None,
                progress_callback=lambda done, total, text: bridge.progress.emit(done, total, text)
                if self._alive
                else None,
            )
            try:
                result = download_novel(
                    url, options, reporter, prepared_book=self.book
                )
            except DownloadError as exc:
                bridge.download_failed.emit(str(exc))
            except Exception as exc:
                bridge.download_failed.emit(f"未预期的错误：{exc}")
            else:
                if self._alive:
                    bridge.downloaded.emit(result)

        self._thread = threading.Thread(target=work, daemon=True)
        self._thread.start()

    def _on_progress(self, done: int, total: int, text: str) -> None:
        if total:
            self.progress.setValue(max(0, min(100, int(done / total * 100))))
        if text:
            self.stage_label.setText(text)

    def _on_downloaded(self, result: Any) -> None:
        self.busy = False
        self.parse_btn.setEnabled(True)
        self.start_btn.setEnabled(True)
        self.start_btn.setText("开始生成")
        self.progress.setValue(100)
        self.stage_label.setText(
            f"完成 · {len(result.volumes)} 卷 · {result.chapter_count} 章 · "
            f"{result.image_count} 张插图"
        )
        self.log.append_line(
            f"全部完成：{len(result.paths)} 个 DOCX，耗时 {result.elapsed:.1f} 秒"
        )
        for path in result.paths:
            self.log.append_line(f"已保存：{path}")
        self.open_btn.setEnabled(True)
        QMessageBox.information(
            self.page,
            "生成完成",
            f"《{result.book.title}》已生成 {len(result.paths)} 个 DOCX。\n\n"
            f"{result.chapter_count} 章 · {result.image_count} 张插图\n"
            f"保存位置：{Path(result.paths[0]).parent if result.paths else self.out_picker.path()}",
        )

    def _on_download_failed(self, message: str) -> None:
        self.busy = False
        self.parse_btn.setEnabled(True)
        self.start_btn.setEnabled(True)
        self.start_btn.setText("开始生成")
        self.stage_label.setText("生成失败")
        self.log.append_line(f"错误：{message}")
        QMessageBox.warning(self.page, "生成失败", message)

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
        for card in (
            self.source_card,
            self.info_card,
            self.volumes_card,
            self.output_card,
            self.task_card,
            self.log_card,
        ):
            card.apply_theme(theme)
        for btn, name in (
            (self.parse_btn, "refresh"),
            (self.start_btn, "play"),
            (self.open_btn, "folder"),
        ):
            color = theme.on_accent if btn.property("variant") == "primary" else theme.text
            btn.setIcon(icon(name, color, 32))
            btn.setIconSize(QSize(16, 16))

    def _save_settings(self) -> None:
        settings = self.ctx.settings
        settings.set("novel.last_url", self.url_edit.text().strip(), save=False)
        settings.set("novel.output_dir", self.out_picker.path(), save=False)
        settings.set("novel.font_size", float(self.font_spin.value()), save=False)
        settings.set("novel.workers", int(self.workers_spin.value()), save=False)
        settings.set("novel.browser", self.browser_box.isChecked(), save=True)

    def shutdown(self) -> None:
        self._alive = False
        self._save_settings()
