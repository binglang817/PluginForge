"""网易云音乐 .ncm 解密与标签写入（纯 Python，无外部进程）。"""
from __future__ import annotations

import base64
import json
import os
import re
import struct
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

try:
    from Crypto.Cipher import AES
    from Crypto.Util.Padding import unpad
except Exception:  # pragma: no cover
    AES = None
    unpad = None

CORE_KEY = bytes(
    [0x68, 0x7A, 0x48, 0x52, 0x41, 0x6D, 0x73, 0x6F,
     0x35, 0x6B, 0x49, 0x6E, 0x62, 0x61, 0x78, 0x57]
)
META_KEY = bytes(
    [0x23, 0x31, 0x34, 0x6C, 0x6A, 0x6B, 0x5F, 0x21,
     0x5C, 0x5D, 0x26, 0x30, 0x55, 0x3C, 0x27, 0x28]
)
IMAGE_MAGIC = (b"\xff\xd8\xff", b"\x89PNG", b"GIF8", b"RIFF")
AUDIO_MAGIC = (b"fLaC", b"ID3", b"OggS", b"RIFF", b"\xff\xfb", b"\xff\xf3", b"\xff\xf2")


class NcmError(Exception):
    pass


@dataclass
class NcmInfo:
    title: str = ""
    artist: str = ""
    album: str = ""
    album_artist: str = ""
    fmt: str = ""
    cover: bytes = b""
    audio_offset: int = 0
    keybox: bytes = b""
    raw_size: int = 0
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def display_artist(self) -> str:
        return self.artist or self.album_artist or "未知歌手"


def _aes_decrypt(data: bytes, key: bytes) -> bytes:
    if AES is None or unpad is None:
        raise NcmError("缺少 pycryptodome，无法进行 AES 解密")
    if len(data) % 16:
        data = data[: len(data) - (len(data) % 16)]
    if not data:
        return b""
    raw = AES.new(key, AES.MODE_ECB).decrypt(data)
    try:
        return unpad(raw, 16)
    except Exception:
        return raw.rstrip(b"\x00")


def build_keybox(key: bytes) -> bytes:
    if not key:
        raise NcmError("NCM 密钥为空")
    box = bytearray(range(256))
    j = 0
    klen = len(key)
    for i in range(256):
        j = (j + box[i] + key[i % klen]) & 0xFF
        box[i], box[j] = box[j], box[i]
    out = bytearray(256)
    t = 0
    for i in range(256):
        t = (t + 1) & 0xFF
        n = box[t]
        iv = box[(t + n) & 0xFF]
        out[i] = box[(n + iv) & 0xFF]
    return bytes(out)


def _json_from_text(text: str) -> dict[str, Any]:
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end <= start:
        return {}
    try:
        data = json.loads(text[start : end + 1])
    except Exception:
        return {}
    if not isinstance(data, dict):
        return {}
    if isinstance(data.get("mainMusic"), dict):
        return data["mainMusic"]
    return data


def _artists(meta: dict[str, Any]) -> str:
    value = meta.get("artist") or meta.get("artists") or ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, list):
        names: list[str] = []
        for item in value:
            if isinstance(item, str):
                names.append(item)
            elif isinstance(item, (list, tuple)) and item:
                names.append(str(item[0]))
            elif isinstance(item, dict) and item.get("name"):
                names.append(str(item["name"]))
        return "; ".join(name.strip() for name in names if str(name).strip())
    return ""


def _find_audio_offset(raw: bytes, start: int, keybox: bytes) -> int:
    """在封面之后的小范围内寻找 XOR 后具有音频文件头的偏移。"""
    end = min(len(raw) - 4, start + 48)
    for offset in range(max(0, start), max(0, end) + 1):
        sample = bytes(
            raw[offset + i] ^ keybox[i % 256] for i in range(min(4, len(raw) - offset))
        )
        if any(sample.startswith(magic) for magic in AUDIO_MAGIC):
            return offset
    return start


