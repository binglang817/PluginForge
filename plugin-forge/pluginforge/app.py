"""应用入口。"""
from __future__ import annotations

import ctypes
import os
import sys
import traceback
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFont, QGuiApplication, QIcon
from PySide6.QtWidgets import QApplication, QMessageBox

from . import paths
from .plugin_manager import PluginManager, resource_root
from .settings import APP_NAME, APP_VERSION, Settings, app_data_dir
from .ui.main_window import MainWindow


def _install_exception_hook() -> None:
    log_path = app_data_dir() / "error.log"

    def hook(exc_type, exc_value, exc_tb):
        text = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
        try:
            with log_path.open("a", encoding="utf-8") as handle:
                handle.write(text + "\n")
        except Exception:
            pass
        try:
            sys.__stderr__.write(text)
        except Exception:
            pass

    sys.excepthook = hook


def main(argv: list[str] | None = None) -> int:
    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                "PluginForge.Workbench.1"
            )
        except Exception:
            pass
    _install_exception_hook()

    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    if sys.platform == "win32":
        # 单文件 EXE 下 QtWebEngine 的 Chromium 沙箱可能无法启动子进程。
        os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts, True)
    app = QApplication(argv if argv is not None else sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName("PluginForge 插件工坊")
    app.setOrganizationName("PluginForge")
    app.setApplicationVersion(APP_VERSION)
    app.setStyle("Fusion")
    icon_file = resource_root() / "assets" / "app.ico"
    if icon_file.exists():
        app.setWindowIcon(QIcon(str(icon_file)))
    font = QFont("Microsoft YaHei UI", 9)
    font.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
    app.setFont(font)

    paths.migrate_legacy_data()
    settings = Settings()
    manager = PluginManager(settings)
    manager.discover()
    manager.load_all()
    window = MainWindow(manager, settings)
    manager.notify = lambda message: window.statusBar().showMessage(message, 5000)
    window.show()

    if manager.last_errors:
        summary = "\n\n".join(manager.last_errors[:6])
        QTimer.singleShot(
            500,
            lambda: QMessageBox.warning(
                window,
                "部分插件加载失败",
                "以下插件未能加载，可在「插件管理」中查看详情：\n\n" + summary,
            ),
        )
    return app.exec()
