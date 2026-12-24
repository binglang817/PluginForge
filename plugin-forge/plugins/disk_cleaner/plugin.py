from __future__ import annotations

import ctypes
import os
import shutil
import stat
import tempfile
import threading
import time
import winreg
from dataclasses import dataclass, field
from pathlib import Path

from PySide6.QtCore import QObject, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QProgressBar,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from pluginforge.icons import icon
from pluginforge.plugin_api import PluginBase
from pluginforge.theme import Theme
from pluginforge.ui_kit import Card, LogView, button, label

FILE_ATTRIBUTE_REPARSE_POINT = 0x400
DRIVE_ROOT = "C:\\"


class Cancelled(Exception):
    pass


@dataclass
class Category:
    key: str
    name: str
    description: str
    targets: list[Path] = field(default_factory=list)
    advanced: bool = False
    default_checked: bool = True
    min_age_hours: float = 0.0
    remove_root: bool = False
    action: str = "delete"


class Bridge(QObject):
    scan_done = Signal(list)
    scan_cancelled = Signal()
    clean_done = Signal(dict)
    clean_cancelled = Signal()
    progress = Signal(int, str)
    log = Signal(str)
    failed = Signal(str)


def fmt_size(value) -> str:
    size = float(value or 0)
    if size <= 0:
        return "0 B"
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024 or unit == "TB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.2f} {unit}"
        size /= 1024
    return f"{size:.2f} TB"


def _on_c(path: Path) -> bool:
    try:
        return os.path.abspath(str(path)).lower().startswith("c:\\")
    except Exception:
        return False


def _is_reparse(path: Path) -> bool:
    try:
        info = os.lstat(path)
        if stat.S_ISLNK(info.st_mode):
            return True
        return bool(getattr(info, "st_file_attributes", 0) & FILE_ATTRIBUTE_REPARSE_POINT)
    except Exception:
        return True


def _unique(paths: list[Path]) -> list[Path]:
    result: list[Path] = []
    seen: set[str] = set()
    for path in paths:
        try:
            key = os.path.normcase(os.path.abspath(str(path)))
        except Exception:
            continue
        if key not in seen:
            seen.add(key)
            result.append(path)
    return result


def _recycle_info() -> tuple[int, int]:
    if os.name != "nt":
        return 0, 0

    class SHQUERYRBINFO(ctypes.Structure):
        _fields_ = [
            ("cbSize", ctypes.c_ulong),
            ("i64Size", ctypes.c_longlong),
            ("i64NumItems", ctypes.c_longlong),
        ]

    info = SHQUERYRBINFO()
    info.cbSize = ctypes.sizeof(info)
    try:
        result = ctypes.windll.shell32.SHQueryRecycleBinW(
            ctypes.c_wchar_p(DRIVE_ROOT), ctypes.byref(info)
        )
        if result == 0:
            return int(info.i64Size), int(info.i64NumItems)
    except Exception:
        pass
    return 0, 0


def _empty_recycle() -> tuple[int, bool, str]:
    size, _count = _recycle_info()
    if os.name != "nt":
        return 0, False, "仅支持 Windows"
    try:
        ctypes.windll.shell32.SHEmptyRecycleBinW.restype = ctypes.c_long
        result = ctypes.windll.shell32.SHEmptyRecycleBinW(
            ctypes.c_void_p(0), ctypes.c_wchar_p(DRIVE_ROOT), 0x1 | 0x2 | 0x4
        )
        if result == 0:
            return size, True, ""
        return size, False, f"清空回收站返回 0x{int(result) & 0xFFFFFFFF:08X}"
    except Exception as exc:
        return size, False, str(exc)


