"""插件可复用的界面组件。全部跟随 Theme 换色。"""
from __future__ import annotations

import datetime as _dt
from pathlib import Path

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QFont, QPixmap
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .icons import icon
from .theme import Theme


def set_role(widget: QWidget, role: str) -> QWidget:
    widget.setProperty("role", role)
    return widget


def label(text: str = "", role: str = "", parent: QWidget | None = None) -> QLabel:
    widget = QLabel(text, parent)
    if role:
        widget.setProperty("role", role)
    widget.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return widget


def button(
    text: str,
    theme: Theme,
    variant: str = "secondary",
    icon_name: str = "",
    parent: QWidget | None = None,
) -> QPushButton:
    widget = QPushButton(text, parent)
    widget.setProperty("variant", variant)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    if icon_name:
        widget.setIcon(icon(icon_name, theme.on_accent if variant == "primary" else theme.muted))
        widget.setIconSize(QSize(16, 16))
    return widget


class Card(QFrame):
    def __init__(
        self,
        title: str = "",
        subtitle: str = "",
        icon_name: str = "",
        parent: QWidget | None = None,
        margins: tuple[int, int, int, int] = (18, 16, 18, 16),
    ) -> None:
        super().__init__(parent)
        self.setProperty("card", "true")
        self._icon_name = icon_name
        self._icon_label: QLabel | None = None
        self._title_label: QLabel | None = None
        self.outer = QVBoxLayout(self)
        self.outer.setContentsMargins(*margins)
        self.outer.setSpacing(12)

        self.header = QHBoxLayout()
        self.header.setSpacing(10)
        self.header.setContentsMargins(0, 0, 0, 0)
        if icon_name:
            self._icon_label = QLabel()
            self._icon_label.setFixedSize(22, 22)
            self.header.addWidget(self._icon_label)
        if title:
            text_col = QVBoxLayout()
            text_col.setSpacing(2)
            self._title_label = label(title, "h2")
            text_col.addWidget(self._title_label)
            if subtitle:
                self._subtitle_label = label(subtitle, "muted")
                self._subtitle_label.setWordWrap(True)
                text_col.addWidget(self._subtitle_label)
            self.header.addLayout(text_col, 1)
        else:
            self.header.addStretch(1)
        self.outer.addLayout(self.header)

        self.body = QVBoxLayout()
        self.body.setSpacing(10)
        self.body.setContentsMargins(0, 0, 0, 0)
        self.outer.addLayout(self.body, 1)

    def add(self, item) -> None:
        if isinstance(item, QWidget):
            self.body.addWidget(item)
        else:
            self.body.addLayout(item)

    def add_header_widget(self, widget: QWidget) -> None:
        self.header.addWidget(widget, 0, Qt.AlignmentFlag.AlignRight)

    def apply_theme(self, theme: Theme) -> None:
        if self._icon_label:
            self._icon_label.setPixmap(icon(self._icon_name, theme.accent_text, 40).pixmap(22, 22))


