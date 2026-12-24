from __future__ import annotations

import sys
import tempfile
from pathlib import Path

if getattr(sys, "frozen", False):
    base = Path(sys._MEIPASS)
    sys.path.insert(0, str(base))
else:
    base = Path(__file__).resolve().parent
    sys.path.insert(0, str(base))

if __name__ == "__main__" and "--backend" in sys.argv:
    from pluginforge.backend_server import run_backend

    raise SystemExit(run_backend(sys.argv))

from pluginforge.app import main

if __name__ == "__main__":
    if "--selftest" in sys.argv:
        from pluginforge.selftest import run_selftest

        index = sys.argv.index("--selftest")
        target = (
            sys.argv[index + 1]
            if len(sys.argv) > index + 1
            else str(Path(tempfile.gettempdir()) / "pluginforge-selftest")
        )
        raise SystemExit(run_selftest(target))
    raise SystemExit(main())
