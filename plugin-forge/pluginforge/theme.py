"""PluginForge 主题系统（原版 Zui / 绝区零风格，仅深色）。

框架只暴露一组语义色板（Theme）。插件通过 ``apply_theme(theme)`` 接收
当前生效的主题；原版 Zui 只有深色，因此所有插件统一使用同一套色板。
"""
from __future__ import annotations

import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

# Zui-style palette: black rail, signal-yellow accent, paper/dark surfaces.
DARK: dict[str, str] = {
    "bg": "#000000",
    "surface": "#222222",
    "surface_alt": "#1A1A1A",
    "surface_high": "#2E2E2E",
    "border": "#323232",
    "border_strong": "#4A4A4A",
    "text": "#FFFFFF",
    "muted": "#B5B5B5",
    "faint": "#808080",
    "accent": "#FFDE00",
    "accent_hover": "#FFE95A",
    "accent_soft": "#3A3100",
    "accent_text": "#FFDE00",
    "on_accent": "#0A0A0A",
    "success": "#91BC00",
    "success_soft": "#263300",
    "warning": "#FFC400",
    "warning_soft": "#332700",
    "danger": "#FF5A3C",
    "danger_soft": "#3A140E",
    "input_bg": "#1C1C1C",
    "input_border": "#323232",
    "log_bg": "#0A0A0A",
    "log_text": "#C8C8C8",
    "sidebar": "#000000",
    "sidebar_panel": "#0D0D0D",
    "sidebar_border": "#242424",
    "sidebar_hover": "#1B1B1B",
    "sidebar_active": "#FFDE00",
    "sidebar_text": "#C2C2C2",
    "sidebar_text_active": "#0A0A0A",
    "drop_bg": "#0D0D0D",
    "drop_border": "#464646",
    "shadow": "#000000",
}


@dataclass(frozen=True)
class Theme:
    """一个不可变的主题快照。"""

    mode: str
    colors: Mapping[str, str]

    def __getattr__(self, name: str) -> str:
        try:
            return self.colors[name]
        except KeyError as exc:
            raise AttributeError(name) from exc

    def get(self, name: str, default: str = "") -> str:
        return self.colors.get(name, default)

    @property
    def is_dark(self) -> bool:
        return self.mode == "dark"

    def qss(self, scope: str = "") -> str:
        return build_qss(self, scope=scope)

    def palette(self):
        """给局部插件页面使用的 QPalette。"""
        from PySide6.QtGui import QColor, QPalette

        c = self.colors
        palette = QPalette()
        roles = {
            QPalette.ColorRole.Window: c["bg"],
            QPalette.ColorRole.WindowText: c["text"],
            QPalette.ColorRole.Base: c["input_bg"],
            QPalette.ColorRole.AlternateBase: c["surface_alt"],
            QPalette.ColorRole.Text: c["text"],
            QPalette.ColorRole.Button: c["surface"],
            QPalette.ColorRole.ButtonText: c["text"],
            QPalette.ColorRole.ToolTipBase: c["sidebar"],
            QPalette.ColorRole.ToolTipText: "#F5F5F5",
            QPalette.ColorRole.Highlight: c["accent"],
            QPalette.ColorRole.HighlightedText: c["on_accent"],
            QPalette.ColorRole.PlaceholderText: c["faint"],
            QPalette.ColorRole.Link: c["accent_text"],
            QPalette.ColorRole.BrightText: c["danger"],
        }
        for role, color in roles.items():
            palette.setColor(role, QColor(color))
        palette.setColor(
            QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text, QColor(c["faint"])
        )
        palette.setColor(
            QPalette.ColorGroup.Disabled,
            QPalette.ColorRole.ButtonText,
            QColor(c["faint"]),
        )
        return palette


def theme_for(mode: str = "dark") -> Theme:
    # Zui 原版只有深色主题：所有插件始终拿到同一个深色色板。
    return Theme(mode="dark", colors=DARK)


def system_theme_mode() -> str:
    return "dark"


def resolve_mode(setting: str = "dark") -> str:
    return "dark"


# ---------------------------------------------------------------------------
# Generated QSS assets (arrow, checkbox/radio glyphs, background hatch)
# ---------------------------------------------------------------------------
_URL_CACHE: dict[str, str] = {}


