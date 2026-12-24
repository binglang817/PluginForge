"""轻量 JSON 配置存储。"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any

from .paths import (
    APP_NAME,
    app_data_dir,
    plugin_data_dir,
    user_plugins_dir,
)

APP_VERSION = "1.2.0"


class Settings:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or (app_data_dir() / "settings.json")
        self.data: dict[str, Any] = {
            "schema": 1,
            "theme_mode": "dark",
            "plugin_themes": {},
            "disabled_plugins": [],
            "last_plugin": "",
            "window_geometry": "",
        }
        self.load()

    def load(self) -> None:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8-sig"))
            if isinstance(raw, dict):
                # 插件会把自己的命名空间键（例如 audio.output_dir）写进同一份配置，
                # 因此这里接受全部键，而不是只接受框架默认键。
                for key, value in raw.items():
                    self.data[key] = value
        except Exception:
            pass
        # Zui 原版只有深色主题；旧版本保存的浅色/跟随系统设置自动迁移为深色。
        self.data["theme_mode"] = "dark"
        self.data["plugin_themes"] = {}
        if not isinstance(self.data.get("disabled_plugins"), list):
            self.data["disabled_plugins"] = []

    def save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            fd, temp_name = tempfile.mkstemp(
                prefix="settings-", suffix=".tmp", dir=str(self.path.parent)
            )
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(self.data, handle, ensure_ascii=False, indent=2)
            os.replace(temp_name, self.path)
        except Exception:
            pass

    def get(self, key: str, default: Any = None) -> Any:
        return self.data.get(key, default)

    def set(self, key: str, value: Any, save: bool = True) -> None:
        self.data[key] = value
        if save:
            self.save()

    # ---- 插件主题（原版 Zui 固定深色）----
    def plugin_theme(self, plugin_id: str) -> str:
        return "dark"

    def set_plugin_theme(self, plugin_id: str, mode: str) -> None:
        self.data["plugin_themes"] = {}
        self.save()

    # ---- 插件启用状态 ----
    def is_enabled(self, plugin_id: str) -> bool:
        return plugin_id not in set(self.data.get("disabled_plugins", []))

    def set_enabled(self, plugin_id: str, enabled: bool) -> None:
        disabled = set(self.data.get("disabled_plugins", []))
        if enabled:
            disabled.discard(plugin_id)
        else:
            disabled.add(plugin_id)
        self.data["disabled_plugins"] = sorted(disabled)
        self.save()
