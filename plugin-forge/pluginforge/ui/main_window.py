"""PluginForge 主窗口。"""
from __future__ import annotations

import json
import sys
import threading
from pathlib import Path

from PySide6.QtCore import QByteArray, QObject, QSize, Qt, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QCloseEvent, QColor, QFont, QIcon, QPainter, QPen
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import QWebEngineProfile
from PySide6.QtWebEngineWidgets import QWebEngineView

from .. import paths as app_paths
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from ..icons import icon
from ..plugin_api import open_path
from ..plugin_manager import PluginManager, resource_root
from ..settings import APP_NAME, APP_VERSION, Settings, user_plugins_dir
from ..theme import Theme
from ..ui_kit import button, label
from .manager_dialog import PluginManagerDialog, pick_and_install


def _set_titlebar_dark(window: QMainWindow, dark: bool) -> None:
    if sys.platform != "win32":
        return
    try:
        import ctypes

        hwnd = int(window.winId())
        value = ctypes.c_int(1 if dark else 0)
        for attribute in (20, 19):
            result = ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, attribute, ctypes.byref(value), ctypes.sizeof(value)
            )
            if result == 0:
                break
    except Exception:
        pass


class ZuiBackdrop(QWidget):
    """Zui 原版风格的纯黑网格 + 斜向大字水印背景。"""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Root")
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)

    def paintEvent(self, _event) -> None:  # noqa: N802
        width, height = self.width(), self.height()
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#000000"))

        # 原版 zui 的 65° 斜纹栅格
        painter.save()
        pen = QPen(QColor(255, 255, 255, 9))
        pen.setWidth(5)
        painter.setPen(pen)
        for x in range(-height, width + 20, 24):
            painter.drawLine(x, height, x + int(height * 0.48), 0)
            painter.drawLine(x + 4, height, x + 4 + int(height * 0.48), 0)
        painter.restore()

        # 斜向粗体大字水印
        painter.save()
        painter.translate(width * 0.56, height * 0.42)
        painter.rotate(-14)
        font = QFont("Impact")
        font.setItalic(True)
        font.setPixelSize(max(72, int(width * 0.105)))
        painter.setFont(font)
        painter.setPen(QColor(255, 255, 255, 24))
        lines = ("PLUGIN//FORGE", "ZENLESS TOOLKIT", "INTERKNOT")
        for index, text in enumerate(lines):
            painter.drawText(-int(width * 0.52), index * int(width * 0.118), text)
        painter.restore()
        painter.end()


class ShellBridge(QObject):
    """QWebChannel 桥：Vue + Zui 外壳调用 Qt 主窗口。"""

    stateChanged = Signal(str)

    def __init__(self, window: "MainWindow") -> None:
        super().__init__(window)
        self._window = window

    @Slot(result=str)
    def initialState(self) -> str:
        return self._window._shell_state_json()

    @Slot(str)
    def selectPlugin(self, plugin_id: str) -> None:
        self._window._shell_select(plugin_id)

    @Slot()
    def openManager(self) -> None:
        self._window._open_manager()

    @Slot()
    def openPluginFolder(self) -> None:
        open_path(user_plugins_dir())

    @Slot()
    def reloadPlugins(self) -> None:
        self._window._reload_plugins()