def _cache_path(name: str) -> Path:
    folder = Path(tempfile.gettempdir()) / "PluginForge"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / name


def _arrow_url(mode: str, color: str) -> str:
    key = f"arrow-{mode}-{color.lstrip('#')}"
    if key in _URL_CACHE:
        return _URL_CACHE[key]
    try:
        from PySide6.QtCore import QPointF, Qt
        from PySide6.QtGui import QColor, QImage, QPainter, QPen

        path = _cache_path(f"{key}.png")
        if not path.exists():
            image = QImage(48, 48, QImage.Format.Format_ARGB32)
            image.fill(Qt.GlobalColor.transparent)
            painter = QPainter(image)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            pen = QPen(QColor(color))
            pen.setWidthF(5.5)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.drawPolyline([QPointF(12, 18), QPointF(24, 30), QPointF(36, 18)])
            painter.end()
            image.save(str(path))
        _URL_CACHE[key] = path.as_posix()
        return _URL_CACHE[key]
    except Exception:
        return ""


def _glyph_url(mode: str, color: str, shape: str) -> str:
    key = f"glyph-{mode}-{color.lstrip('#')}-{shape}"
    if key in _URL_CACHE:
        return _URL_CACHE[key]
    try:
        from PySide6.QtCore import QPointF, QRectF, Qt
        from PySide6.QtGui import QColor, QImage, QPainter, QPen

        path = _cache_path(f"{key}.png")
        if not path.exists():
            image = QImage(48, 48, QImage.Format.Format_ARGB32)
            image.fill(Qt.GlobalColor.transparent)
            painter = QPainter(image)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            if shape == "dot":
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(color))
                painter.drawEllipse(QRectF(15, 15, 18, 18))
            else:
                pen = QPen(QColor(color))
                pen.setWidthF(6.0)
                pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
                painter.setPen(pen)
                painter.drawPolyline([QPointF(10, 25), QPointF(20, 35), QPointF(39, 12)])
            painter.end()
            image.save(str(path))
        _URL_CACHE[key] = path.as_posix()
        return _URL_CACHE[key]
    except Exception:
        return ""


def _pattern_url(mode: str, color: str, alpha: int) -> str:
    key = f"pattern-{mode}-{color.lstrip('#')}-{alpha}"
    if key in _URL_CACHE:
        return _URL_CACHE[key]
    try:
        from PySide6.QtCore import QPointF, Qt
        from PySide6.QtGui import QColor, QImage, QPainter, QPen

        path = _cache_path(f"{key}.png")
        if not path.exists():
            image = QImage(24, 24, QImage.Format.Format_ARGB32)
            image.fill(Qt.GlobalColor.transparent)
            painter = QPainter(image)
            pen_color = QColor(color)
            pen_color.setAlpha(alpha)
            pen = QPen(pen_color)
            pen.setWidthF(1.0)
            painter.setPen(pen)
            painter.drawLine(QPointF(-4, 20), QPointF(20, -4))
            painter.drawLine(QPointF(4, 28), QPointF(28, 4))
            painter.end()
            image.save(str(path))
        _URL_CACHE[key] = path.as_posix()
        return _URL_CACHE[key]
    except Exception:
        return ""


def _sel(scope: str, selector: str) -> str:
    """给选择器加作用域，用于插件页面的局部主题。"""
    if not scope:
        return selector
    if selector.startswith("QToolTip"):
        return selector
    return f"#{scope} {selector}"


