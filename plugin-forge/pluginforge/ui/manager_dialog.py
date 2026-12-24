"""插件管理对话框：导入、启用/停用、移除、逐插件主题。"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..icons import icon
from ..plugin_api import open_path
from ..plugin_manager import PluginManager, PluginRecord
from ..settings import user_plugins_dir
from ..theme import Theme, theme_for
from ..ui_kit import Card, button, label


def pick_and_install(parent: QWidget, manager: PluginManager) -> bool:
    menu = QMenu(parent)
    act_file = menu.addAction("从文件导入（.zip / .py）")
    act_folder = menu.addAction("从文件夹导入")
    chosen = menu.exec(parent.cursor().pos())
    if chosen is None:
        return False
    try:
        if chosen is act_folder:
            folder = QFileDialog.getExistingDirectory(parent, "选择插件文件夹")
            if not folder:
                return False
            manifest = manager.install(Path(folder))
        else:
            file, _ = QFileDialog.getOpenFileName(
                parent,
                "选择插件包或单文件插件",
                "",
                "插件包 (*.zip *.py);;所有文件 (*.*)",
            )
            if not file:
                return False
            manifest = manager.install(Path(file))
    except Exception as exc:
        QMessageBox.warning(parent, "导入失败", str(exc))
        return False
    QMessageBox.information(
        parent,
        "插件已导入",
        f"《{manifest.name}》 {manifest.version} 已安装。\n关闭插件管理后即可使用。",
    )
    return True


class PluginManagerDialog(QDialog):
    themesChanged = Signal()
    structureChanged = Signal()

    def __init__(self, manager: PluginManager, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.manager = manager
        self.theme: Theme = manager.global_theme()
        self.setWindowTitle("插件管理")
        self.setMinimumSize(860, 590)
        self.resize(900, 640)
        self._current: PluginRecord | None = None
        self._build()
        self._populate()
        self.setStyleSheet(self.theme.qss())
        self._apply_icons()

    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(22, 20, 22, 18)
        root.setSpacing(14)

        head = QHBoxLayout()
        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        title_col.addWidget(label("插件管理", "h1"))
        title_col.addWidget(
            label("导入自己写的工具；所有插件固定使用原版 Zui 深色。", "muted")
        )
        head.addLayout(title_col, 1)
        self.import_btn = button("导入插件", self.theme, "primary", "plus")
        self.import_btn.clicked.connect(self._import)
        head.addWidget(self.import_btn)
        root.addLayout(head)

        content = QHBoxLayout()
        content.setSpacing(14)
        root.addLayout(content, 1)

        self.list = QListWidget()
        self.list.setFixedWidth(286)
        self.list.setSpacing(2)
        self.list.currentItemChanged.connect(self._selection_changed)
        content.addWidget(self.list)

        self.detail = Card("", "", "", margins=(20, 18, 20, 18))
        content.addWidget(self.detail, 1)

        self.name_label = label("", "h1")
        self.version_label = label("", "caption")
        self.desc_label = label("", "muted")
        self.desc_label.setWordWrap(True)
        self.desc_label.setMinimumHeight(38)
        self.detail.add(self.name_label)
        self.detail.add(self.version_label)
        self.detail.add(self.desc_label)

        meta = QFrame()
        meta.setProperty("card", "flat")
        meta_layout = QVBoxLayout(meta)
        meta_layout.setContentsMargins(12, 10, 12, 10)
        meta_layout.setSpacing(6)
        self.meta_id = label("", "caption")
        self.meta_path = label("", "caption")
        self.meta_path.setWordWrap(True)
        self.meta_source = label("", "caption")
        meta_layout.addWidget(self.meta_id)
        meta_layout.addWidget(self.meta_path)
        meta_layout.addWidget(self.meta_source)
        self.detail.add(meta)

        self.error_label = label("", "danger")
        self.error_label.setWordWrap(True)
        self.error_label.hide()
        self.detail.add(self.error_label)

        self.enable_box = QCheckBox("启用此插件（关闭窗口后生效）")
        self.enable_box.toggled.connect(self._toggle_enabled)
        self.detail.add(self.enable_box)

        theme_row = QHBoxLayout()
        theme_row.setSpacing(10)
        theme_text = QVBoxLayout()
        theme_text.setSpacing(1)
        theme_text.addWidget(label("主题", "h3"))
        theme_text.addWidget(label("原版 Zui 固定深色；所有插件使用同一套主题。", "caption"))
        theme_row.addLayout(theme_text, 1)
        self.theme_combo = QComboBox()
        self.theme_combo.addItems(["原版 Zui 深色"])
        self.theme_combo.setFixedWidth(164)
        self.theme_combo.setEnabled(False)
        theme_row.addWidget(self.theme_combo)
        self.detail.add(theme_row)

        self.detail.body.addStretch(1)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        self.open_btn = button("打开目录", self.theme, "secondary", "folder")
        self.open_btn.clicked.connect(self._open_dir)
        self.remove_btn = button("移除插件", self.theme, "danger", "trash")
        self.remove_btn.clicked.connect(self._remove)
        actions.addWidget(self.open_btn)
        actions.addWidget(self.remove_btn)
        actions.addStretch(1)
        self.detail.add(actions)

        footer = QHBoxLayout()
        footer.setSpacing(10)
        footer.addWidget(label("界面风格", "muted"))
        self.global_combo = QComboBox()
        self.global_combo.addItems(["原版 Zui 深色"])
        self.global_combo.setEnabled(False)
        footer.addWidget(self.global_combo)
        footer.addStretch(1)
        self.dir_btn = button("插件目录", self.theme, "ghost", "folder")
        self.dir_btn.clicked.connect(lambda: open_path(user_plugins_dir()))
        footer.addWidget(self.dir_btn)
        self.close_btn = button("完成", self.theme, "primary")
        self.close_btn.clicked.connect(self.accept)
        footer.addWidget(self.close_btn)
        root.addLayout(footer)

    def _apply_icons(self) -> None:
        self.import_btn.setIcon(icon("plus", self.theme.on_accent, 32))
        self.open_btn.setIcon(icon("folder", self.theme.text, 32))
        self.remove_btn.setIcon(icon("trash", self.theme.danger, 32))
        self.dir_btn.setIcon(icon("folder", self.theme.muted, 32))
        for btn in (self.import_btn, self.open_btn, self.remove_btn, self.dir_btn):
            btn.setIconSize(QSize(16, 16))

    def _populate(self) -> None:
        current_id = self._current.manifest.id if self._current else ""
        self.list.blockSignals(True)
        self.list.clear()
        for record in self.manager.records:
            m = record.manifest
            if record.error:
                status = "加载失败"
            elif not m.enabled:
                status = "已停用"
            elif m.id in self.manager.loaded:
                status = "运行中"
            else:
                status = "待加载"
            item = QListWidgetItem(f"{m.name}\n{m.version}  ·  {status}")
            item.setData(Qt.ItemDataRole.UserRole, m.id)
            item.setSizeHint(QSize(250, 54))
            if record.error:
                item.setForeground(self.theme.danger)
            self.list.addItem(item)
        self.list.blockSignals(False)
        index = 0
        for i in range(self.list.count()):
            if self.list.item(i).data(Qt.ItemDataRole.UserRole) == current_id:
                index = i
                break
        if self.list.count():
            self.list.setCurrentRow(index)
        else:
            self._current = None
            self._show_empty()

    def _show_empty(self) -> None:
        self.name_label.setText("暂无插件")
        self.version_label.setText("")
        self.desc_label.setText("点击右上角「导入插件」安装 .zip、.py 或插件文件夹。")
        self.meta_id.setText("")
        self.meta_path.setText("")
        self.meta_source.setText("")
        self.error_label.hide()
        self.enable_box.setEnabled(False)
        self.theme_combo.setEnabled(False)
        self.remove_btn.setEnabled(False)
        self.open_btn.setEnabled(False)

    def _selection_changed(self, current: QListWidgetItem | None, _previous=None) -> None:
        if current is None:
            self._current = None
            self._show_empty()
            return
        plugin_id = current.data(Qt.ItemDataRole.UserRole)
        record = next((r for r in self.manager.records if r.manifest.id == plugin_id), None)
        if record is None:
            return
        self._current = record
        m = record.manifest
        self.name_label.setText(m.name)
        self.version_label.setText(
            f"版本 {m.version}    ·    作者 {m.author or '未署名'}    ·    {m.category}"
        )
        self.desc_label.setText(m.description or "这个插件没有填写简介。")
        self.meta_id.setText(f"ID：{m.id}")
        self.meta_path.setText(f"路径：{record.path}")
        self.meta_source.setText(
            "来源：内置插件" if record.builtin else "来源：用户导入"
        )
        if record.error:
            self.error_label.setText(f"错误：{record.error}")
            self.error_label.show()
        else:
            self.error_label.hide()
        self.enable_box.blockSignals(True)
        self.enable_box.setChecked(m.enabled and not bool(record.error))
        self.enable_box.setEnabled(not bool(record.error))
        self.enable_box.blockSignals(False)
        self.theme_combo.blockSignals(True)
        self.theme_combo.setCurrentIndex(0)
        self.theme_combo.setEnabled(False)
        self.theme_combo.blockSignals(False)
        self.remove_btn.setEnabled(not record.builtin)
        self.open_btn.setEnabled(record.path.exists())

    def _toggle_enabled(self, checked: bool) -> None:
        if not self._current:
            return
        self.manager.set_enabled(self._current.manifest.id, checked)
        self._current.manifest.enabled = checked and not bool(self._current.error)
        self.structureChanged.emit()
        self._populate()

    def _theme_changed(self, index: int) -> None:
        return

    def _global_theme_changed(self, index: int) -> None:
        return

    def _import(self) -> None:
        if pick_and_install(self, self.manager):
            self.manager.discover()
            self.structureChanged.emit()
            self._populate()

    def _remove(self) -> None:
        if not self._current:
            return
        record = self._current
        if record.builtin:
            return
        answer = QMessageBox.question(
            self,
            "移除插件",
            f"确定移除《{record.manifest.name}》吗？\n\n插件数据目录会保留。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self.manager.remove(record.manifest.id)
        except Exception as exc:
            QMessageBox.warning(self, "移除失败", str(exc))
            return
        self._current = None
        self.manager.discover()
        self.structureChanged.emit()
        self._populate()

    def _open_dir(self) -> None:
        if self._current:
            open_path(self._current.path)
