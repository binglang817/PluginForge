# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

datas = [
    ("plugins", "plugins"),
    ("assets", "assets"),
    ("web", "web"),
]
# imageio-ffmpeg 的静态 ffmpeg 在部分 hook 版本中不会自动收集，显式带上。
datas += collect_data_files("imageio_ffmpeg")

hiddenimports = [
    # 插件是运行时从数据目录加载的，PyInstaller 不会自动分析它们的导入；
    # 这里显式列出插件用到的第三方模块与标准库。
    "numpy",
    "soundfile",
    "sounddevice",
    "imageio_ffmpeg",
    "Crypto",
    "Crypto.Cipher.AES",
    "Crypto.Util.Padding",
    "mutagen",
    "mutagen.id3",
    "mutagen.flac",
    "mutagen.oggvorbis",
    "mutagen.mp4",
    "mutagen.mp3",
    "argparse",
    "base64",
    "concurrent",
    "concurrent.futures",
    "ctypes",
    "dataclasses",
    "datetime",
    "gzip",
    "hashlib",
    "html",
    "html.parser",
    "http",
    "http.client",
    "json",
    "queue",
    "re",
    "shutil",
    "signal",
    "socket",
    "struct",
    "subprocess",
    "tempfile",
    "threading",
    "time",
    "typing",
    "urllib",
    "urllib.error",
    "urllib.parse",
    "urllib.request",
    "uuid",
    "zipfile",
    "zlib",
]
hiddenimports += collect_submodules("markdown")
hiddenimports += collect_submodules("yt_dlp")

a = Analysis(
    ["main.py"],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "tkinter",
        "matplotlib",
        "pandas",
        "PIL",
        "scipy",
        "torch",
        "demucs",
        "pytest",
        "unittest",
    ],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

# 发布版采用 onedir：EXE、Qt DLL、WebEngine 资源与插件都在同一目录，
# 启动时不再把数百 MB 解压到 C:\...\Temp。
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="PluginForge",
    contents_directory=".",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon="assets/app.ico",
    version="version_info.txt",
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="PluginForge",
)
