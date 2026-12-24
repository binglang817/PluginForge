"""集中管理发布版的程序目录、可写数据目录与旧配置迁移。"""
from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

APP_NAME = "PluginForge"


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def release_root() -> Path:
    """程序安装目录：源码运行时是项目根，打包后是 EXE 所在目录。"""
    if is_frozen():
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    return Path(__file__).resolve().parent.parent


def resource_root() -> Path:
    return release_root()


def legacy_data_dir() -> Path:
    """旧版单文件 EXE 使用过的 %APPDATA%\\PluginForge。"""
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / APP_NAME


def app_data_dir() -> Path:
    """发布版把配置、日志、用户插件和缓存都放在安装目录的 data 下。"""
    path = release_root() / "data" if is_frozen() else legacy_data_dir()
    path.mkdir(parents=True, exist_ok=True)
    return path


def cache_dir() -> Path:
    path = app_data_dir() / "cache"
    path.mkdir(parents=True, exist_ok=True)
    return path


def webengine_cache_dir() -> Path:
    path = cache_dir() / "webengine-cache"
    path.mkdir(parents=True, exist_ok=True)
    return path


def webengine_storage_dir() -> Path:
    path = cache_dir() / "webengine-storage"
    path.mkdir(parents=True, exist_ok=True)
    return path


def runtime_dir() -> Path:
    return release_root() / "runtime"


def user_plugins_dir() -> Path:
    path = app_data_dir() / "plugins"
    path.mkdir(parents=True, exist_ok=True)
    return path


def plugin_data_dir(plugin_id: str) -> Path:
    safe = "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in plugin_id)
    path = app_data_dir() / "plugin-data" / safe
    path.mkdir(parents=True, exist_ok=True)
    return path


def migrate_legacy_data() -> bool:
    """首次运行 E 盘目录版时，把旧 C 盘 AppData 里的配置和用户插件搬过来。"""
    if not is_frozen():
        return False
    target = release_root() / "data"
    legacy = legacy_data_dir()
    try:
        if legacy.resolve() == target.resolve() or not legacy.exists():
            return False
    except OSError:
        return False
    target.mkdir(parents=True, exist_ok=True)
    copied = False
    legacy_settings = legacy / "settings.json"
    if legacy_settings.exists() and not (target / "settings.json").exists():
        shutil.copy2(legacy_settings, target / "settings.json")
        copied = True
    for name in ("plugins", "plugin-data"):
        source = legacy / name
        destination = target / name
        if source.is_dir() and not destination.exists():
            shutil.copytree(source, destination)
            copied = True
    try:
        (target / ".legacy-migrated").write_text(
            "Migrated from %APPDATA%\\PluginForge\n", encoding="utf-8"
        )
    except OSError:
        pass
    return copied