def _find_qq_backups(roots: list[Path]) -> list[Path]:
    found: list[Path] = []
    for root in roots:
        if not root.exists() or not root.is_dir():
            continue
        base_parts = len(root.parts)
        for dirpath, dirnames, _filenames in os.walk(root, topdown=True, followlinks=False):
            current = Path(dirpath)
            depth = len(current.parts) - base_parts
            if depth >= 5:
                dirnames[:] = []
                continue
            for name in list(dirnames):
                candidate = current / name
                if name.startswith("QQ.bak-"):
                    found.append(candidate)
                    dirnames.remove(name)
                elif _is_reparse(candidate):
                    dirnames.remove(name)
    return found


def _steam_path() -> Path | None:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
            value, _ = winreg.QueryValueEx(key, "SteamPath")
        return Path(value)
    except Exception:
        return None


def browser_cache_targets() -> list[Path]:
    local = Path(os.environ.get("LOCALAPPDATA", ""))
    bases = [
        local / "Microsoft" / "Edge" / "User Data",
        local / "Google" / "Chrome" / "User Data",
        local / "BraveSoftware" / "Brave-Browser" / "User Data",
    ]
    rels = [
        "Cache",
        "Code Cache",
        "GPUCache",
        "DawnCache",
        "DawnWebGPUCache",
        "GrShaderCache",
        "ShaderCache",
        "Service Worker" / Path("CacheStorage"),
    ]
    targets: list[Path] = []
    for base in bases:
        if not base.is_dir() or _is_reparse(base):
            continue
        for profile in base.iterdir():
            if profile.name != "Default" and not profile.name.startswith("Profile "):
                continue
            if not profile.is_dir():
                continue
            for rel in rels:
                candidate = profile / rel
                if candidate.exists():
                    targets.append(candidate)
    ff_profiles = local / "Mozilla" / "Firefox" / "Profiles"
    if ff_profiles.is_dir():
        for profile in ff_profiles.iterdir():
            cache = profile / "cache2"
            if cache.is_dir():
                targets.append(cache)
    return [path for path in _unique(targets) if _on_c(path)]


