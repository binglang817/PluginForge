"""插件发现、导入、加载与主题分发。"""
from __future__ import annotations

import ast
import importlib.util
import inspect
import json
import os
import re
import shutil
import sys
import tempfile
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from PySide6.QtWidgets import QWidget

from .plugin_api import (
    PluginBase,
    PluginContext,
    PluginError,
    PluginManifest,
    PLUGIN_ID_RE,
)
from .paths import resource_root, user_plugins_dir
from .settings import APP_NAME, Settings
from .theme import Theme, resolve_mode, theme_for


def builtin_plugins_dir() -> Path:
    return resource_root() / "plugins"


@dataclass
class PluginRecord:
    manifest: PluginManifest
    path: Path
    builtin: bool = False
    error: str = ""
    loaded: PluginBase | None = field(default=None, repr=False)


class PluginManager:
    def __init__(self, settings: Settings, notify=None) -> None:
        self.settings = settings
        self.notify = notify
        self.records: list[PluginRecord] = []
        self.loaded: dict[str, PluginBase] = {}
        self.global_mode = "dark"
        self._load_counter = 0
        self._framework_dir = resource_root()
        self.last_errors: list[str] = []

    # ------------------------------------------------------------------ theme
    def effective_mode(self, plugin_id: str) -> str:
        return "dark"

    def effective_theme(self, plugin_id: str) -> Theme:
        return theme_for("dark")

    def global_theme(self) -> Theme:
        return theme_for("dark")

    def is_overridden(self, plugin_id: str) -> bool:
        return False

    def set_global_mode(self, mode: str) -> None:
        self.global_mode = "dark"
        self.settings.set("theme_mode", "dark")
        self.settings.data["plugin_themes"] = {}
        self.settings.save()
        for plugin_id, plugin in self.loaded.items():
            plugin.apply_theme(self.effective_theme(plugin_id))

    def apply_all_themes(self) -> None:
        for plugin_id, plugin in self.loaded.items():
            try:
                plugin.apply_theme(self.effective_theme(plugin_id))
            except Exception as exc:
                self.notify and self.notify(f"{plugin_id} 应用主题失败：{exc}")

    # --------------------------------------------------------------- discovery
    def discover(self) -> None:
        self.records = []
        seen: set[str] = set()
        for directory, builtin in (
            (builtin_plugins_dir(), True),
            (user_plugins_dir(), False),
        ):
            if not directory.exists():
                continue
            for entry in sorted(directory.iterdir(), key=lambda p: p.name.lower()):
                if not entry.is_dir() or entry.name.startswith((".", "_")):
                    continue
                record = self._read_record(entry, builtin)
                if record.manifest.id in seen:
                    record.error = f"插件 ID 与已发现的插件重复：{record.manifest.id}"
                else:
                    seen.add(record.manifest.id)
                self.records.append(record)

    def _read_record(self, path: Path, builtin: bool) -> PluginRecord:
        manifest_path = path / "manifest.json"
        try:
            manifest = PluginManifest.load(manifest_path)
            manifest.builtin = builtin
            manifest.path = path
            manifest.source = "builtin" if builtin else "user"
            manifest.enabled = self.settings.is_enabled(manifest.id)
            return PluginRecord(manifest=manifest, path=path, builtin=builtin)
        except Exception as exc:
            fallback_id = re.sub(r"[^a-z0-9._-]+", "-", path.name.lower()).strip("-")
            if not PLUGIN_ID_RE.match(fallback_id or "broken"):
                fallback_id = "broken-plugin"
            manifest = PluginManifest(
                id=fallback_id,
                name=path.name,
                description="插件清单损坏，无法加载。",
                builtin=builtin,
                path=path,
                source="builtin" if builtin else "user",
                enabled=False,
            )
            return PluginRecord(
                manifest=manifest,
                path=path,
                builtin=builtin,
                error=str(exc),
            )

    # ----------------------------------------------------------------- loading
    def load_all(self) -> None:
        self.last_errors = []
        for record in self.records:
            if record.error:
                continue
            if not self.settings.is_enabled(record.manifest.id):
                continue
            try:
                self._load_one(record)
            except Exception as exc:
                record.error = str(exc)
                self.last_errors.append(f"{record.manifest.name}：{exc}")

    def _load_one(self, record: PluginRecord) -> None:
        manifest = record.manifest
        module_name, _, class_name = manifest.entry.partition(":")
        module_name = module_name.strip()
        class_name = class_name.strip() or "Plugin"
        relative = Path(*module_name.split("."))
        module_path = record.path / relative.with_suffix(".py")
        package_path = record.path / relative / "__init__.py"
        if package_path.exists():
            module_path = package_path
        if not module_path.exists():
            raise PluginError(f"找不到入口模块：{module_path.name}")

        self._load_counter += 1
        safe_id = re.sub(r"[^a-zA-Z0-9_]", "_", manifest.id)
        unique_name = f"pluginforge_user_{safe_id}_{self._load_counter}"
        plugin_dir_str = str(record.path)
        if plugin_dir_str not in sys.path:
            sys.path.insert(0, plugin_dir_str)

        spec = importlib.util.spec_from_file_location(
            unique_name,
            module_path,
            submodule_search_locations=[str(module_path.parent)]
            if module_path.name == "__init__.py"
            else None,
        )
        if spec is None or spec.loader is None:
            raise PluginError("无法创建模块加载器")
        module = importlib.util.module_from_spec(spec)
        sys.modules[unique_name] = module
        try:
            spec.loader.exec_module(module)
        except Exception:
            sys.modules.pop(unique_name, None)
            raise
        plugin_class = getattr(module, class_name, None)
        if plugin_class is None:
            raise PluginError(f"入口模块中没有找到类 {class_name}")
        if not inspect.isclass(plugin_class) or not issubclass(plugin_class, PluginBase):
            raise PluginError(f"{class_name} 必须继承 pluginforge.plugin_api.PluginBase")

        context = PluginContext(
            manifest=manifest,
            settings=self.settings,
            framework_dir=self._framework_dir,
            theme_getter=lambda: self.effective_theme(manifest.id),
            notify=self.notify,
        )
        plugin = plugin_class(context)
        widget = plugin.widget
        if not isinstance(widget, QWidget):
            raise PluginError("create_widget() 必须返回 QWidget")
        widget.setObjectName(f"PluginPage_{manifest.id}")
        record.loaded = plugin
        self.loaded[manifest.id] = plugin
        try:
            plugin.apply_theme(self.effective_theme(manifest.id))
        except Exception:
            pass

    def load_widget(self, plugin_id: str) -> QWidget | None:
        plugin = self.loaded.get(plugin_id)
        return plugin.widget if plugin else None

    # --------------------------------------------------------------- lifecycle
    def shutdown(self) -> None:
        for plugin in list(self.loaded.values()):
            try:
                plugin.shutdown()
                plugin.ctx.run_cleanups()
            except Exception:
                pass
        self.loaded.clear()

    def reload(self) -> None:
        self.shutdown()
        self.discover()
        self.load_all()

    # ------------------------------------------------------------------ import
    def install(self, source: str | Path) -> PluginManifest:
        src = Path(source).expanduser()
        if not src.exists():
            raise PluginError("所选插件路径不存在")
        staging = Path(tempfile.mkdtemp(prefix="pluginforge-import-"))
        try:
            prepared = self._prepare_source(src, staging)
            manifest = PluginManifest.load(prepared / "manifest.json")
            manifest.path = prepared
            if manifest.builtin:
                raise PluginError("不能覆盖内置插件")
            existing = {r.manifest.id for r in self.records}
            if manifest.id in existing:
                raise PluginError(f"插件 {manifest.id} 已安装，请先移除旧版本")
            target = user_plugins_dir() / manifest.id
            if target.exists():
                raise PluginError(f"目标目录已存在：{target}")
            shutil.copytree(
                prepared,
                target,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".git", ".venv"),
            )
            manifest.path = target
            return manifest
        finally:
            shutil.rmtree(staging, ignore_errors=True)

    def _prepare_source(self, src: Path, staging: Path) -> Path:
        work = staging / "work"
        work.mkdir(parents=True, exist_ok=True)
        if src.is_dir():
            candidate = src
            if not (candidate / "manifest.json").exists():
                children = [p for p in candidate.iterdir() if p.is_dir()]
                if len(children) == 1 and (children[0] / "manifest.json").exists():
                    candidate = children[0]
                elif any(candidate.glob("*.py")):
                    return self._prepare_single_py(next(candidate.glob("*.py")), work)
            if not (candidate / "manifest.json").exists():
                raise PluginError("插件文件夹中缺少 manifest.json")
            shutil.copytree(
                candidate,
                work / "plugin",
                dirs_exist_ok=True,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".git", ".venv"),
            )
            return work / "plugin"

        if src.suffix.lower() == ".py":
            return self._prepare_single_py(src, work)

        if src.suffix.lower() != ".zip":
            raise PluginError("只支持 .zip 插件包、.py 单文件插件或插件文件夹")

        extract = staging / "extract"
        extract.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(src) as archive:
            for member in archive.infolist():
                name = member.filename
                if name.startswith("/") or ".." in Path(name).parts:
                    raise PluginError(f"插件包包含非法路径：{name}")
                target = (extract / name).resolve()
                if not str(target).startswith(str(extract.resolve())):
                    raise PluginError(f"插件包包含非法路径：{name}")
                archive.extract(member, extract)
        root = extract
        if not (root / "manifest.json").exists():
            dirs = [p for p in root.iterdir() if p.is_dir()]
            if len(dirs) == 1:
                root = dirs[0]
        if not (root / "manifest.json").exists():
            raise PluginError("压缩包根目录缺少 manifest.json")
        shutil.copytree(
            root,
            work / "plugin",
            dirs_exist_ok=True,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".git", ".venv"),
        )
        return work / "plugin"

    def _prepare_single_py(self, source: Path, work: Path) -> Path:
        try:
            tree = ast.parse(source.read_text(encoding="utf-8-sig"))
        except Exception as exc:
            raise PluginError(f"无法读取 Python 插件：{exc}") from exc
        meta: dict[str, Any] | None = None
        for node in tree.body:
            if isinstance(node, (ast.Assign, ast.AnnAssign)):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                if any(isinstance(t, ast.Name) and t.id == "PLUGIN_MANIFEST" for t in targets):
                    try:
                        meta = ast.literal_eval(node.value)
                    except Exception as exc:
                        raise PluginError("PLUGIN_MANIFEST 必须是可静态解析的字典") from exc
                    break
        if not isinstance(meta, dict):
            raise PluginError(
                "单文件插件需要在模块顶层定义 PLUGIN_MANIFEST = {...} 字典"
            )
        manifest = PluginManifest.from_dict(meta)
        target = work / "plugin"
        target.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target / "plugin.py")
        (target / "manifest.json").write_text(
            json.dumps(
                {
                    **meta,
                    "id": manifest.id,
                    "name": manifest.name,
                    "entry": meta.get("entry", "plugin:Plugin"),
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        return target

    def remove(self, plugin_id: str) -> None:
        record = next((r for r in self.records if r.manifest.id == plugin_id), None)
        if record is None:
            raise PluginError("找不到该插件")
        if record.builtin:
            raise PluginError("内置插件不能移除，可以停用")
        target = (user_plugins_dir() / record.manifest.id).resolve()
        root = user_plugins_dir().resolve()
        if root not in target.parents:
            raise PluginError("拒绝删除插件目录之外的路径")
        plugin = self.loaded.pop(plugin_id, None)
        if plugin:
            try:
                plugin.shutdown()
                plugin.ctx.run_cleanups()
            except Exception:
                pass
        shutil.rmtree(target, ignore_errors=False)

    def set_enabled(self, plugin_id: str, enabled: bool) -> None:
        self.settings.set_enabled(plugin_id, enabled)

    def set_plugin_theme(self, plugin_id: str, mode: str) -> None:
        self.settings.set_plugin_theme(plugin_id, mode)
        plugin = self.loaded.get(plugin_id)
        if plugin:
            plugin.apply_theme(self.effective_theme(plugin_id))
