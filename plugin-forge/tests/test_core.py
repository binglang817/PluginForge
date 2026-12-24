"""核心功能自检：NCM 解密、内置分离、插件导入。"""
from __future__ import annotations

import json
import os
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "plugins" / "ncm_converter"))
sys.path.insert(0, str(ROOT / "plugins" / "stem_separator"))

from Crypto.Cipher import AES  # noqa: E402
from Crypto.Util.Padding import pad  # noqa: E402

import ncm_core  # noqa: E402
from audio_engine import ffmpeg_exe, separate_quick  # noqa: E402


def _encrypt_ncm(audio: bytes, cover: bytes, meta: dict, rc4_key: bytes) -> bytes:
    key_plain = pad(b"neteasecloudmusic" + rc4_key, 16)
    key_data = AES.new(ncm_core.CORE_KEY, AES.MODE_ECB).encrypt(key_plain)
    key_data = bytes(b ^ 0x64 for b in key_data)
    meta_text = "music:" + json.dumps(meta, ensure_ascii=False)
    meta_cipher = AES.new(ncm_core.META_KEY, AES.MODE_ECB).encrypt(
        pad(meta_text.encode("utf-8"), 16)
    )
    meta_data = b"163 key(Don't modify):" + __import__("base64").b64encode(meta_cipher)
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


def _make_mp3(target: Path, seconds: int = 1) -> bool:
    exe = ffmpeg_exe()
    if not exe:
        return False
    result = subprocess.run(
        [
            exe,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency=440:duration={seconds}",
            "-q:a",
            "5",
            str(target),
        ],
        capture_output=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    return result.returncode == 0 and target.exists()


class NcmTest(unittest.TestCase):
    def test_roundtrip_with_tags(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            mp3 = root / "sample.mp3"
            if not _make_mp3(mp3):
                self.skipTest("ffmpeg 不可用")
            cover = (
                b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
                b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc```\x00"
                b"\x00\x00\x04\x00\x01\xf6\x178U\x00\x00\x00\x00IEND\xaeB`\x82"
            )
            meta = {
                "musicName": "测试歌曲",
                "artist": [["测试歌手", "1"]],
                "album": "测试专辑",
                "format": "mp3",
            }
            source = root / "song.ncm"
            source.write_bytes(_encrypt_ncm(mp3.read_bytes(), cover, meta, b"Key1234567890abc"))
            source.with_suffix(".lrc").write_text("[00:00.00]测试歌词\n", encoding="utf-8")
            info = ncm_core.parse_ncm(source)
            self.assertEqual(info.title, "测试歌曲")
            self.assertEqual(info.artist, "测试歌手")
            self.assertEqual(info.album, "测试专辑")
            self.assertEqual(info.fmt, "mp3")
            self.assertTrue(info.cover.startswith(b"\x89PNG"))
            result = ncm_core.convert_one(source, root / "out")
            self.assertTrue(result["tagged"], result)
            output = Path(result["output"])
            self.assertTrue(output.exists())
            from mutagen.id3 import ID3

            tags = ID3(str(output))
            self.assertEqual(str(tags["TIT2"]), "测试歌曲")
            self.assertTrue(tags.getall("APIC"))
            self.assertTrue(tags.getall("USLT"))

    def test_rejects_non_ncm(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "bad.ncm"
            path.write_bytes(b"not an ncm file")
            with self.assertRaises(ncm_core.NcmError):
                ncm_core.parse_ncm(path)


class AudioTest(unittest.TestCase):
    def test_quick_separation(self) -> None:
        import numpy as np
        import soundfile as sf

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            sr = 44100
            t = np.arange(sr * 2, dtype=np.float32) / sr
            center = np.sin(2 * np.pi * 440 * t).astype(np.float32) * 0.3
            left = center + np.sin(2 * np.pi * 880 * t).astype(np.float32) * 0.2
            right = center - np.sin(2 * np.pi * 880 * t).astype(np.float32) * 0.2
            source = root / "mix.wav"
            sf.write(str(source), np.stack([left, right], axis=1), sr)
            result = separate_quick(source, root / "out")
            self.assertTrue((root / "out" / "vocals.wav").exists())
            self.assertTrue((root / "out" / "instrumental.wav").exists())
            self.assertEqual(result["engine"], "quick")
            info = sf.info(str(root / "out" / "vocals.wav"))
            self.assertEqual(info.samplerate, sr)
            vocal, _ = sf.read(str(root / "out" / "vocals.wav"), always_2d=True)
            inst, _ = sf.read(str(root / "out" / "instrumental.wav"), always_2d=True)
            self.assertGreater(float(np.sqrt(np.mean(vocal**2))), 0.01)
            self.assertGreater(float(np.sqrt(np.mean(inst**2))), 0.01)


class SettingsTest(unittest.TestCase):
    def test_plugin_namespaced_keys_survive_reload(self) -> None:
        from pluginforge.settings import Settings

        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "settings.json"
            settings = Settings(path)
            settings.set("audio.output_dir", "D:/music", save=False)
            settings.set_plugin_theme("stem-separator", "dark")
            loaded = Settings(path)
            self.assertEqual(loaded.get("audio.output_dir"), "D:/music")
            self.assertEqual(loaded.plugin_theme("stem-separator"), "dark")


class PluginImportTest(unittest.TestCase):
    def test_install_single_file(self) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication

        app = QApplication.instance() or QApplication([])
        import pluginforge.plugin_manager as pm
        from pluginforge.plugin_manager import PluginManager
        from pluginforge.settings import Settings

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "hello.py"
            source.write_text(
                "from PySide6.QtWidgets import QLabel\n"
                "from pluginforge.plugin_api import PluginBase\n"
                "PLUGIN_MANIFEST = {'id': 'hello-test', 'name': 'Hello', 'version': '1.0.0'}\n"
                "class Plugin(PluginBase):\n"
                "    def create_widget(self):\n"
                "        return QLabel('hello')\n",
                encoding="utf-8",
            )
            settings = Settings(root / "settings.json")
            manager = PluginManager(settings)
            original = pm.user_plugins_dir
            pm.user_plugins_dir = lambda: root / "plugins"
            try:
                manifest = manager.install(source)
                self.assertEqual(manifest.id, "hello-test")
                self.assertTrue((root / "plugins" / "hello-test" / "plugin.py").exists())
            finally:
                pm.user_plugins_dir = original


if __name__ == "__main__":
    unittest.main(verbosity=2)