class Field(QWidget):
    """标签 + 控件的一行或一列布局。"""

    def __init__(
        self,
        text: str,
        control: QWidget,
        theme: Theme,
        hint: str = "",
        vertical: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._label = label(text, "h3")
        self._hint = label(hint, "caption") if hint else None
        if self._hint:
            self._hint.setWordWrap(True)
        self.control = control
        if vertical:
            layout = QVBoxLayout(self)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(6)
            layout.addWidget(self._label)
            layout.addWidget(control)
            if self._hint:
                layout.addWidget(self._hint)
        else:
            layout = QHBoxLayout(self)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(12)
            self._label.setFixedWidth(88)
            layout.addWidget(self._label)
            layout.addWidget(control, 1)
            if self._hint:
                layout.addWidget(self._hint)


class PathPicker(QWidget):
    changed = Signal(str)

    def __init__(
        self,
        theme: Theme,
        mode: str = "dir",
        placeholder: str = "",
        file_filter: str = "所有文件 (*.*)",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.mode = mode
        self.file_filter = file_filter
        self.edit = QLineEdit()
        self.edit.setPlaceholderText(placeholder)
        self.edit.textChanged.connect(self.changed)
        self.browse = button("浏览…", theme, "secondary", "folder")
        self.browse.clicked.connect(self._browse)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        layout.addWidget(self.edit, 1)
        layout.addWidget(self.browse)

    def _browse(self) -> None:
        if self.mode == "dir":
            path = QFileDialog.getExistingDirectory(self, "选择文件夹", self.edit.text())
        else:
            path, _ = QFileDialog.getOpenFileName(
                self, "选择文件", self.edit.text(), self.file_filter
            )
        if path:
            self.edit.setText(path)

    def path(self) -> str:
        return self.edit.text().strip()

    def set_path(self, value: str) -> None:
        self.edit.setText(str(value))

    def setEnabled(self, enabled: bool) -> None:  # noqa: N802
        super().setEnabled(enabled)
        self.edit.setEnabled(enabled)
        self.browse.setEnabled(enabled)


class LogView(QPlainTextEdit):
    def __init__(self, parent: QWidget | None = None, min_height: int = 150) -> None:
        super().__init__(parent)
        self.setReadOnly(True)
        self.setMinimumHeight(min_height)
        self.setMaximumBlockCount(3000)
        self.setPlaceholderText("运行日志会显示在这里…")

    def append_line(self, text: str, timestamp: bool = True) -> None:
        prefix = _dt.datetime.now().strftime("[%H:%M:%S] ") if timestamp else ""
        self.appendPlainText(prefix + str(text).replace("\r", ""))
        bar = self.verticalScrollBar()
        bar.setValue(bar.maximum())

    def clear_log(self) -> None:
        self.clear()


class DropZone(QFrame):
    filesDropped = Signal(list)
    clicked = Signal()

    def __init__(
        self,
        theme: Theme,
        title: str,
        hint: str,
        extensions: set[str] | None = None,
        icon_name: str = "file",
        height: int = 154,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setProperty("card", "drop")
        self.setProperty("drag", "false")
        self.setAcceptDrops(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(height)
        self.extensions = {ext.lower() for ext in (extensions or set())}
        self._icon_name = icon_name
        self._icon = QLabel()
        self._icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._icon.setFixedHeight(44)
        self._title = label(title, "h2")
        self._title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._hint = label(hint, "muted")
        self._hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._hint.setWordWrap(True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(6)
        layout.addStretch(1)
        layout.addWidget(self._icon)
        layout.addWidget(self._title)
        layout.addWidget(self._hint)
        layout.addStretch(1)
        self.apply_theme(theme)

    def apply_theme(self, theme: Theme) -> None:
        self._icon.setPixmap(icon(self._icon_name, theme.accent_text, 64).pixmap(42, 42))
        self._hint.setStyleSheet(f"color: {theme.muted};")
        self._title.setStyleSheet(f"color: {theme.text};")

    def _valid(self, path: str) -> bool:
        if not self.extensions:
            return True
        return Path(path).suffix.lower() in self.extensions

    def mouseReleaseEvent(self, event):  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(event)

    def dragEnterEvent(self, event):  # noqa: N802
        if event.mimeData().hasUrls():
            paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
            if any(self._valid(p) for p in paths):
                self.setProperty("drag", "true")
                self.style().unpolish(self)
                self.style().polish(self)
                event.acceptProposedAction()
                return
        event.ignore()

    def dragLeaveEvent(self, event):  # noqa: N802
        self.setProperty("drag", "false")
        self.style().unpolish(self)
        self.style().polish(self)
        super().dragLeaveEvent(event)

    def dropEvent(self, event):  # noqa: N802
        self.setProperty("drag", "false")
        self.style().unpolish(self)
        self.style().polish(self)
        paths = [
            u.toLocalFile()
            for u in event.mimeData().urls()
            if u.isLocalFile() and self._valid(u.toLocalFile())
        ]
        if paths:
            self.filesDropped.emit(paths)
            event.acceptProposedAction()
            return
        event.ignore()


class SegmentedControl(QFrame):
    """轻量的分段切换。"""

    def __init__(self, theme: Theme, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Segmented")
        self.layout = QHBoxLayout(self)
        self.layout.setContentsMargins(3, 3, 3, 3)
        self.layout.setSpacing(2)
        self.buttons: list[QPushButton] = []

    def add(self, text: str, checked: bool = False) -> QPushButton:
        btn = QPushButton(text)
        btn.setCheckable(True)
        btn.setProperty("segment", "true")
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setChecked(checked)
        if checked:
            btn.setProperty("active", "true")
        btn.clicked.connect(lambda _=False, b=btn: self._select(b))
        self.buttons.append(btn)
        self.layout.addWidget(btn)
        return btn

    def _select(self, chosen: QPushButton) -> None:
        for btn in self.buttons:
            btn.setChecked(btn is chosen)

    def current_index(self) -> int:
        for index, btn in enumerate(self.buttons):
            if btn.isChecked():
                return index
        return 0


def horizontal_divider(theme: Theme) -> QFrame:
    line = QFrame()
    line.setObjectName("Divider")
    line.setFixedHeight(1)
    line.setStyleSheet(f"background: {theme.border}; border: none;")
    return line


def empty_hint(text: str, theme: Theme) -> QLabel:
    item = label(text, "muted")
    item.setAlignment(Qt.AlignmentFlag.AlignCenter)
    item.setMinimumHeight(60)
    return item


def icon_pixmap(name: str, theme: Theme, size: int = 20, color: str | None = None) -> QPixmap:
    return icon(name, color or theme.muted, size * 2).pixmap(size, size)
