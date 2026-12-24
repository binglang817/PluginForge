from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QObject, QSize, Qt, QThread, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QProgressBar,
    QVBoxLayout,
    QWidget,
)

from pluginforge.icons import icon
from pluginforge.plugin_api import PluginBase, human_size, open_path
from pluginforge.theme import Theme
from pluginforge.ui_kit import Card, DropZone, LogView, PathPicker, button, label

from ncm_core import NcmError, convert_one

NAMING = {
    0: ("{artist} - {title}", "歌手 - 歌名"),
    1: ("{title} - {artist}", "歌名 - 歌手"),
    2: ("{title}", "仅歌名"),
}


class ConvertWorker(QObject):
    progress = Signal(int, str)
    log = Signal(str)
    item_status = Signal(int, str, str)
    finished = Signal(int, int, str)
    failed = Signal(str)

    def __init__(self, paths: list[str], output_dir: str, naming: str, lyrics: bool) -> None:
        super().__init__()
        self.paths = paths
        self.output_dir = output_dir
        self.naming = naming
        self.lyrics = lyrics
        self.stopped = False

    def stop(self) -> None:
        self.stopped = True

    def run(self) -> None:
        ok = 0
        failed = 0
        last_output = ""
        total = max(1, len(self.paths))
        for index, path in enumerate(self.paths):
            if self.stopped:
                break
            name = Path(path).name
            self.item_status.emit(index, "working", "转换中…")
            self.progress.emit(int(index / total * 100), f"正在处理 {index + 1}/{len(self.paths)} · {name}")
            self.log.emit(f"开始：{name}")
            try:
                result = convert_one(
                    path,
                    self.output_dir,
                    naming=self.naming,
                    embed_lyrics=self.lyrics,
                    progress=lambda text, i=index, n=name: self.log.emit(f"  · {n} {text}"),
                )
            except NcmError as exc:
                failed += 1
                self.item_status.emit(index, "error", str(exc))
                self.log.emit(f"失败：{name} — {exc}")
            except Exception as exc:
                failed += 1
                self.item_status.emit(index, "error", f"未预期错误：{exc}")
                self.log.emit(f"失败：{name} — 未预期错误：{exc}")
            else:
                ok += 1
                last_output = result["output"]
                tags = []
                if result["cover"]:
                    tags.append("封面")
                if result["lyrics"]:
                    tags.append("歌词")
                suffix = f"（{'/'.join(tags)}）" if tags else ""
                self.item_status.emit(index, "done", "完成")
                self.log.emit(f"完成：{Path(result['output']).name}{suffix}")
            self.progress.emit(int((index + 1) / total * 100), f"已处理 {index + 1}/{len(self.paths)}")
        message = f"已停止，完成 {ok} 个" if self.stopped else f"完成 {ok} 个，失败 {failed} 个"
        self.finished.emit(ok, failed, last_output if not self.stopped else "")