def build_categories() -> list[Category]:
    profile = Path(os.environ.get("USERPROFILE", str(Path.home())))
    local = Path(os.environ.get("LOCALAPPDATA", str(profile / "AppData" / "Local")))
    roaming = Path(os.environ.get("APPDATA", str(profile / "AppData" / "Roaming")))
    program_data = Path(os.environ.get("ProgramData", r"C:\ProgramData"))

    temp_dir = Path(tempfile.gettempdir())
    if not _on_c(temp_dir):
        temp_dir = local / "Temp"

    steam = _steam_path()
    steam_targets: list[Path] = []
    steam_note = "Steam 不在 C 盘或未安装"
    if steam and _on_c(steam):
        for name in ("logs", "appcache", "htmlcache"):
            candidate = steam / name
            if candidate.is_dir():
                steam_targets.append(candidate)
        if steam_targets:
            steam_note = "Steam 日志与缓存（需关闭 Steam）"

    wps_addons = roaming / "Kingsoft" / "wps" / "addons"
    wps_cache = [
        roaming / "Kingsoft" / "office6" / "cache",
        roaming / "Kingsoft" / "wps" / "download",
    ]
    qq_temp = profile / "Documents" / "Tencent Files" / "nt_qq" / "global" / "nt_temp"
    qq_backups = _find_qq_backups(
        [
            profile / "Documents",
            profile / "Downloads",
            profile / "Desktop",
            roaming / "Tencent",
            local / "Tencent",
        ]
    )
    thumb_dir = local / "Microsoft" / "Windows" / "Explorer"
    thumb_files = _unique(list(thumb_dir.glob("thumbcache_*.db"))) if thumb_dir.is_dir() else []

    categories = [
        Category(
            "user_temp",
            "用户临时文件",
            "临时目录内容，跳过最近 24 小时修改的文件",
            [temp_dir],
            min_age_hours=24,
        ),
        Category(
            "windows_temp",
            "Windows 临时文件",
            "系统 Temp 目录，部分文件需要管理员权限",
            [Path(r"C:\Windows\Temp")],
        ),
        Category(
            "browser_cache",
            "浏览器缓存",
            "Edge / Chrome / Brave / Firefox 的缓存，需关闭浏览器",
            browser_cache_targets(),
        ),
        Category(
            "qq_temp",
            "QQ 临时缓存",
            "只清理 nt_temp，不动聊天记录和图片文件",
            [qq_temp],
        ),
        Category(
            "steam_cache",
            "Steam 日志与缓存",
            steam_note,
            steam_targets,
        ),
        Category(
            "wps_cache",
            "WPS 缓存",
            "WPS 的临时缓存目录",
            wps_cache,
        ),
        Category(
            "crash_dumps",
            "程序崩溃转储",
            "CrashDumps 目录中的转储文件",
            [local / "CrashDumps"],
        ),
        Category(
            "wer",
            "Windows 错误报告",
            "Windows Error Reporting 的历史报告",
            [
                local / "Microsoft" / "Windows" / "WER" / "ReportArchive",
                local / "Microsoft" / "Windows" / "WER" / "ReportQueue",
                program_data / "Microsoft" / "Windows" / "WER" / "ReportArchive",
                program_data / "Microsoft" / "Windows" / "WER" / "ReportQueue",
            ],
        ),
        Category(
            "thumb_cache",
            "缩略图缓存",
            "资源管理器的 thumbcache 数据库，会自动重建",
            thumb_files,
        ),
        Category(
            "qq_backup",
            "QQ 旧备份（QQ.bak-*）",
            "旧 QQ 备份目录，删除后不可恢复；默认不勾选",
            qq_backups,
            advanced=True,
            default_checked=False,
            remove_root=True,
        ),
        Category(
            "wps_addons",
            "WPS 加载项缓存",
            "加载项缓存，删除后 WPS 可能按需重新下载；默认不勾选",
            [wps_addons],
            advanced=True,
            default_checked=False,
        ),
        Category(
            "recycle_bin",
            "回收站",
            "清空 C 盘回收站，清空后不可恢复；默认不勾选",
            [],
            advanced=True,
            default_checked=False,
            action="recycle",
        ),
        Category(
            "windows_update",
            "Windows 更新下载缓存",
            "SoftwareDistribution\\Download，建议暂停更新时清理；默认不勾选",
            [Path(r"C:\Windows\SoftwareDistribution\Download")],
            advanced=True,
            default_checked=False,
        ),
    ]
    for category in categories:
        category.targets = [target for target in _unique(category.targets) if _on_c(target)]
    return categories


def scan_targets(targets: list[Path], min_age_hours: float, cancel: threading.Event) -> tuple[int, int]:
    total = 0
    files = 0
    cutoff = time.time() - min_age_hours * 3600 if min_age_hours > 0 else None
    for target in targets:
        if cancel.is_set():
            raise Cancelled()
        if _is_reparse(target):
            continue
        if target.is_file():
            try:
                info = target.lstat()
                if not stat.S_ISREG(info.st_mode):
                    continue
                if cutoff and info.st_mtime > cutoff:
                    continue
                total += info.st_size
                files += 1
            except OSError:
                continue
            continue
        if not target.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(target, topdown=True, followlinks=False):
            if cancel.is_set():
                raise Cancelled()
            current = Path(dirpath)
            dirnames[:] = [name for name in dirnames if not _is_reparse(current / name)]
            for name in filenames:
                path = current / name
                if _is_reparse(path):
                    continue
                try:
                    info = path.lstat()
                    if not stat.S_ISREG(info.st_mode):
                        continue
                    if cutoff and info.st_mtime > cutoff:
                        continue
                    total += info.st_size
                    files += 1
                except OSError:
                    continue
    return total, files


def _unlink_force(path: Path) -> None:
    try:
        path.unlink()
    except PermissionError:
        os.chmod(path, stat.S_IWRITE)
        path.unlink()


