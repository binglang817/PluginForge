"""无窗口自检入口：验证打包后的插件依赖是否齐全。

用法：PluginForge.exe --selftest <输出目录>
结果同时写入 <输出目录>/selftest.json。
"""
from __future__ import annotations

import base64
import json
import struct
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _make_ncm(audio: bytes, cover: bytes, meta: dict, rc4_key: bytes) -> bytes:
    from Crypto.Cipher import AES
    from Crypto.Util.Padding import pad

    sys.path.insert(0, str(ROOT / "plugins" / "ncm_converter"))
    import ncm_core

    key_plain = pad(b"neteasecloudmusic" + rc4_key, 16)
    key_data = AES.new(ncm_core.CORE_KEY, AES.MODE_ECB).encrypt(key_plain)
    key_data = bytes(b ^ 0x64 for b in key_data)
    meta_cipher = AES.new(ncm_core.META_KEY, AES.MODE_ECB).encrypt(
        pad(("music:" + json.dumps(meta, ensure_ascii=False)).encode("utf-8"), 16)
    )
    meta_data = b"163 key(Don't modify):" + base64.b64encode(meta_cipher)
    meta_data = bytes(b ^ 0x63 for b in meta_data)
    keybox = ncm_core.build_keybox(rc4_key)
    encrypted = bytes(a ^ keybox[i % 256] for i, a in enumerate(audio))
    return (
        b"CTENFDAM"
        + b"\x01\x00"
        + struct.pack("<I", len(key_data))
        + key_data
        + struct.pack("<I", len(meta_data))
        + meta_data
        + b"\x00" * 4
        + b"\x01"
        + struct.pack("<I", len(cover))
        + cover
        + encrypted
    )