def build_qss(t: Theme, scope: str = "") -> str:
    S = lambda selector: _sel(scope, selector)
    c = t.colors
    root_bg = "transparent" if scope else c["bg"]
    arrow = _arrow_url(t.mode, c["muted"])
    check = _glyph_url(t.mode, c["on_accent"], "check")
    dot = _glyph_url(t.mode, c["on_accent"], "dot")
    return f"""
/* ============ base ============ */
{S("QWidget")} {{
    color: {c['text']};
    font-family: "Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI";
    font-size: 13px;
}}
{S("QMainWindow")} {{
    background: {c['bg'] if not scope else "transparent"};
}}
{S("QWidget#PageHost")} {{
    background: transparent;
}}
{S("QDialog")} {{
    background: {c['bg']};
}}
{S("QToolTip")} {{
    background: {c['sidebar']};
    color: #F5F5F5;
    border: 1px solid {c['accent']};
    border-radius: 4px;
    padding: 5px 8px;
    font-weight: 600;
}}

/* ============ sidebar: floating Zui panel ============ */
{S("QFrame#Sidebar")} {{
    background: transparent;
    border: none;
}}
{S("QFrame#SidebarPanel")} {{
    background: {c['sidebar_panel']};
    border: 1px solid {c['sidebar_border']};
    border-radius: 24px;
}}
{S("QLabel#BrandMark")} {{
    background: {c['accent']};
    color: {c['on_accent']};
    border: 2px solid #2A2A2A;
    border-radius: 4px 12px 12px 4px;
    font-size: 16px;
    font-weight: 900;
}}
{S("QLabel#BrandTitle")} {{
    color: #FFFFFF;
    font-family: "Impact", "Arial Black", "Microsoft YaHei UI";
    font-size: 19px;
    font-style: italic;
    font-weight: 900;
}}
{S("QLabel#BrandSub")} {{
    color: #878787;
    font-size: 8px;
    font-weight: 800;
    letter-spacing: 1px;
}}
{S("QLabel#SideLabel")} {{
    color: #8A8A8A;
    font-size: 10px;
    font-weight: 800;
    padding-left: 6px;
}}
{S("QLabel#SideVersion")} {{
    color: #777777;
    font-size: 11px;
}}
{S("QPushButton[nav='true']")} {{
    background: transparent;
    border: none;
    border-radius: 6px;
    color: {c['sidebar_text']};
    text-align: left;
    padding: 10px 12px;
    font-size: 13px;
    font-weight: 700;
}}
{S("QPushButton[nav='true']:hover")} {{
    background: {c['sidebar_hover']};
    color: #FFFFFF;
}}
{S("QPushButton[nav='true']:checked")} {{
    background: {c['sidebar_active']};
    color: {c['sidebar_text_active']};
    border: none;
    font-weight: 900;
}}
{S("QPushButton[nav='true']:disabled")} {{
    color: #555555;
}}
{S("QFrame#SidebarSep")} {{
    background: {c['sidebar_border']};
    max-height: 1px;
    border: none;
}}

/* ============ top bar ============ */
{S("QFrame#TopBar")} {{
    background: transparent;
    border: none;
    border-bottom: 1px solid #1F1F1F;
}}
{S("QFrame#HeaderAccent")} {{
    background: {c['accent']};
    border: none;
    border-radius: 1px;
}}
{S("QLabel#Eyebrow")} {{
    background: {c['accent']};
    color: {c['on_accent']};
    border-radius: 3px;
    padding: 3px 10px;
    font-size: 10px;
    font-weight: 900;
    letter-spacing: 1px;
}}
{S("QLabel#PageTitle")} {{
    color: {c['text']};
    font-size: 29px;
    font-weight: 900;
}}
{S("QLabel#PageSubtitle")} {{
    color: {c['muted']};
    font-size: 12px;
}}
{S("QLabel#ThemeBadge")} {{
    background: {c['accent_soft']};
    color: {c['accent_text']};
    border: 1px solid {c['accent']};
    border-radius: 2px 9px 9px 2px;
    padding: 3px 10px;
    font-size: 10px;
    font-weight: 800;
}}

/* ============ text roles ============ */
{S("QLabel[role='h1']")} {{
    color: {c['text']};
    font-size: 23px;
    font-weight: 900;
}}
{S("QLabel[role='h2']")} {{
    color: {c['text']};
    font-size: 15px;
    font-weight: 800;
}}
{S("QLabel[role='h3']")} {{
    color: {c['text']};
    font-size: 13px;
    font-weight: 700;
}}
{S("QLabel[role='muted']")} {{
    color: {c['muted']};
    font-size: 12px;
}}
{S("QLabel[role='caption']")} {{
    color: {c['faint']};
    font-size: 11px;
}}
{S("QLabel[role='accent']")} {{
    color: {c['accent_text']};
    font-weight: 800;
}}
{S("QLabel[role='success']")} {{
    color: {c['success']};
    font-weight: 700;
}}
{S("QLabel[role='warning']")} {{
    color: {c['warning']};
    font-weight: 700;
}}
{S("QLabel[role='danger']")} {{
    color: {c['danger']};
    font-weight: 700;
}}
{S("QLabel[role='mono']")} {{
    font-family: "Cascadia Mono", "Consolas", monospace;
    font-size: 11px;
    color: {c['muted']};
}}

/* ============ cards: original Zui 24/24/0/24 silhouette ============ */
{S("QFrame[card='true']")} {{
    background: {c['surface']};
    border: 4px solid #000000;
    border-top-left-radius: 24px;
    border-top-right-radius: 24px;
    border-bottom-right-radius: 24px;
    border-bottom-left-radius: 0px;
}}
{S("QFrame[card='flat']")} {{
    background: {c['surface_alt']};
    border: 1px solid {c['border']};
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    border-bottom-right-radius: 8px;
    border-bottom-left-radius: 0px;
}}
{S("QFrame[card='accent']")} {{
    background: {c['accent_soft']};
    border: 2px solid {c['accent']};
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    border-bottom-right-radius: 8px;
    border-bottom-left-radius: 0px;
}}
{S("QFrame[card='drop']")} {{
    background: {c['drop_bg']};
    border: 2px dashed {c['drop_border']};
    border-top-left-radius: 22px;
    border-top-right-radius: 22px;
    border-bottom-right-radius: 22px;
    border-bottom-left-radius: 0px;
}}
{S("QFrame[card='drop'][drag='true']")} {{
    background: {c['accent_soft']};
    border: 2px dashed {c['accent']};
}}
{S("QFrame#Divider")} {{
    background: {c['border']};
    border: none;
    max-height: 1px;
}}

/* ============ buttons ============ */
{S("QPushButton")} {{
    background: transparent;
    color: {c['text']};
    border: 1px solid transparent;
    border-radius: 5px;
    padding: 7px 12px;
    font-weight: 600;
}}
{S("QPushButton:hover")} {{
    background: {c['surface_alt']};
}}
{S("QPushButton:pressed")} {{
    background: {c['surface_high']};
}}
{S("QPushButton:disabled")} {{
    color: {c['faint']};
    background: transparent;
}}
{S("QPushButton[variant='primary']")} {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #FFE64A, stop:1 #FFD900);
    color: {c['on_accent']};
    border: 2px solid #000000;
    padding: 8px 18px;
    border-radius: 6px;
    font-weight: 900;
}}
{S("QPushButton[variant='primary']:hover")} {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #FFF07A, stop:1 #FFE01A);
    border-color: #000000;
}}
{S("QPushButton[variant='primary']:pressed")} {{
    background: {c['accent_hover']};
}}
{S("QPushButton[variant='primary']:disabled")} {{
    background: {c['surface_high']};
    color: {c['faint']};
    border-color: {c['border']};
}}
{S("QPushButton[variant='secondary']")} {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #303030, stop:1 #1F1F1F);
    color: {c['text']};
    border: 1px solid {c['border_strong']};
    padding: 8px 15px;
    border-radius: 6px;
    font-weight: 800;
}}
{S("QPushButton[variant='secondary']:hover")} {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #3C3C3C, stop:1 #282828);
    border-color: {c['accent']};
}}
{S("QPushButton[variant='ghost']")} {{
    background: transparent;
    color: {c['muted']};
    padding: 7px 10px;
    border-radius: 5px;
}}
{S("QPushButton[variant='ghost']:hover")} {{
    background: {c['surface_alt']};
    color: {c['text']};
}}
{S("QPushButton[variant='danger']")} {{
    background: {c['danger_soft']};
    color: {c['danger']};
    border: 1px solid {c['danger']};
    padding: 7px 13px;
    border-radius: 5px;
    font-weight: 800;
}}
{S("QPushButton[variant='danger']:hover")} {{
    border-color: {c['danger']};
    background: {c['danger_soft']};
}}
{S("QPushButton[segment='true']")} {{
    background: transparent;
    color: {c['muted']};
    border: none;
    border-radius: 4px;
    padding: 6px 13px;
    font-weight: 700;
}}
{S("QPushButton[segment='true']:checked")} {{
    background: {c['surface']};
    color: {c['text']};
    border: 1px solid {c['border_strong']};
}}
{S("QFrame#Segmented")} {{
    background: {c['surface_alt']};
    border: 1px solid {c['border']};
    border-radius: 6px;
}}
{S("QPushButton[chip='true']")}, {S("QPushButton[chip='mute']")}, {S("QPushButton[chip='solo']")} {{
    background: {c['surface_alt']};
    color: {c['muted']};
    border: 1px solid {c['border_strong']};
    border-radius: 4px;
    padding: 2px 4px;
    font-size: 10px;
    font-weight: 800;
    min-width: 18px;
}}
{S("QPushButton[chip='true']:hover")}, {S("QPushButton[chip='mute']:hover")}, {S("QPushButton[chip='solo']:hover")} {{
    border-color: {c['accent']};
    color: {c['text']};
}}
{S("QPushButton[chip='mute']:checked")} {{
    background: {c['danger_soft']};
    color: {c['danger']};
    border-color: {c['danger']};
}}
{S("QPushButton[chip='solo']:checked")} {{
    background: {c['warning_soft']};
    color: {c['warning']};
    border-color: {c['warning']};
}}

/* ============ inputs ============ */
{S("QLineEdit")}, {S("QComboBox")}, {S("QSpinBox")}, {S("QDoubleSpinBox")} {{
    background: {c['input_bg']};
    color: {c['text']};
    border: 3px solid {c['input_border']};
    border-radius: 6px;
    padding: 7px 10px;
    min-height: 19px;
    font-weight: 600;
    selection-background-color: {c['accent']};
    selection-color: {c['on_accent']};
}}
{S("QLineEdit:hover")}, {S("QComboBox:hover")}, {S("QSpinBox:hover")} {{
    border-color: {c['border_strong']};
}}
{S("QLineEdit:focus")}, {S("QComboBox:focus")}, {S("QSpinBox:focus")} {{
    border: 3px solid {c['accent']};
}}
{S("QLineEdit:disabled")}, {S("QComboBox:disabled")}, {S("QSpinBox:disabled")} {{
    color: {c['faint']};
    background: {c['surface_alt']};
}}
{S("QComboBox::drop-down")} {{
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 26px;
    border: none;
    background: transparent;
}}
{S("QComboBox::drop-down:hover")} {{
    background: {c['surface_alt']};
    border-top-right-radius: 4px;
    border-bottom-right-radius: 4px;
}}
{S("QComboBox::down-arrow")} {{
    image: url("{arrow}");
    width: 12px;
    height: 12px;
}}
{S("QComboBox QAbstractItemView")} {{
    background: {c['surface']};
    color: {c['text']};
    border: 2px solid {c['border_strong']};
    border-radius: 6px;
    padding: 4px;
    selection-background-color: {c['accent']};
    selection-color: {c['on_accent']};
    outline: 0;
}}
{S("QCheckBox")}, {S("QRadioButton")} {{
    color: {c['text']};
    spacing: 8px;
    background: transparent;
    font-weight: 600;
}}
{S("QCheckBox::indicator")}, {S("QRadioButton::indicator")} {{
    width: 18px;
    height: 18px;
    border: 2px solid {c['input_border']};
    background: {c['input_bg']};
    border-radius: 3px;
}}
{S("QRadioButton::indicator")} {{
    border-radius: 10px;
}}
{S("QCheckBox::indicator:hover")}, {S("QRadioButton::indicator:hover")} {{
    border-color: {c['accent']};
}}
{S("QCheckBox::indicator:checked")} {{
    background: {c['accent']};
    border-color: {c['accent']};
    image: url("{check}");
}}
{S("QRadioButton::indicator:checked")} {{
    background: {c['accent']};
    border-color: {c['accent']};
    image: url("{dot}");
}}
{S("QCheckBox::indicator:disabled")}, {S("QRadioButton::indicator:disabled")} {{
    background: {c['surface_alt']};
    border-color: {c['border']};
}}

/* ============ progress / sliders ============ */
{S("QProgressBar")} {{
    background: {c['surface_high']};
    border: 1px solid {c['border']};
    border-radius: 3px;
    height: 10px;
    text-align: center;
    color: transparent;
}}
{S("QProgressBar::chunk")} {{
    background: {c['accent']};
    border-radius: 2px;
    margin: 1px;
}}
{S("QSlider::groove:horizontal")} {{
    height: 6px;
    background: {c['surface_high']};
    border: 1px solid {c['border']};
    border-radius: 3px;
}}
{S("QSlider::sub-page:horizontal")} {{
    background: {c['accent']};
    border-radius: 3px;
}}
{S("QSlider::handle:horizontal")} {{
    width: 16px;
    margin: -7px 0;
    border-radius: 8px;
    background: {c['accent']};
    border: 2px solid {c['on_accent']};
}}

/* ============ text areas / lists / tables ============ */
{S("QPlainTextEdit")}, {S("QTextEdit")} {{
    background: {c['log_bg']};
    color: {c['log_text']};
    border: 1px solid {c['border']};
    border-radius: 6px;
    padding: 8px;
    font-family: "Cascadia Mono", "Consolas", monospace;
    font-size: 11px;
    selection-background-color: {c['accent']};
    selection-color: {c['on_accent']};
}}
{S("QListWidget")}, {S("QTreeWidget")}, {S("QTableWidget")} {{
    background: {c['surface']};
    alternate-background-color: {c['surface_alt']};
    color: {c['text']};
    border: 2px solid {c['border']};
    border-radius: 8px;
    outline: 0;
    selection-background-color: {c['accent_soft']};
    selection-color: {c['text']};
}}
{S("QListWidget::item")} {{
    padding: 7px 8px;
    border-radius: 4px;
}}
{S("QListWidget::item:hover")} {{
    background: {c['surface_alt']};
}}
{S("QListWidget::item:selected")} {{
    background: {c['accent_soft']};
    color: {c['text']};
    border-left: 3px solid {c['accent']};
}}
{S("QTableWidget")} {{
    gridline-color: {c['border']};
}}
{S("QTableWidget::item")} {{
    padding: 6px;
}}
{S("QHeaderView::section")} {{
    background: {c['surface_alt']};
    color: {c['muted']};
    border: none;
    border-bottom: 2px solid {c['border']};
    padding: 8px;
    font-size: 11px;
    font-weight: 800;
}}
{S("QTableCornerButton::section")} {{
    background: {c['surface_alt']};
    border: none;
}}

/* ============ scrollbars ============ */
{S("QScrollBar:vertical")} {{
    background: transparent;
    width: 11px;
    margin: 2px;
}}
{S("QScrollBar::handle:vertical")} {{
    background: {c['border_strong']};
    border-radius: 2px;
    min-height: 28px;
}}
{S("QScrollBar::handle:vertical:hover")} {{
    background: {c['accent']};
}}
{S("QScrollBar::add-line:vertical")}, {S("QScrollBar::sub-line:vertical")} {{
    height: 0px;
}}
{S("QScrollBar::add-page:vertical")}, {S("QScrollBar::sub-page:vertical")} {{
    background: transparent;
}}
{S("QScrollBar:horizontal")} {{
    background: transparent;
    height: 11px;
    margin: 2px;
}}
{S("QScrollBar::handle:horizontal")} {{
    background: {c['border_strong']};
    border-radius: 2px;
    min-width: 28px;
}}
{S("QScrollBar::handle:horizontal:hover")} {{
    background: {c['accent']};
}}
{S("QScrollBar::add-line:horizontal")}, {S("QScrollBar::sub-line:horizontal")} {{
    width: 0px;
}}
{S("QScrollArea")} {{
    border: none;
    background: transparent;
}}
{S("QScrollArea > QWidget > QWidget")} {{
    background: transparent;
}}

/* ============ misc ============ */
{S("QMenu")} {{
    background: {c['surface']};
    color: {c['text']};
    border: 2px solid {c['border_strong']};
    border-radius: 6px;
    padding: 5px;
}}
{S("QMenu::item")} {{
    padding: 7px 24px 7px 12px;
    border-radius: 3px;
    font-weight: 600;
}}
{S("QMenu::item:selected")} {{
    background: {c['accent']};
    color: {c['on_accent']};
    font-weight: 800;
}}
{S("QMenu::separator")} {{
    height: 1px;
    background: {c['border']};
    margin: 4px 6px;
}}
{S("QStatusBar")} {{
    background: {c['sidebar']};
    color: #9A9A9A;
    border: none;
    font-size: 11px;
}}
{S("QStatusBar::item")} {{
    border: none;
}}
{S("QLabel#StatusText")} {{
    color: #9A9A9A;
    font-size: 11px;
}}
{S("QFrame#StatusDot")} {{
    background: {c['success']};
    border-radius: 2px;
}}
"""