def delete_target(
    target: Path,
    min_age_hours: float,
    remove_root: bool,
    cancel: threading.Event,
    log,
) -> tuple[int, int, int]:
    freed = 0
    deleted = 0
    skipped = 0
    cutoff = time.time() - min_age_hours * 3600 if min_age_hours > 0 else None
    errors: list[str] = []

    def fail(path: Path, exc: Exception) -> None:
        nonlocal skipped
        skipped += 1
        if len(errors) < 3:
            errors.append(f"{path.name}: {type(exc).__name__}")

    if _is_reparse(target):
        return 0, 0, 0
    if target.is_file():
        try:
            info = target.lstat()
            if cutoff and info.st_mtime > cutoff:
                return 0, 0, 0
            _unlink_force(target)
            return info.st_size, 1, 0
        except OSError:
            return 0, 0, 1
    if not target.is_dir():
        return 0, 0, 0

    for dirpath, dirnames, filenames in os.walk(target, topdown=False, followlinks=False):
        if cancel.is_set():
            raise Cancelled()
        current = Path(dirpath)
        dirnames[:] = [name for name in dirnames if not _is_reparse(current / name)]
        for name in filenames:
            path = current / name
            if _is_reparse(path):
                continue
            try:
                info = path.lstat()
                if not stat.S_ISREG(info.st_mode):
                    continue
                if cutoff and info.st_mtime > cutoff:
                    continue
                _unlink_force(path)
                freed += info.st_size
                deleted += 1
            except OSError as exc:
                fail(path, exc)
        if current == target and not remove_root:
            continue
        try:
            current.rmdir()
        except OSError:
            pass
    if errors and log:
        for error in errors:
            log(f"  · 跳过（占用/权限）：{error}")
    return freed, deleted, skipped


def scan_categories(categories: list[Category], cancel: threading.Event) -> list[dict]:
    results: list[dict] = []
    for category in categories:
        if cancel.is_set():
            raise Cancelled()
        total = 0
        files = 0
        exists = False
        if category.action == "recycle":
            total, files = _recycle_info()
            exists = files > 0
        elif category.targets:
            exists = any(target.exists() for target in category.targets)
            total, files = scan_targets(category.targets, category.min_age_hours, cancel)
        results.append(
            {
                "key": category.key,
                "name": category.name,
                "description": category.description,
                "size": total,
                "files": files,
                "exists": exists,
                "advanced": category.advanced,
                "default_checked": category.default_checked,
                "action": category.action,
                "paths": [str(target) for target in category.targets],
            }
        )
    return results


def clean_categories(
    categories: list[Category],
    selected: set[str],
    cancel: threading.Event,
    bridge: Bridge,
) -> tuple[int, int, int, bool]:
    chosen = [category for category in categories if category.key in selected]
    total = len(chosen)
    freed = 0
    deleted = 0
    skipped = 0
    for index, category in enumerate(chosen):
        if cancel.is_set():
            return freed, deleted, skipped, True
        bridge.progress.emit(
            int(index / max(1, total) * 100), f"正在清理：{category.name}"
        )
        bridge.log.emit(f"清理：{category.name}")
        if category.action == "recycle":
            amount, ok, error = _empty_recycle()
            if ok:
                freed += amount
                bridge.log.emit(f"  已清空回收站（{fmt_size(amount)}）")
            else:
                bridge.log.emit(f"  回收站清理失败：{error}")
            continue
        for target in category.targets:
            if cancel.is_set():
                return freed, deleted, skipped, True
            try:
                got, count, bad = delete_target(
                    target,
                    category.min_age_hours,
                    category.remove_root,
                    cancel,
                    lambda message: bridge.log.emit(message),
                )
                freed += got
                deleted += count
                skipped += bad
            except Cancelled:
                return freed, deleted, skipped, True
            except Exception as exc:
                bridge.log.emit(f"  · 处理 {target} 失败：{type(exc).__name__}: {exc}")
        bridge.log.emit(
            f"  完成：删除 {fmt_size(freed)}（累计）"
        )
    bridge.progress.emit(100, "清理完成")
    return freed, deleted, skipped, False