class MainWindow(QMainWindow):
    def __init__(self, manager: PluginManager, settings: Settings) -> None:
        super().__init__()
        self.manager = manager
        self.settings = settings
        self.theme: Theme = manager.global_theme()
        self.pages: dict[str, QWidget] = {}
        self.nav_buttons: dict[str, QPushButton] = {}
        self.current_plugin_id = ""
        self._empty_page: QWidget | None = None
        self._nav_group: QButtonGroup | None = None

        self.setWindowTitle(f"{APP_NAME} · 插件工坊")
        self.setMinimumSize(1080, 700)
        self.resize(1240, 820)
        icon_file = resource_root() / "assets" / "app.ico"
        if icon_file.exists():
            self.setWindowIcon(QIcon(str(icon_file)))
        else:
            self.setWindowIcon(icon("plugin", "#3B5BDB", 128))
        self._build()
        self._restore_geometry()
        self._build_pages()
        self._apply_theme()
        QTimer.singleShot(80, self._sync_titlebar)

    # ------------------------------------------------------------------ build
    def _build(self) -> None:
        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)
        layout = QHBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # 左侧导航：真实 Vue 3 + @kawayilab/zui 菜单，由 QWebEngine 渲染。
        self.sidebar_view = QWebEngineView()
        self.sidebar_view.setObjectName("SidebarWeb")
        self.sidebar_view.setFixedWidth(260)
        self.sidebar_view.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        layout.addWidget(self.sidebar_view)

        main = QWidget()
        main.setObjectName("PageHost")
        main_layout = QVBoxLayout(main)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # 顶部标题栏同样由官方 zui 组件渲染。
        self.header_view = QWebEngineView()
        self.header_view.setObjectName("HeaderWeb")
        self.header_view.setFixedHeight(150)
        self.header_view.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        main_layout.addWidget(self.header_view)

        # 插件内容仍是 PySide6 页面；背景使用黑色 Zui 网格。
        self.content_host = ZuiBackdrop()
        self.content_host.setObjectName("ContentHost")
        host_layout = QVBoxLayout(self.content_host)
        host_layout.setContentsMargins(26, 16, 26, 12)
        host_layout.setSpacing(0)
        self.stack = QStackedWidget()
        self.stack.setObjectName("Stack")
        host_layout.addWidget(self.stack)
        main_layout.addWidget(self.content_host, 1)
        layout.addWidget(main, 1)

        status = QStatusBar()
        status.setSizeGripEnabled(False)
        self.setStatusBar(status)
        self.status_dot = QFrame()
        self.status_dot.setObjectName("StatusDot")
        self.status_dot.setFixedSize(8, 8)
        self.status_label = QLabel("正在加载插件…")
        self.status_label.setObjectName("StatusText")
        status.addWidget(self.status_dot)
        status.addWidget(self.status_label, 1)
        self.status_right = QLabel(f"{APP_NAME}  v{APP_VERSION}")
        self.status_right.setObjectName("StatusText")
        status.addPermanentWidget(self.status_right)

        self._setup_shell()

    def _setup_shell(self) -> None:
        # WebEngine 的持久化缓存放进发布目录 data\cache，不再占用 C 盘 AppData。
        try:
            profile = QWebEngineProfile.defaultProfile()
            profile.setCachePath(str(app_paths.webengine_cache_dir()))
            profile.setPersistentStoragePath(str(app_paths.webengine_storage_dir()))
        except Exception:
            pass
        self._shell_bridge = ShellBridge(self)
        self._web_channels = []
        self._web_server = None
        self._shell_url_base = ""
        web_dir = resource_root() / "web"
        if (web_dir / "index.html").exists():
            try:
                from functools import partial
                from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

                class _QuietHandler(SimpleHTTPRequestHandler):
                    def log_message(self, *args) -> None:
                        return

                handler = partial(_QuietHandler, directory=str(web_dir))
                server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
                threading.Thread(target=server.serve_forever, daemon=True).start()
                self._web_server = server
                self._shell_url_base = (
                    f"http://127.0.0.1:{server.server_port}/index.html"
                )
            except Exception:
                self._web_server = None
        for view, mode in ((self.sidebar_view, "sidebar"), (self.header_view, "header")):
            page = view.page()
            page.setBackgroundColor(QColor("#000000"))
            channel = QWebChannel(page)
            channel.registerObject("shell", self._shell_bridge)
            page.setWebChannel(channel)
            self._web_channels.append(channel)
            view.loadFinished.connect(self._on_shell_loaded)
            if self._shell_url_base:
                view.load(QUrl(f"{self._shell_url_base}?view={mode}"))
            else:
                view.setHtml(
                    "<html><body style='background:#000;color:#ddd;font-family:sans-serif'>"
                    "Zui 前端资源缺失，请重新安装或打包 PluginForge。</body></html>"
                )

    def _on_shell_loaded(self, _ok: bool) -> None:
        self._emit_shell_state()

    def _shell_state(self) -> dict:
        records = [
            r for r in self.manager.records if r.manifest.id in self.pages
        ]
        current = str(self.current_plugin_id or "")
        title = "插件工坊"
        subtitle = "导入插件，开始工作。"
        eyebrow = "ZUI // WORKBENCH"
        if current:
            record = next(
                (r for r in self.manager.records if r.manifest.id == current), None
            )
            if record:
                m = record.manifest
                title = m.name
                subtitle = m.description or " "
                eyebrow = f"PLUGIN // {m.category}"
        return {
            "plugins": [
                {"id": r.manifest.id, "name": r.manifest.name} for r in records
            ],
            "current": current,
            "title": title,
            "subtitle": subtitle,
            "eyebrow": eyebrow,
            "plugin_count": len(self.pages) - (1 if "" in self.pages else 0),
            "app_version": APP_VERSION,
        }

    def _shell_state_json(self) -> str:
        return json.dumps(self._shell_state(), ensure_ascii=False)

    def _emit_shell_state(self) -> None:
        if not hasattr(self, "_shell_bridge"):
            return
        try:
            self._shell_bridge.stateChanged.emit(self._shell_state_json())
        except Exception:
            pass

    def _shell_select(self, plugin_id: str) -> None:
        if plugin_id == self.current_plugin_id:
            self._emit_shell_state()
            return
        if plugin_id in self.pages:
            self._select_plugin(plugin_id)

    def _side_button(self, text: str, icon_name: str) -> QPushButton:
        btn = QPushButton(text)
        btn.setProperty("nav", "true")
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setIconSize(QSize(17, 17))
        btn.setProperty("icon_name", icon_name)
        return btn

    def _restore_geometry(self) -> None:
        raw = self.settings.get("window_geometry", "")
        if raw:
            try:
                self.restoreGeometry(QByteArray.fromBase64(str(raw).encode("ascii")))
            except Exception:
                pass

    # ------------------------------------------------------------------- pages
    def _clear_pages(self) -> None:
        while self.stack.count():
            widget = self.stack.widget(0)
            self.stack.removeWidget(widget)
            widget.deleteLater()
        self.pages.clear()
        self.nav_buttons.clear()
        if self._nav_group is not None:
            self._nav_group.deleteLater()
        self._nav_group = None

    def _build_pages(self) -> None:
        self._clear_pages()
        self._empty_page = None
        loaded_records = [
            r for r in self.manager.records if r.manifest.id in self.manager.loaded
        ]
        if not loaded_records:
            self._build_empty_page()
            self._select_plugin("", force=True)
            self._update_status()
            return

        for record in loaded_records:
            plugin = self.manager.loaded[record.manifest.id]
            page = QWidget()
            page_layout = QVBoxLayout(page)
            page_layout.setContentsMargins(0, 0, 0, 0)
            page_layout.setSpacing(0)
            page_layout.addWidget(plugin.widget)
            self.stack.addWidget(page)
            self.pages[record.manifest.id] = page

        target = str(self.settings.get("last_plugin", ""))
        if target not in self.pages:
            target = loaded_records[0].manifest.id
        self._select_plugin(target, force=True)

    def _build_empty_page(self) -> None:
        page = QWidget()
        outer = QVBoxLayout(page)
        outer.setContentsMargins(0, 20, 0, 20)
        outer.addStretch(1)
        card = QFrame()
        card.setProperty("card", "true")
        card.setMaximumWidth(560)
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(34, 32, 34, 32)
        card_layout.setSpacing(10)
        empty_icon = QLabel()
        empty_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_icon.setPixmap(icon("plugin", self.theme.accent_text, 120).pixmap(54, 54))
        card_layout.addWidget(empty_icon)
        heading = label("还没有可用的插件", "h1")
        heading.setAlignment(Qt.AlignmentFlag.AlignCenter)
        card_layout.addWidget(heading)
        hint = label(
            "框架本身只负责承载工具。\n导入 .zip、.py 或插件文件夹，把这里变成你的工具台。",
            "muted",
        )
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hint.setWordWrap(True)
        hint.setMinimumHeight(44)
        card_layout.addWidget(hint)
        card_layout.addSpacing(8)
        row = QHBoxLayout()
        row.addStretch(1)
        import_btn = button("导入插件", self.theme, "primary", "plus")
        import_btn.clicked.connect(self._import_plugin)
        row.addWidget(import_btn)
        folder_btn = button("插件目录", self.theme, "secondary", "folder")
        folder_btn.clicked.connect(lambda: open_path(user_plugins_dir()))
        row.addWidget(folder_btn)
        row.addStretch(1)
        card_layout.addLayout(row)
        outer.addWidget(card, 0, Qt.AlignmentFlag.AlignHCenter)
        outer.addStretch(1)
        self._empty_page = page
        self.pages[""] = page
        self.stack.addWidget(page)

    def _select_plugin(self, plugin_id: str, force: bool = False) -> None:
        if plugin_id == self.current_plugin_id and not force:
            return
        if plugin_id and plugin_id not in self.pages:
            return
        previous = self.manager.loaded.get(self.current_plugin_id)
        if previous and self.current_plugin_id != plugin_id:
            try:
                previous.deactivate()
            except Exception:
                pass
        self.current_plugin_id = plugin_id
        if not plugin_id:
            if self._empty_page:
                self.stack.setCurrentWidget(self._empty_page)
            self.settings.set("last_plugin", "")
            self._update_status()
            return
        page = self.pages[plugin_id]
        self.stack.setCurrentWidget(page)
        plugin = self.manager.loaded.get(plugin_id)
        if plugin:
            try:
                plugin.activate()
            except Exception:
                pass
        self.settings.set("last_plugin", plugin_id)
        self._update_badge()
        self._update_status()

    def _update_badge(self) -> None:
        return

    def _update_status(self) -> None:
        count = len(self.manager.loaded)
        errors = [r for r in self.manager.records if r.error]
        disabled = [r for r in self.manager.records if not r.manifest.enabled and not r.error]
        parts = [f"{count} 个插件已加载"]
        if disabled:
            parts.append(f"{len(disabled)} 个已停用")
        if errors:
            parts.append(f"{len(errors)} 个异常")
        self.status_label.setText("   ·   ".join(parts))
        self.status_dot.setStyleSheet(
            f"background: {self.theme.danger if errors else self.theme.success}; border-radius: 4px;"
        )
        self._emit_shell_state()

    # ------------------------------------------------------------------- theme
    def _apply_theme(self) -> None:
        self.theme = self.manager.global_theme()
        app = QApplication.instance()
        if app:
            app.setStyleSheet(self.theme.qss())
            app.setPalette(self.theme.palette())
        self.manager.apply_all_themes()
        self._refresh_icons()
        self._update_theme_button()
        self._update_badge()
        self._update_status()
        self._sync_titlebar()
        if self._empty_page:
            self._build_pages_after_theme()

    def _build_pages_after_theme(self) -> None:
        # 空状态卡片里的图标与按钮颜色需要重建；保留当前选择。
        current = self.current_plugin_id
        self._build_pages()
        if current:
            self._select_plugin(current, force=True)

    def _refresh_icons(self) -> None:
        # 导航和顶部标题栏现在由实际 zui 前端绘制，Qt 侧不再有这些图标。
        return

    def _update_theme_button(self) -> None:
        return

    def _toggle_theme(self) -> None:
        self.manager.set_global_mode("dark")
        self._apply_theme()

    def _sync_titlebar(self) -> None:
        _set_titlebar_dark(self, True)

    # --------------------------------------------------------------- actions
    def _import_plugin(self) -> None:
        if pick_and_install(self, self.manager):
            self.manager.reload()
            self._build_pages()
            self._apply_theme()

    def _open_manager(self) -> None:
        dialog = PluginManagerDialog(self.manager, self)
        structural = {"changed": False}

        def mark_structure() -> None:
            structural["changed"] = True

        dialog.structureChanged.connect(mark_structure)
        dialog.exec()
        if structural["changed"]:
            self.manager.reload()
            self._build_pages()
            self._apply_theme()
        else:
            self._apply_theme()

    def _reload_plugins(self) -> None:
        current = self.current_plugin_id
        self.manager.reload()
        self._build_pages()
        if current in self.pages:
            self._select_plugin(current, force=True)
        self._apply_theme()

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        try:
            self.settings.set(
                "window_geometry",
                bytes(self.saveGeometry().toBase64()).decode("ascii"),
            )
        except Exception:
            pass
        try:
            server = getattr(self, "_web_server", None)
            if server is not None:
                server.shutdown()
                server.server_close()
                self._web_server = None
        except Exception:
            pass
        try:
            self.manager.shutdown()
        except Exception:
            pass
        event.accept()