def run_selftest(output_dir: str | Path) -> int:
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    results: dict[str, object] = {"checks": [], "ok": False}
    checks: list[dict[str, object]] = results["checks"]  # type: ignore[assignment]

    def record(name: str, func) -> None:
        try:
            detail = func()
        except Exception as exc:
            checks.append(
                {
                    "name": name,
                    "ok": False,
                    "error": f"{type(exc).__name__}: {exc}",
                    "traceback": traceback.format_exc(),
                }
            )
        else:
            checks.append({"name": name, "ok": True, "detail": detail})

    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    from .plugin_manager import PluginManager
    from .settings import Settings

    manager = PluginManager(Settings(out / "settings.json"))
    manager.discover()
    manager.load_all()

    def test_plugins_load() -> dict:
        if manager.last_errors:
            raise RuntimeError("; ".join(manager.last_errors))
        return {
            "loaded": sorted(manager.loaded),
            "count": len(manager.loaded),
        }

    record("plugins_load", test_plugins_load)
    record(
        "plugin_widgets",
        lambda: {pid: bool(plugin.widget) for pid, plugin in manager.loaded.items()},
    )

    def test_ncm() -> dict:
        from imageio_ffmpeg import get_ffmpeg_exe

        sys.path.insert(0, str(ROOT / "plugins" / "ncm_converter"))
        import ncm_core

        mp3 = out / "selftest.mp3"
        subprocess.run(
            [
                get_ffmpeg_exe(),
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-f",
                "lavfi",
                "-i",
                "sine=frequency=440:duration=1",
                "-q:a",
                "5",
                str(mp3),
            ],
            check=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        cover = (
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
            b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc```\x00"
            b"\x00\x00\x04\x00\x01\xf6\x178U\x00\x00\x00\x00IEND\xaeB`\x82"
        )
        ncm = out / "selftest.ncm"
        ncm.write_bytes(
            _make_ncm(
                mp3.read_bytes(),
                cover,
                {
                    "musicName": "自检歌曲",
                    "artist": [["自检歌手", "1"]],
                    "album": "自检专辑",
                    "format": "mp3",
                },
                b"Key1234567890abc",
            )
        )
        result = ncm_core.convert_one(ncm, out / "ncm-out")
        from mutagen.id3 import ID3

        tags = ID3(result["output"])
        return {
            "file": Path(result["output"]).name,
            "title": str(tags.get("TIT2", "")),
            "tagged": result["tagged"],
            "cover": bool(tags.getall("APIC")),
        }

    record("ncm_convert", test_ncm)

    def test_audio() -> dict:
        import numpy as np
        import soundfile as sf

        sys.path.insert(0, str(ROOT / "plugins" / "stem_separator"))
        from audio_engine import separate_quick

        sr = 44100
        t = np.arange(sr, dtype=np.float32) / sr
        center = np.sin(2 * np.pi * 440 * t).astype(np.float32) * 0.25
        side = np.sin(2 * np.pi * 880 * t).astype(np.float32) * 0.15
        source = out / "selftest.wav"
        sf.write(str(source), np.stack([center + side, center - side], axis=1), sr)
        result = separate_quick(source, out / "audio-out")
        return {
            "files": sorted(Path(p).name for p in result["files"].values()),
            "dir": result["dir"],
        }

    record("audio_separate", test_audio)

    def test_audio_backend() -> dict:
        import sounddevice as sd

        device = sd.query_devices(kind="output")
        return {
            "portaudio": sd.get_portaudio_version()[1],
            "device": device.get("name", ""),
            "samplerate": device.get("default_samplerate", 0),
        }

    record("audio_backend", test_audio_backend)

    def test_audio_preview() -> dict:
        import time as _time

        sys.path.insert(0, str(ROOT / "plugins" / "stem_separator"))
        from audio_preview import StemPreviewEngine

        engine = StemPreviewEngine()
        try:
            audio_dir = out / "audio-out"
            duration = engine.load(
                {
                    "vocals": str(audio_dir / "vocals.wav"),
                    "instrumental": str(audio_dir / "instrumental.wav"),
                }
            )
            engine.set_master_volume(0.0)
            engine.play()
            deadline = _time.time() + 2.0
            while engine.position <= 0 and _time.time() < deadline:
                _time.sleep(0.05)
            position = engine.position
            engine.pause()
            return {"duration": duration, "position": position}
        finally:
            engine.close()

    record("audio_preview", test_audio_preview)

    def test_novel_imports() -> dict:
        novel_dir = str(ROOT / "plugins" / "novel_downloader")
        sys.path.insert(0, novel_dir)
        import docx_writer
        import novel_dl

        return {
            "version": novel_dl.APP_VERSION,
            "has_docx": bool(getattr(docx_writer, "build_docx", None)),
        }

    record("novel_imports", test_novel_imports)

    def test_markdown_imports() -> dict:
        import markdown

        html = markdown.markdown(
            "# 自检\n\n| A | B |\n| --- | --- |\n| 1 | 2 |",
            extensions=["extra", "sane_lists", "toc"],
        )
        return {
            "version": markdown.__version__,
            "table": "<table>" in html,
            "heading": "<h1" in html,
        }

    record("markdown_imports", test_markdown_imports)

    def test_ytdlp_imports() -> dict:
        import yt_dlp
        from yt_dlp import YoutubeDL
        from yt_dlp.utils import DownloadError

        return {
            "version": yt_dlp.version.__version__,
            "has_youtube_dl": bool(YoutubeDL),
            "has_error": bool(DownloadError),
        }

    record("ytdlp_imports", test_ytdlp_imports)

    def test_disk_cleaner_scan() -> dict:
        import importlib.util
        import threading

        path = ROOT / "plugins" / "disk_cleaner" / "plugin.py"
        spec = importlib.util.spec_from_file_location("pluginforge_disk_cleaner_selftest", path)
        if spec is None or spec.loader is None:
            raise RuntimeError("无法加载 disk_cleaner 插件")
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        categories = module.build_categories()
        results = module.scan_categories(categories, threading.Event())
        found = [item for item in results if item.get("exists")]
        return {
            "categories": len(results),
            "found": len(found),
            "safe_checked": sum(
                1 for item in found if item.get("default_checked") and not item.get("advanced")
            ),
            "size": sum(int(item.get("size") or 0) for item in found),
        }

    record("disk_cleaner_scan", test_disk_cleaner_scan)

    checks_ok = all(bool(check.get("ok")) for check in checks)
    results["ok"] = checks_ok
    results["python"] = sys.version
    results["frozen"] = bool(getattr(sys, "frozen", False))
    (out / "selftest.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    try:
        manager.shutdown()
    except Exception:
        pass
    return 0 if checks_ok else 1