def parse_ncm(path: str | Path) -> NcmInfo:
    path = Path(path)
    try:
        raw = path.read_bytes()
    except Exception as exc:
        raise NcmError(f"无法读取文件：{exc}") from exc
    info = NcmInfo(raw_size=len(raw))
    if len(raw) < 32 or raw[:8] != b"CTENFDAM":
        raise NcmError("不是有效的 NCM 文件")

    pos = 10
    try:
        key_len = struct.unpack_from("<I", raw, pos)[0]
        pos += 4
        if key_len <= 0 or pos + key_len > len(raw):
            raise NcmError("密钥段长度异常")
        key_data = bytes(b ^ 0x64 for b in raw[pos : pos + key_len])
        pos += key_len
        plain_key = _aes_decrypt(key_data, CORE_KEY)
        if len(plain_key) <= 17:
            raise NcmError("密钥段解密失败")
        info.keybox = build_keybox(plain_key[17:])

        meta_len = struct.unpack_from("<I", raw, pos)[0]
        pos += 4
        if meta_len > len(raw) - pos:
            raise NcmError("元数据长度异常")
        if meta_len:
            meta_data = bytes(b ^ 0x63 for b in raw[pos : pos + meta_len])
            pos += meta_len
            if len(meta_data) > 22:
                try:
                    cipher = base64.b64decode(meta_data[22:], validate=False)
                    meta_plain = _aes_decrypt(cipher, META_KEY)
                    meta = _json_from_text(meta_plain.decode("utf-8", "replace"))
                    info.title = str(meta.get("musicName") or meta.get("title") or "").strip()
                    info.album = str(meta.get("album") or "").strip()
                    info.artist = _artists(meta)
                    info.album_artist = str(meta.get("albumArtist") or "").strip()
                    info.fmt = str(meta.get("format") or "").strip().lower()
                    info.extra = meta
                except Exception:
                    pass
        else:
            pos += 0
    except NcmError:
        raise
    except Exception as exc:
        raise NcmError(f"NCM 头部解析失败：{exc}") from exc

    if pos + 9 > len(raw):
        raise NcmError("文件不完整，缺少封面段")
    cover_len = struct.unpack_from("<I", raw, pos + 5)[0]
    image_start = pos + 9
    cover = b""
    if 0 < cover_len <= len(raw) - image_start:
        candidate = raw[image_start : image_start + cover_len]
        if any(candidate.startswith(magic) for magic in (b"\xff\xd8\xff", b"\x89PNG", b"GIF8")):
            cover = candidate
    # 兼容另一种封面段布局（size 在 +9）。
    if not cover:
        other_len = struct.unpack_from("<I", raw, pos + 9)[0]
        other_start = pos + 13
        if 0 < other_len <= len(raw) - other_start:
            candidate = raw[other_start : other_start + other_len]
            if any(
                candidate.startswith(magic)
                for magic in (b"\xff\xd8\xff", b"\x89PNG", b"GIF8")
            ):
                cover = candidate
                cover_len = other_len
                image_start = other_start
    info.cover = cover

    base = image_start + max(0, cover_len)
    info.audio_offset = _find_audio_offset(raw, base, info.keybox)
    if info.audio_offset >= len(raw):
        raise NcmError("未找到音频数据")
    if not info.fmt:
        sample = bytes(
            raw[info.audio_offset + i] ^ info.keybox[i % 256] for i in range(4)
        )
        if sample.startswith(b"fLaC"):
            info.fmt = "flac"
        elif sample.startswith(b"OggS"):
            info.fmt = "ogg"
        elif sample.startswith(b"RIFF"):
            info.fmt = "wav"
        elif sample.startswith(b"ID3") or sample[:1] == b"\xff":
            info.fmt = "mp3"
        else:
            info.fmt = "mp3"
    return info