class Plugin(PluginBase):
    def __init__(self, context) -> None:
        super().__init__(context)
        self.files: list[str] = []
        self.thread: QThread | None = None
        self.worker: ConvertWorker | None = None
        self._theme = context.theme
        self.output = self.ctx.settings.get("ncm.output_dir", str(Path.home() / "Music" / "NCM转换"))
        self._build()

    def create_widget(self):
        return self.page

    # ------------------------------------------------------------------ build
    def _build(self) -> None:
        self.page, body, layout = self.make_page()
        theme = self._theme

        self.drop = DropZone(
            theme,
            "把 .ncm 文件拖到这里",
            "也可以点击选择文件，支持一次添加多个 · 文件只在本机处理",
            {".ncm"},
            "disc",
            132,
        )
        self.drop.clicked.connect(self._pick_files)
        self.drop.filesDropped.connect(self._add_files)
        layout.addWidget(self.drop)

        columns = QHBoxLayout()
        columns.setSpacing(15)
        layout.addLayout(columns, 1)

        left = QVBoxLayout()
        left.setSpacing(15)
        self.files_card = Card("待转换文件", "列表为空时可以从上方拖入文件", "file")
        left.addWidget(self.files_card, 1)
        self.file_list = QListWidget()
        self.file_list.setMinimumHeight(150)
        self.files_card.add(self.file_list)
        file_actions = QHBoxLayout()
        file_actions.setSpacing(8)
        add_btn = button("添加文件", theme, "secondary", "plus")
        add_btn.clicked.connect(self._pick_files)
        remove_btn = button("移除选中", theme, "ghost", "close")
        remove_btn.clicked.connect(self._remove_selected)
        clear_btn = button("清空", theme, "ghost", "trash")
        clear_btn.clicked.connect(self._clear_files)
        self.file_hint = label("0 个文件", "caption")
        file_actions.addWidget(add_btn)
        file_actions.addWidget(remove_btn)
        file_actions.addWidget(clear_btn)
        file_actions.addStretch(1)
        file_actions.addWidget(self.file_hint)
        self.files_card.add(file_actions)
        columns.addLayout(left, 3)

        right = QVBoxLayout()
        right.setSpacing(15)
        self.settings_card = Card("输出设置", "解密后保留原始音频格式", "settings")
        right.addWidget(self.settings_card)

        self.out_picker = PathPicker(theme, "dir", "选择输出文件夹")
        self.out_picker.set_path(self.output)
        self.settings_card.add(label("输出目录", "h3"))
        self.settings_card.add(self.out_picker)
        self.settings_card.add(label("文件命名", "h3"))
        self.naming_combo = QComboBox()
        for _, text in NAMING.values():
            self.naming_combo.addItem(text)
        saved_naming = int(self.ctx.settings.get("ncm.naming", 0) or 0)
        self.naming_combo.setCurrentIndex(max(0, min(2, saved_naming)))
        self.settings_card.add(self.naming_combo)
        self.lyrics_box = QCheckBox("自动嵌入同名 .lrc 歌词")
        self.lyrics_box.setChecked(bool(self.ctx.settings.get("ncm.lyrics", True)))
        self.settings_card.add(self.lyrics_box)

        self.run_card = Card("转换", "解密 → 写标签 → 保存", "play")
        right.addWidget(self.run_card)
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setTextVisible(False)
        self.run_card.add(self.progress)
        self.stage_label = label("等待开始", "muted")
        self.stage_label.setWordWrap(True)
        self.run_card.add(self.stage_label)
        action_row = QHBoxLayout()
        action_row.setSpacing(8)
        self.start_btn = button("开始转换", theme, "primary", "play")
        self.start_btn.clicked.connect(self._start)
        action_row.addWidget(self.start_btn, 1)
        self.open_btn = button("打开输出", theme, "secondary", "folder")
        self.open_btn.clicked.connect(lambda: open_path(self.out_picker.path()))
        self.open_btn.setEnabled(False)
        action_row.addWidget(self.open_btn)
        self.run_card.add(action_row)
        columns.addLayout(right, 2)

        self.log_card = Card("日志", "处理过程中的提示与错误", "file")
        layout.addWidget(self.log_card)
        self.log = LogView(min_height=128)
        self.log_card.add(self.log)
        layout.addStretch(1)

        self._update_file_hint()

    # ------------------------------------------------------------------ files
    def _pick_files(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(
            self.page, "选择 NCM 文件", "", "网易云音乐 (*.ncm);;所有文件 (*.*)"
        )
        if files:
            self._add_files(files)

    def _add_files(self, files: list[str]) -> None:
        added = 0
        for file in files:
            path = str(Path(file))
            if not path.lower().endswith(".ncm"):
                continue
            if path in self.files:
                continue
            self.files.append(path)
            item = QListWidgetItem(
                f"{Path(path).name}    ·    {human_size(Path(path).stat().st_size)}"
            )
            item.setData(Qt.ItemDataRole.UserRole, path)
            item.setToolTip(path)
            self.file_list.addItem(item)
            added += 1
        if added:
            self.log.append_line(f"已添加 {added} 个文件")
        self._update_file_hint()

    def _remove_selected(self) -> None:
        for item in self.file_list.selectedItems():
            path = item.data(Qt.ItemDataRole.UserRole)
            if path in self.files:
                self.files.remove(path)
            self.file_list.takeItem(self.file_list.row(item))
        self._update_file_hint()

    def _clear_files(self) -> None:
        self.files.clear()
        self.file_list.clear()
        self._update_file_hint()

    def _update_file_hint(self) -> None:
        total = 0
        for path in self.files:
            try:
                total += Path(path).stat().st_size
            except Exception:
                pass
        self.file_hint.setText(f"{len(self.files)} 个文件  ·  {human_size(total)}")
        self.start_btn.setEnabled(bool(self.files) and self.thread is None)

    # ------------------------------------------------------------------ run
    def _start(self) -> None:
        if self.thread is not None:
            self._cancel()
            return
        if not self.files:
            QMessageBox.information(self.page, "还没有文件", "请先添加 .ncm 文件。")
            return
        output = self.out_picker.path()
        if not output:
            QMessageBox.warning(self.page, "缺少输出目录", "请选择输出目录。")
            return
        try:
            Path(output).mkdir(parents=True, exist_ok=True)
        except Exception as exc:
            QMessageBox.warning(self.page, "输出目录不可用", str(exc))
            return
        self._save_settings()
        self.progress.setValue(0)
        self.stage_label.setText("准备中…")
        self.start_btn.setText("停止")
        self.start_btn.setProperty("variant", "danger")
        self.start_btn.style().unpolish(self.start_btn)
        self.start_btn.style().polish(self.start_btn)
        self.open_btn.setEnabled(False)
        self.log.clear_log()
        self.log.append_line("开始转换")
        for index in range(self.file_list.count()):
            self._set_item_status(index, "", "")

        self.thread = QThread(self.page)
        self.worker = ConvertWorker(
            list(self.files),
            output,
            NAMING[self.naming_combo.currentIndex()][0],
            self.lyrics_box.isChecked(),
        )
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.progress.connect(self._on_progress)
        self.worker.log.connect(self.log.append_line)
        self.worker.item_status.connect(self._on_item_status)
        self.worker.finished.connect(self._on_finished)
        self.thread.start()

    def _cancel(self) -> None:
        if self.worker:
            self.worker.stop()
            self.stage_label.setText("正在停止…")
            self.start_btn.setEnabled(False)

    def _on_progress(self, percent: int, text: str) -> None:
        self.progress.setValue(max(0, min(100, percent)))
        self.stage_label.setText(text)

    def _on_item_status(self, index: int, status: str, detail: str) -> None:
        self._set_item_status(index, status, detail)

    def _set_item_status(self, index: int, status: str, detail: str) -> None:
        item = self.file_list.item(index)
        if item is None:
            return
        path = item.data(Qt.ItemDataRole.UserRole)
        marker = {"working": "●", "done": "✓", "error": "✕"}.get(status, "·")
        suffix = f"    {marker} {detail}" if status else ""
        item.setText(f"{Path(path).name}    ·    {human_size(Path(path).stat().st_size)}{suffix}")
        if status == "done":
            item.setForeground(QColor(self._theme.success))
        elif status == "error":
            item.setForeground(QColor(self._theme.danger))
        elif status == "working":
            item.setForeground(QColor(self._theme.accent_text))
        else:
            item.setForeground(QColor(self._theme.text))

    def _on_finished(self, ok: int, failed: int, last_output: str) -> None:
        if self.thread:
            self.thread.quit()
            self.thread.wait(2000)
            self.thread.deleteLater()
        self.thread = None
        self.worker = None
        self.start_btn.setText("开始转换")
        self.start_btn.setProperty("variant", "primary")
        self.start_btn.style().unpolish(self.start_btn)
        self.start_btn.style().polish(self.start_btn)
        self.start_btn.setEnabled(bool(self.files))
        self.progress.setValue(100 if failed == 0 else self.progress.value())
        self.stage_label.setText(f"完成 {ok} 个" + (f"，失败 {failed} 个" if failed else ""))
        self.open_btn.setEnabled(True)
        self.log.append_line(f"任务结束：成功 {ok}，失败 {failed}")
        self._update_file_hint()

    # ------------------------------------------------------------------ theme
    def apply_theme(self, theme: Theme) -> None:
        self._theme = theme
        if getattr(self, "page", None) is None:
            return
        self.page.setPalette(theme.palette())
        self.page.setStyleSheet(theme.qss(scope=f"PluginPage_{self.manifest.id}"))
        self.drop.apply_theme(theme)
        for btn, name, variant in (
            (self.start_btn, "play", "primary"),
            (self.open_btn, "folder", "secondary"),
        ):
            color = theme.on_accent if variant == "primary" else theme.text
            btn.setIcon(icon(name, color, 32))
            btn.setIconSize(QSize(16, 16))
        for item in range(self.file_list.count()):
            self._set_item_status(item, "", "")

    def _save_settings(self) -> None:
        self.ctx.settings.set("ncm.output_dir", self.out_picker.path(), save=False)
        self.ctx.settings.set("ncm.naming", self.naming_combo.currentIndex(), save=False)
        self.ctx.settings.set("ncm.lyrics", self.lyrics_box.isChecked(), save=True)

    def shutdown(self) -> None:
        self._save_settings()
        if self.worker:
            self.worker.stop()
        if self.thread:
            self.thread.quit()
            self.thread.wait(2500)
