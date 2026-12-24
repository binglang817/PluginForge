"""公开插件接口。插件只需依赖本模块和 PySide6。

最小插件示例::

    from pluginforge.plugin_api import PluginBase

    class Plugin(PluginBase):
        def create_widget(self):
            ...
            return widget

        def apply_theme(self, theme):
            self.widget.setStyleSheet(theme.qss())

manifest.json::

    {
      "id": "my-plugin",
      "name": "我的插件",
      "version": "1.0.0",
      "description": "一句话简介",
      "author": "you",
      "entry": "plugin:Plugin",
      "icon": "plugin"
    }
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from PySide6.QtCore import QObject, Qt
from PySide6.QtWidgets import QFrame, QScrollArea, QVBoxLayout, QWidget

from .settings import APP_NAME, APP_VERSION, Settings, plugin_data_dir
from .theme import Theme

PLUGIN_ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{1,63}$")
ALLOWED_ICONS = {
    "wave",
    "book",
    "disc",
    "plugin",
    "sun",
    "moon",
    "settings",
    "folder",
    "plus",
    "refresh",
    "trash",
    "check",
    "close",
    "external",
    "play",
    "file",
    "spark",
    "info",
}


class PluginError(Exception):
    """插件加载/校验错误。"""


@dataclass
class PluginManifest:
    id: str
    name: str
    version: str = "1.0.0"
    description: str = ""
    author: str = ""
    entry: str = "plugin:Plugin"
    icon: str = "plugin"
    category: str = "工具"
    homepage: str = ""
    min_framework: str = "1.0.0"
    builtin: bool = False
    path: Path | None = None
    source: str = "builtin"
    error: str = ""
    enabled: bool = True

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "PluginManifest":
        if not isinstance(data, dict):
            raise PluginError("manifest 必须是 JSON 对象")
        plugin_id = str(data.get("id", "")).strip()
        if not PLUGIN_ID_RE.match(plugin_id):
            raise PluginError(
                "manifest.id 非法：只允许小写字母、数字、点、下划线和连字符，长度 2-64"
            )
        name = str(data.get("name", "")).strip()
        if not name:
            raise PluginError("manifest.name 不能为空")
        icon = str(data.get("icon", "plugin")).strip()
        if icon not in ALLOWED_ICONS:
            icon = "plugin"
        entry = str(data.get("entry", "plugin:Plugin")).strip() or "plugin:Plugin"
        if ":" not in entry:
            raise PluginError("manifest.entry 需写成 \"模块:类名\"，例如 plugin:Plugin")
        return cls(
            id=plugin_id,
            name=name,
            version=str(data.get("version", "1.0.0")),
            description=str(data.get("description", "")),
            author=str(data.get("author", "")),
            entry=entry,
            icon=icon,
            category=str(data.get("category", "工具")),
            homepage=str(data.get("homepage", "")),
            min_framework=str(data.get("min_framework", "1.0.0")),
        )

    @classmethod
    def load(cls, manifest_path: Path) -> "PluginManifest":
        try:
            raw = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
        except FileNotFoundError as exc:
            raise PluginError("缺少 manifest.json") from exc
        except json.JSONDecodeError as exc:
            raise PluginError(f"manifest.json 不是有效 JSON：{exc}") from exc
        manifest = cls.from_dict(raw)
        manifest.path = manifest_path.parent
        return manifest


class PluginContext:
    """插件与宿主之间的稳定接口。"""

    def __init__(
        self,
        manifest: PluginManifest,
        settings: Settings,
        framework_dir: Path,
        theme_getter: Callable[[], Theme],
        notify: Callable[[str], None] | None = None,
    ) -> None:
        self.manifest = manifest
        self.settings = settings
        self.framework_dir = framework_dir
        self.framework_version = APP_VERSION
        self.app_name = APP_NAME
        self.data_dir = plugin_data_dir(manifest.id)
        self.plugin_dir = manifest.path or framework_dir
        self._theme_getter = theme_getter
        self._notify = notify
        self._cleanups: list[Callable[[], None]] = []

    @property
    def theme(self) -> Theme:
        return self._theme_getter()

    @property
    def is_dark(self) -> bool:
        return self.theme.is_dark

    def notify(self, message: str) -> None:
        if self._notify:
            try:
                self._notify(message)
            except Exception:
                pass

    def log(self, message: str) -> None:
        try:
            print(f"[{self.manifest.id}] {message}", flush=True)
        except Exception:
            pass

    def register_cleanup(self, callback: Callable[[], None]) -> None:
        self._cleanups.append(callback)

    def run_cleanups(self) -> None:
        while self._cleanups:
            callback = self._cleanups.pop()
            try:
                callback()
            except Exception:
                pass

    def open_path(self, path: str | Path) -> None:
        open_path(path)


class PluginBase(QObject):
    """所有插件继承此类。继承 QObject 以确保跨线程信号回到界面线程执行。"""

    def __init__(self, context: PluginContext) -> None:
        super().__init__()
        self.ctx = context
        self.manifest = context.manifest
        self._widget: QWidget | None = None

    @property
    def widget(self) -> QWidget:
        if self._widget is None:
            self._widget = self.create_widget()
        return self._widget

    def create_widget(self) -> QWidget:
        raise NotImplementedError

    def apply_theme(self, theme: Theme) -> None:
        """主题变化时调用。默认把主题 QSS 应用到插件根部件。"""

        if self._widget is not None:
            self._widget.setPalette(theme.palette())
            self._widget.setStyleSheet(theme.qss(scope=f"PluginPage_{self.manifest.id}"))

    def activate(self) -> None:
        """插件页面被选中时调用。"""

    def deactivate(self) -> None:
        """离开插件页面时调用。"""

    def shutdown(self) -> None:
        """应用关闭或插件被卸载时调用，用于停止线程、释放资源。"""

    def status_text(self) -> str:
        return ""

    # 常用小工具 ---------------------------------------------------------
    @staticmethod
    def make_page() -> tuple[QScrollArea, QWidget, QVBoxLayout]:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        body = QWidget()
        body.setObjectName("PluginPageBody")
        layout = QVBoxLayout(body)
        layout.setContentsMargins(0, 0, 4, 18)
        layout.setSpacing(15)
        scroll.setWidget(body)
        return scroll, body, layout


def open_path(path: str | Path) -> None:
    target = Path(path)
    try:
        if not target.exists():
            target = target.parent
        if sys.platform == "win32":
            os.startfile(str(target))  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(target)])
        else:
            subprocess.Popen(["xdg-open", str(target)])
    except Exception:
        pass


def human_size(size: float | int) -> str:
    value = float(size or 0)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} TB"


def elide_middle(text: str, limit: int = 60) -> str:
    text = str(text)
    if len(text) <= limit:
        return text
    keep = max(1, (limit - 1) // 2)
    return text[:keep] + "…" + text[-keep:]