def decrypt_audio(path: str | Path, info: NcmInfo | None = None) -> tuple[bytes, NcmInfo]:
    path = Path(path)
    info = info or parse_ncm(path)
    raw = path.read_bytes()
    payload = raw[info.audio_offset :]
    if not payload:
        raise NcmError("音频数据为空")
    keybox = info.keybox
    try:
        import numpy as np

        arr = np.frombuffer(payload, dtype=np.uint8)
        key = np.tile(np.frombuffer(keybox, dtype=np.uint8), len(arr) // 256 + 1)[: len(arr)]
        data = np.bitwise_xor(arr, key).tobytes()
    except Exception:
        stream = keybox * (len(payload) // 256 + 1)
        data = bytes(a ^ b for a, b in zip(payload, stream))
    return data, info


_INVALID = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVED = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


def safe_filename(value: str, fallback: str = "未命名") -> str:
    text = _INVALID.sub("_", str(value or "")).strip().strip(".")
    text = re.sub(r"\s+", " ", text)
    if not text:
        text = fallback
    if text.upper() in _RESERVED:
        text += "_"
    return text[:180]


def unique_path(path: Path) -> Path:
    if not path.exists():
        return path
    for index in range(2, 10000):
        candidate = path.with_name(f"{path.stem} ({index}){path.suffix}")
        if not candidate.exists():
            return candidate
    return path


def read_lyrics(path: str | Path) -> str:
    raw = Path(path).read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw[3:].decode("utf-8", "replace")
    if raw.startswith(b"\xff\xfe") or raw.startswith(b"\xfe\xff"):
        return raw.decode("utf-16", "replace").lstrip("\ufeff")
    for encoding in ("utf-8", "gb18030", "big5"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace")


def _picture_block(cover: bytes) -> bytes:
    if not cover:
        return b""
    mime = "image/png" if cover.startswith(b"\x89PNG") else "image/jpeg"
    desc = b"Cover"
    return (
        struct.pack(">I", 3)
        + struct.pack(">I", len(mime))
        + mime.encode("ascii")
        + struct.pack(">I", len(desc))
        + desc
        + struct.pack(">I", 0)
        + struct.pack(">I", 0)
        + struct.pack(">I", 0)
        + struct.pack(">I", 0)
        + struct.pack(">I", len(cover))
        + cover
    )


def write_tags(path: str | Path, info: NcmInfo, lyrics: str = "") -> bool:
    """写入标题/歌手/专辑/封面/歌词；任何失败都不影响音频本身。"""
    path = Path(path)
    ext = path.suffix.lower().lstrip(".")
    try:
        if ext == "mp3":
            from mutagen.id3 import APIC, ID3, TALB, TIT2, TPE1, USLT

            try:
                tags = ID3(str(path))
            except Exception:
                tags = ID3()
            if info.title:
                tags.delall("TIT2")
                tags.add(TIT2(encoding=3, text=[info.title]))
            if info.artist:
                tags.delall("TPE1")
                tags.add(TPE1(encoding=3, text=[info.artist]))
            if info.album:
                tags.delall("TALB")
                tags.add(TALB(encoding=3, text=[info.album]))
            if info.cover:
                tags.delall("APIC")
                tags.add(
                    APIC(
                        encoding=3,
                        mime="image/png" if info.cover.startswith(b"\x89PNG") else "image/jpeg",
                        type=3,
                        desc="Cover",
                        data=info.cover,
                    )
                )
            if lyrics:
                tags.delall("USLT")
                tags.add(USLT(encoding=3, lang="chi", desc="", text=lyrics))
            tags.save(str(path), v2_version=3)
            return True

        if ext == "flac":
            from mutagen.flac import FLAC, Picture

            audio = FLAC(str(path))
            if info.title:
                audio["title"] = info.title
            if info.artist:
                audio["artist"] = info.artist
            if info.album:
                audio["album"] = info.album
            if info.album_artist:
                audio["albumartist"] = info.album_artist
            if lyrics:
                audio["lyrics"] = lyrics
            if info.cover:
                audio.clear_pictures()
                pic = Picture()
                pic.type = 3
                pic.mime = "image/png" if info.cover.startswith(b"\x89PNG") else "image/jpeg"
                pic.desc = "Cover"
                pic.data = info.cover
                audio.add_picture(pic)
            audio.save()
            return True

        if ext == "ogg":
            from mutagen.oggvorbis import OggVorbis

            audio = OggVorbis(str(path))
            if info.title:
                audio["title"] = info.title
            if info.artist:
                audio["artist"] = info.artist
            if info.album:
                audio["album"] = info.album
            if lyrics:
                audio["lyrics"] = lyrics
            if info.cover:
                audio["metadata_block_picture"] = base64.b64encode(
                    _picture_block(info.cover)
                ).decode("ascii")
            audio.save()
            return True

        if ext in ("m4a", "mp4", "aac"):
            from mutagen.mp4 import MP4, MP4Cover

            audio = MP4(str(path))
            if info.title:
                audio["\xa9nam"] = [info.title]
            if info.artist:
                audio["\xa9ART"] = [info.artist]
            if info.album:
                audio["\xa9alb"] = [info.album]
            if lyrics:
                audio["\xa9lyr"] = [lyrics]
            if info.cover:
                audio["covr"] = [
                    MP4Cover(
                        info.cover,
                        imageformat=MP4Cover.FORMAT_PNG
                        if info.cover.startswith(b"\x89PNG")
                        else MP4Cover.FORMAT_JPEG,
                    )
                ]
            audio.save()
            return True
    except Exception:
        return False
    return False


def convert_one(
    source: str | Path,
    output_dir: str | Path,
    naming: str = "{artist} - {title}",
    embed_lyrics: bool = True,
    progress: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    source = Path(source)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    info = parse_ncm(source)
    if not info.title:
        info.title = source.stem
    if progress:
        progress("正在解密音频…")
    data, info = decrypt_audio(source, info)
    ext = info.fmt or "mp3"
    title = info.title or source.stem
    artist = info.display_artist
    try:
        stem = naming.format(title=title, artist=artist, album=info.album or "")
    except Exception:
        stem = f"{artist} - {title}"
    stem = safe_filename(stem, fallback=source.stem)
    target = unique_path(output_dir / f"{stem}.{ext}")
    try:
        target.write_bytes(data)
    except OSError as exc:
        raise NcmError(f"写入失败：{exc}") from exc

    lyrics = ""
    if embed_lyrics:
        lrc = source.with_suffix(".lrc")
        if lrc.exists():
            try:
                lyrics = read_lyrics(lrc)
            except Exception:
                lyrics = ""
        if not lyrics:
            same_name = output_dir / f"{stem}.lrc"
            if same_name.exists():
                try:
                    lyrics = read_lyrics(same_name)
                except Exception:
                    lyrics = ""
    if progress:
        progress("正在写入标签…")
    tagged = write_tags(target, info, lyrics)
    return {
        "source": str(source),
        "output": str(target),
        "title": title,
        "artist": artist,
        "album": info.album,
        "format": ext,
        "size": target.stat().st_size,
        "tagged": tagged,
        "lyrics": bool(lyrics),
        "cover": bool(info.cover),
    }