class Plugin(PluginBase):
    def __init__(self, context) -> None:
        super().__init__(context)
        self._theme = context.theme
        self._alive = True
        self.busy: str | None = None
        self.scanned = False
        self.results: list[dict] = []
        self.cancel_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._populating = False
        self._bridge = Bridge()
        self._bridge.scan_done.connect(self._on_scan_done)
        self._bridge.scan_cancelled.connect(self._on_scan_cancelled)
        self._bridge.clean_done.connect(self._on_clean_done)
        self._bridge.clean_cancelled.connect(self._on_clean_cancelled)
        self._bridge.progress.connect(self._on_progress)
        self._bridge.log.connect(self._on_log)
        self._bridge.failed.connect(self._on_failed)
        self._build()
        QTimer.singleShot(250, self._start_scan)

    def create_widget(self):
        return self.page

    # ------------------------------------------------------------------ build
    def _build(self) -> None:
        self.page, body, layout = self.make_page()
        theme = self._theme

        self.summary_card = Card("C 盘空间", "只清理白名单内的缓存和临时文件，不触碰用户文档", "disc")
        layout.addWidget(self.summary_card)
        top = QHBoxLayout()
        top.setSpacing(12)
        left = QVBoxLayout()
        left.setSpacing(3)
        self.free_label = label("正在读取磁盘信息…", "h1")
        self.usage_label = label("", "muted")
        left.addWidget(self.free_label)
        left.addWidget(self.usage_label)
        top.addLayout(left, 1)
        self.scan_btn = button("开始扫描", theme, "primary", "refresh")
        self.scan_btn.clicked.connect(self._start_scan)
        top.addWidget(self.scan_btn)
        self.stop_btn = button("停止", theme, "secondary", "stop")
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self._stop)
        top.addWidget(self.stop_btn)
        self.clean_btn = button("清理选中", theme, "danger", "trash")
        self.clean_btn.setEnabled(False)
        self.clean_btn.clicked.connect(self._clean_selected)
        top.addWidget(self.clean_btn)
        self.summary_card.add(top)
        self.usage_bar = QProgressBar()
        self.usage_bar.setRange(0, 1000)
        self.usage_bar.setTextVisible(False)
        self.summary_card.add(self.usage_bar)
        self.selected_label = label("尚未扫描", "caption")
        self.summary_card.add(self.selected_label)
        self.task_bar = QProgressBar()
        self.task_bar.setRange(0, 100)
        self.task_bar.setTextVisible(False)
        self.task_bar.hide()
        self.summary_card.add(self.task_bar)
        self.stage_label = label("", "muted")
        self.stage_label.setWordWrap(True)
        self.stage_label.hide()
        self.summary_card.add(self.stage_label)

        self.table_card = Card("清理项目", "勾选要清理的类别；高级项默认不勾选", "file")
        layout.addWidget(self.table_card, 1)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["", "类别", "大小", "文件数", "说明"])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setShowGrid(False)
        self.table.setMinimumHeight(360)
        self.table.itemChanged.connect(self._selection_changed)
        header = self.table.horizontalHeader()
        header.setStretchLastSection(True)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.table.setColumnWidth(0, 38)
        self.table.setColumnWidth(1, 190)
        self.table.setColumnWidth(2, 92)
        self.table.setColumnWidth(3, 72)
        self.table_card.add(self.table)
        footer = QHBoxLayout()
        footer.setSpacing(8)
        self.safe_btn = button("全选安全项", theme, "ghost")
        self.safe_btn.clicked.connect(self._select_safe)
        footer.addWidget(self.safe_btn)
        self.none_btn = button("全不选", theme, "ghost")
        self.none_btn.clicked.connect(self._select_none)
        footer.addWidget(self.none_btn)
        footer.addStretch(1)
        foot_note = label("删除为直接删除，不经过回收站；清理前请关闭浏览器 / QQ / WPS / Steam。", "caption")
        foot_note.setWordWrap(True)
        foot_note.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        footer.addWidget(foot_note, 1)
        self.table_card.add(footer)

        self.log_card = Card("日志", "扫描与清理记录", "file")
        layout.addWidget(self.log_card)
        self.log = LogView(min_height=118)
        self.log_card.add(self.log)

        self._refresh_drive()

    # ------------------------------------------------------------------ drive
    def _refresh_drive(self) -> None:
        try:
            usage = shutil.disk_usage(DRIVE_ROOT)
            free = usage.free
            total = usage.total
            used = usage.used
            self.free_label.setText(f"C: 可用 {fmt_size(free)}")
            self.usage_label.setText(
                f"共 {fmt_size(total)}，已用 {fmt_size(used)}（{used / total * 100:.1f}%）"
            )
            self.usage_bar.setValue(int(used / total * 1000) if total else 0)
        except Exception as exc:
            self.free_label.setText("无法读取 C 盘空间")
            self.usage_label.setText(str(exc))

    # ------------------------------------------------------------------ table
    def _populate(self, results: list[dict]) -> None:
        self._populating = True
        self.table.setRowCount(0)
        for row, item in enumerate(results):
            self.table.insertRow(row)
            self.table.setRowHeight(row, 38)
            check = QTableWidgetItem()
            check.setData(Qt.ItemDataRole.UserRole, item["key"])
            check.setFlags(Qt.ItemFlag.ItemIsSelectable)
            if item["exists"]:
                check.setFlags(
                    check.flags()
                    | Qt.ItemFlag.ItemIsEnabled
                    | Qt.ItemFlag.ItemIsUserCheckable
                )
                check.setCheckState(
                    Qt.CheckState.Checked
                    if item["default_checked"]
                    else Qt.CheckState.Unchecked
                )
            self.table.setItem(row, 0, check)

            name = QTableWidgetItem(("⚠ " if item["advanced"] else "") + item["name"])
            name.setToolTip("\n".join(item["paths"]) or item["description"])
            self.table.setItem(row, 1, name)
            size = QTableWidgetItem(fmt_size(item["size"]) if item["exists"] else "未检测到")
            size.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.table.setItem(row, 2, size)
            count = QTableWidgetItem(str(item["files"]) if item["exists"] else "—")
            count.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.table.setItem(row, 3, count)
            desc = QTableWidgetItem(item["description"])
            desc.setToolTip(item["description"])
            self.table.setItem(row, 4, desc)
            if not item["exists"]:
                for col in range(5):
                    cell = self.table.item(row, col)
                    if cell:
                        cell.setFlags(cell.flags() & ~Qt.ItemFlag.ItemIsEnabled & ~Qt.ItemFlag.ItemIsSelectable)
        self._populating = False
        self._color_rows()
        self._selection_changed()

    def _color_rows(self) -> None:
        if not self.table.rowCount():
            return
        for row, item in enumerate(self.results):
            advanced = bool(item.get("advanced"))
            exists = bool(item.get("exists"))
            for col in range(1, 5):
                cell = self.table.item(row, col)
                if cell is None:
                    continue
                if not exists:
                    cell.setForeground(QBrush(QColor(self._theme.faint)))
                elif advanced:
                    cell.setForeground(QBrush(QColor(self._theme.warning)))
                else:
                    cell.setForeground(QBrush(QColor(self._theme.text)))

    def _selected_keys(self) -> list[str]:
        keys: list[str] = []
        for row in range(self.table.rowCount()):
            cell = self.table.item(row, 0)
            if cell is not None and cell.checkState() == Qt.CheckState.Checked:
                keys.append(str(cell.data(Qt.ItemDataRole.UserRole)))
        return keys

    def _selected_size(self, keys: list[str]) -> int:
        wanted = set(keys)
        return sum(item["size"] for item in self.results if item["key"] in wanted)

    def _selection_changed(self, *_args) -> None:
        if self._populating:
            return
        keys = self._selected_keys()
        total = self._selected_size(keys)
        self.selected_label.setText(
            f"已选 {len(keys)} 项，约 {fmt_size(total)}"
            if self.scanned
            else "尚未扫描"
        )
        self.clean_btn.setEnabled(self.busy is None and self.scanned and bool(keys))

    def _select_safe(self) -> None:
        self._set_checks(lambda item: bool(item["exists"]) and not item["advanced"])

    def _select_none(self) -> None:
        self._set_checks(lambda item: False)

    def _set_checks(self, predicate) -> None:
        self._populating = True
        for row, item in enumerate(self.results):
            cell = self.table.item(row, 0)
            if cell is None or not item["exists"]:
                continue
            cell.setCheckState(
                Qt.CheckState.Checked if predicate(item) else Qt.CheckState.Unchecked
            )
        self._populating = False
        self._selection_changed()

    # ------------------------------------------------------------------ scan
    def _set_busy(self, kind: str | None) -> None:
        self.busy = kind
        if kind is None:
            self.scan_btn.setEnabled(True)
            self.scan_btn.setText("重新扫描" if self.scanned else "开始扫描")
            self.clean_btn.setEnabled(self.scanned and bool(self._selected_keys()))
            self.clean_btn.setText("清理选中")
            self.stop_btn.setEnabled(False)
            self.table.setEnabled(True)
            self.safe_btn.setEnabled(True)
            self.none_btn.setEnabled(True)
            self.task_bar.hide()
            self.stage_label.hide()
        elif kind == "scan":
            self.scan_btn.setEnabled(False)
            self.scan_btn.setText("扫描中…")
            self.clean_btn.setEnabled(False)
            self.stop_btn.setEnabled(True)
            self.table.setEnabled(False)
            self.safe_btn.setEnabled(False)
            self.none_btn.setEnabled(False)
            self.task_bar.setRange(0, 0)
            self.task_bar.show()
            self.stage_label.setText("正在扫描 C 盘清理项…")
            self.stage_label.show()
        else:
            self.scan_btn.setEnabled(False)
            self.clean_btn.setEnabled(False)
            self.clean_btn.setText("清理中…")
            self.stop_btn.setEnabled(True)
            self.table.setEnabled(False)
            self.safe_btn.setEnabled(False)
            self.none_btn.setEnabled(False)
            self.task_bar.setRange(0, 100)
            self.task_bar.setValue(0)
            self.task_bar.show()
            self.stage_label.setText("正在清理…")
            self.stage_label.show()

    def _start_scan(self) -> None:
        if self.busy:
            return
        self.cancel_event = threading.Event()
        cancel = self.cancel_event
        self._set_busy("scan")
        self.log.append_line("开始扫描 C 盘清理项…")
        bridge = self._bridge
        alive = lambda: self._alive

        def work() -> None:
            try:
                categories = build_categories()
                results = scan_categories(categories, cancel)
            except Cancelled:
                if alive():
                    bridge.scan_cancelled.emit()
            except Exception as exc:
                if alive():
                    bridge.failed.emit(f"扫描失败：{type(exc).__name__}: {exc}")
            else:
                if alive():
                    bridge.scan_done.emit(results)

        self._thread = threading.Thread(target=work, daemon=True)
        self._thread.start()

    def _on_scan_done(self, results: list[dict]) -> None:
        self.results = results
        self.scanned = True
        self._populate(results)
        self._set_busy(None)
        self._refresh_drive()
        total = sum(item["size"] for item in results if item["exists"])
        self.log.append_line(
            f"扫描完成：{sum(1 for item in results if item['exists'])} 个类别有可清理内容，共 {fmt_size(total)}"
        )
        self.stage_label.hide()
        self.task_bar.hide()

    def _on_scan_cancelled(self) -> None:
        self._set_busy(None)
        self.log.append_line("扫描已停止。")

    # ----------------------------------------------------------------- clean
    def _clean_selected(self) -> None:
        if self.busy or not self.scanned:
            return
        keys = self._selected_keys()
        if not keys:
            QMessageBox.information(self.page, "未选择项目", "请先勾选要清理的类别。")
            return
        wanted = set(keys)
        chosen = [item for item in self.results if item["key"] in wanted]
        total = sum(item["size"] for item in chosen)
        lines = "\n".join(
            f"· {item['name']}：{fmt_size(item['size'])}（{item['files']} 个文件）"
            for item in chosen
        )
        box = QMessageBox(self.page)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle("确认清理")
        box.setText(f"将永久删除 {len(chosen)} 个类别，约 {fmt_size(total)}，无法恢复。")
        box.setInformativeText(
            "清理前请关闭浏览器、QQ、WPS、Steam 等程序，否则被占用的文件会跳过。\n"
            "高级项（QQ 旧备份、WPS 加载项、回收站、Windows 更新缓存）风险更高，请确认后再继续。"
        )
        box.setDetailedText(lines)
        box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        box.setDefaultButton(QMessageBox.StandardButton.No)
        if box.exec() != QMessageBox.StandardButton.Yes:
            return
        self.cancel_event = threading.Event()
        cancel = self.cancel_event
        self._set_busy("clean")
        self.log.append_line(f"开始清理 {len(chosen)} 项，共 {fmt_size(total)}")
        bridge = self._bridge
        alive = lambda: self._alive
        selected = set(keys)

        def work() -> None:
            try:
                categories = build_categories()
                freed, deleted, skipped, cancelled = clean_categories(
                    categories, selected, cancel, bridge
                )
            except Exception as exc:
                if alive():
                    bridge.failed.emit(f"清理失败：{type(exc).__name__}: {exc}")
            else:
                if alive():
                    if cancelled:
                        bridge.clean_cancelled.emit()
                    else:
                        bridge.clean_done.emit(
                            {"freed": freed, "deleted": deleted, "skipped": skipped}
                        )

        self._thread = threading.Thread(target=work, daemon=True)
        self._thread.start()

    def _on_clean_done(self, result: dict) -> None:
        self._set_busy(None)
        self.log.append_line(
            f"清理完成：释放 {fmt_size(result.get('freed', 0))}，删除 {result.get('deleted', 0)} 个文件，跳过 {result.get('skipped', 0)} 个"
        )
        self._refresh_drive()
        self.stage_label.setText("清理完成，正在刷新扫描结果…")
        self.stage_label.show()
        QTimer.singleShot(600, self._start_scan)

    def _on_clean_cancelled(self) -> None:
        self._set_busy(None)
        self.log.append_line("清理已停止，已删除的文件不会恢复。")
        self._refresh_drive()

    # ------------------------------------------------------------------ events
    def _stop(self) -> None:
        if self.busy:
            self.cancel_event.set()
            self.stage_label.setText("正在停止…")
            self.stop_btn.setEnabled(False)

    def _on_progress(self, value: int, text: str) -> None:
        self.task_bar.setValue(max(0, min(100, value)))
        self.stage_label.setText(text)

    def _on_log(self, message: str) -> None:
        if self._alive:
            self.log.append_line(message)

    def _on_failed(self, message: str) -> None:
        self._set_busy(None)
        self.log.append_line(f"错误：{message}")
        QMessageBox.warning(self.page, "清理失败", message)

    # ------------------------------------------------------------------ theme
    def apply_theme(self, theme: Theme) -> None:
        self._theme = theme
        if getattr(self, "page", None) is None:
            return
        self.page.setPalette(theme.palette())
        self.page.setStyleSheet(theme.qss(scope=f"PluginPage_{self.manifest.id}"))
        for card in (self.summary_card, self.table_card, self.log_card):
            card.apply_theme(theme)
        self.scan_btn.setIcon(icon("refresh", theme.on_accent, 32))
        self.stop_btn.setIcon(icon("stop", theme.text, 32))
        self.clean_btn.setIcon(icon("trash", theme.danger, 32))
        for widget in (self.scan_btn, self.stop_btn, self.clean_btn):
            widget.setIconSize(QSize(16, 16))
        self._color_rows()

    def shutdown(self) -> None:
        self._alive = False
        self.cancel_event.set()
