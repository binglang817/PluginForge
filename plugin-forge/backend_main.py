"""PluginForge Electron 版的无界面 Python 后端入口。"""
from __future__ import annotations

import sys
from pathlib import Path

if getattr(sys, "frozen", False):
    sys.path.insert(0, str(Path(sys._MEIPASS)))
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from pluginforge.backend_server import run_backend

if __name__ == "__main__":
    raise SystemExit(run_backend(sys.argv))
