"""音频解码、内置 DSP 分离与 Demucs 引擎桥接。"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from typing import Any, Callable

import numpy as np
import soundfile as sf

Progress = Callable[[int, str], None]
Logger = Callable[[str], None]


class Cancelled(Exception):
    pass


class AudioError(Exception):
    pass


def ffmpeg_exe() -> str:
    try:
        import imageio_ffmpeg

        path = imageio_ffmpeg.get_ffmpeg_exe()
        if path and Path(path).exists():
            return path
    except Exception:
        pass
    return shutil.which("ffmpeg") or ""


def _run_hidden(cmd: list[str], timeout: int = 3600) -> subprocess.CompletedProcess:
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0
    return subprocess.run(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=timeout,
        creationflags=flags,
    )


def decode_to_wav(source: str | Path, target: str | Path) -> Path:
    source = Path(source)
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    exe = ffmpeg_exe()
    if exe:
        cmd = [
            exe,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            str(source),
            "-vn",
            "-map",
            "0:a:0",
            "-ac",
            "2",
            "-ar",
            "44100",
            "-c:a",
            "pcm_s16le",
            str(target),
        ]
        result = _run_hidden(cmd)
        if result.returncode != 0 or not target.exists():
            error = (result.stderr or b"").decode("utf-8", "replace")[-600:]
            raise AudioError(f"无法解码音频：{error.strip() or '未知错误'}")
        return target
    if source.suffix.lower() == ".wav":
        shutil.copyfile(source, target)
        return target
    raise AudioError("缺少 ffmpeg，无法解码该音频格式（wav 除外）")


def probe_audio(path: str | Path) -> dict[str, Any]:
    try:
        info = sf.info(str(path))
        return {
            "duration": float(info.frames / info.samplerate) if info.samplerate else 0.0,
            "samplerate": int(info.samplerate),
            "channels": int(info.channels),
            "format": info.format,
        }
    except Exception:
        return {"duration": 0.0, "samplerate": 0, "channels": 0, "format": ""}


def _stft(x: np.ndarray, n_fft: int, hop: int, window: np.ndarray) -> np.ndarray:
    pad = n_fft // 2
    padded = np.pad(x, (pad, pad), mode="reflect")
    if len(padded) < n_fft:
        padded = np.pad(padded, (0, n_fft - len(padded)))
    frames = np.lib.stride_tricks.sliding_window_view(padded, n_fft)[::hop]
    return np.fft.rfft(frames * window, axis=1).astype(np.complex64)


def _istft(
    spec: np.ndarray, n_fft: int, hop: int, length: int, window: np.ndarray
) -> np.ndarray:
    frames = np.fft.irfft(spec, n=n_fft, axis=1).astype(np.float32)
    frames *= window
    pad = n_fft // 2
    total = (max(0, len(frames) - 1)) * hop + n_fft
    output = np.zeros(total, dtype=np.float32)
    weight = np.zeros(total, dtype=np.float32)
    for index, frame in enumerate(frames):
        start = index * hop
        output[start : start + n_fft] += frame
        weight[start : start + n_fft] += window * window
    output /= np.maximum(weight, 1e-6)
    output = output[pad : pad + length]
    if len(output) < length:
        output = np.pad(output, (0, length - len(output)))
    return output


def _process_chunk(
    audio: np.ndarray, samplerate: int, n_fft: int = 4096, hop: int = 1024
) -> tuple[np.ndarray, np.ndarray]:
    """中置人声提取：用左右声道相干性做软掩膜，返回立体声人声与伴奏。"""
    length = len(audio)
    if audio.ndim == 1:
        audio = np.stack([audio, audio], axis=1)
    left = audio[:, 0].astype(np.float32)
    right = audio[:, 1].astype(np.float32)
    window = np.hanning(n_fft).astype(np.float32)
    lf = _stft(left, n_fft, hop, window)
    rf = _stft(right, n_fft, hop, window)
    mid = (lf + rf) * 0.5
    side = (lf - rf) * 0.5
    mag_mid = np.abs(mid)
    mag_side = np.abs(side)
    ratio = mag_side / (mag_mid + mag_side + 1e-8)
    mask = np.clip(1.0 - 2.35 * ratio, 0.0, 1.0) ** 1.25
    freqs = np.fft.rfftfreq(n_fft, 1.0 / samplerate)
    highpass = np.clip((freqs - 80.0) / 120.0, 0.0, 1.0)
    lowpass = np.clip((16000.0 - freqs) / 3500.0, 0.0, 1.0)
    mask *= (highpass * lowpass)[None, :]
    vocal_spec = mid * mask.astype(np.float32)
    vocal = _istft(vocal_spec, n_fft, hop, length, window)
    vocals = np.stack([vocal, vocal], axis=1)
    inst = audio - vocals
    peak_v = float(np.max(np.abs(vocals))) if vocals.size else 0.0
    if peak_v > 0.999:
        vocals = vocals / peak_v * 0.99
    peak_i = float(np.max(np.abs(inst))) if inst.size else 0.0
    if peak_i > 0.999:
        inst = inst / peak_i * 0.99
    return vocals.astype(np.float32), inst.astype(np.float32)


def separate_quick(
    source: str | Path,
    output_dir: str | Path,
    progress: Progress | None = None,
    log: Logger | None = None,
    cancel: threading.Event | None = None,
) -> dict[str, Any]:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    temp_dir = Path(tempfile.mkdtemp(prefix="pf-audio-"))
    try:
        if progress:
            progress(3, "正在解码音频…")
        wav = decode_to_wav(source, temp_dir / "input.wav")
        if cancel and cancel.is_set():
            raise Cancelled()
        audio, samplerate = sf.read(str(wav), dtype="float32", always_2d=True)
        if len(audio) == 0:
            raise AudioError("音频为空")
        total = len(audio)
        chunk = max(4096, int(samplerate * 20))
        overlap = max(1024, int(samplerate * 2))
        step = max(1, chunk - overlap)
        vocals_out = np.zeros_like(audio)
        inst_out = np.zeros_like(audio)
        weights = np.zeros(total, dtype=np.float32)
        start = 0
        chunk_index = 0
        chunks = max(1, int(np.ceil(max(1, total - overlap) / step)))
        while start < total:
            if cancel and cancel.is_set():
                raise Cancelled()
            end = min(total, start + chunk)
            piece = audio[start:end]
            vocals, inst = _process_chunk(piece, samplerate)
            length = end - start
            weight = np.ones(length, dtype=np.float32)
            fade = min(overlap, max(1, length // 2))
            if start > 0:
                weight[:fade] = np.linspace(0.0, 1.0, fade, dtype=np.float32)
            if end < total:
                weight[-fade:] = np.minimum(
                    weight[-fade:], np.linspace(1.0, 0.0, fade, dtype=np.float32)
                )
            vocals_out[start:end] += vocals * weight[:, None]
            inst_out[start:end] += inst * weight[:, None]
            weights[start:end] += weight
            chunk_index += 1
            if progress:
                progress(
                    min(82, 8 + int(74 * chunk_index / max(1, chunks))),
                    f"正在分离 · 第 {chunk_index}/{chunks} 段",
                )
            if end >= total:
                break
            start += step
        weights = np.maximum(weights, 1e-6)
        vocals_out /= weights[:, None]
        inst_out /= weights[:, None]
        if progress:
            progress(88, "正在写入分轨…")
        vocals_path = output_dir / "vocals.wav"
        inst_path = output_dir / "instrumental.wav"
        sf.write(str(vocals_path), np.clip(vocals_out, -1, 1), samplerate, subtype="PCM_24")
        sf.write(str(inst_path), np.clip(inst_out, -1, 1), samplerate, subtype="PCM_24")
        if log:
            log(f"采样率 {samplerate} Hz · 时长 {total / samplerate:.1f} 秒")
        files = {"vocals": vocals_path.name, "instrumental": inst_path.name}
        if progress:
            progress(100, "分离完成")
        return {
            "dir": str(output_dir),
            "files": files,
            "samplerate": samplerate,
            "seconds": total / samplerate,
            "engine": "quick",
        }
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def to_mp3(source: str | Path, target: str | Path, bitrate: str = "320k") -> Path | None:
    exe = ffmpeg_exe()
    if not exe:
        return None
    target = Path(target)
    result = _run_hidden(
        [
            exe,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            str(source),
            "-c:a",
            "libmp3lame",
            "-b:a",
            bitrate,
            str(target),
        ]
    )
    return target if result.returncode == 0 and target.exists() else None


# ---------------------------------------------------------------------------
# Demucs 外部引擎
# ---------------------------------------------------------------------------
def _has_demucs(python: Path) -> bool:
    root = python.parent.parent
    candidates = [
        root / "Lib" / "site-packages" / "demucs",
        root / "lib" / "site-packages" / "demucs",
    ]
    try:
        candidates += list((root / "lib").glob("python*/site-packages/demucs"))
    except Exception:
        pass
    return any(path.exists() for path in candidates)


def _runtime_roots() -> list[Path]:
    """可能存放 runtime/demucs 的根目录（去重、保持优先级）。"""
    here = Path(__file__).resolve()
    roots: list[Path] = []
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        roots += [exe_dir, exe_dir.parent]
    roots += list(here.parents[:5])
    roots += [Path.cwd(), Path.cwd().parent]
    deduped: list[Path] = []
    seen: set[str] = set()
    for root in roots:
        try:
            key = str(root.resolve()).lower()
        except Exception:
            continue
        if key not in seen:
            seen.add(key)
            deduped.append(root)
    return deduped


def find_engine_python(preferred: str = "") -> str:
    candidates: list[Path] = []
    if preferred:
        candidates.append(Path(preferred))
    env = os.environ.get("PLUGINFORGE_DEMUCS_PYTHON", "")
    if env:
        candidates.append(Path(env))
    if not getattr(sys, "frozen", False):
        candidates.append(Path(sys.executable))
    which = shutil.which("python")
    if which:
        candidates.append(Path(which))
    # 迁移后的 Demucs 运行环境，以及旧 StemForge 位置的兼容回退。
    for root in _runtime_roots():
        candidates.append(root / "runtime" / "demucs" / "venv" / "Scripts" / "python.exe")
        candidates.append(root / "runtime" / "venv" / "Scripts" / "python.exe")
        candidates.append(root / "stemforge" / ".venv" / "Scripts" / "python.exe")
        candidates.append(root / ".venv" / "Scripts" / "python.exe")
    seen: set[str] = set()
    for candidate in candidates:
        try:
            resolved = candidate.expanduser().resolve()
        except Exception:
            continue
        key = str(resolved).lower()
        if key in seen:
            continue
        seen.add(key)
        if resolved.exists() and resolved.is_file() and _has_demucs(resolved):
            return str(resolved)
    return ""


def find_torch_home() -> str:
    env = os.environ.get("TORCH_HOME", "")
    if env and Path(env).exists():
        return env
    for root in _runtime_roots():
        for candidate in (
            root / "runtime" / "demucs" / "models" / "torch",
            root / "stemforge" / "models" / "torch",
        ):
            checkpoints = candidate / "hub" / "checkpoints"
            if checkpoints.exists() and any(checkpoints.glob("*.th")):
                return str(candidate)
    return ""


def demucs_worker_script() -> Path:
    return Path(__file__).with_name("demucs_worker.py")


def run_demucs(
    source: str | Path,
    output_dir: str | Path,
    python_exe: str,
    model: str = "htdemucs",
    torch_home: str = "",
    progress: Progress | None = None,
    log: Logger | None = None,
    cancel: threading.Event | None = None,
    process_holder: dict[str, Any] | None = None,
) -> dict[str, Any]:
    worker = demucs_worker_script()
    if not worker.exists():
        raise AudioError("Demucs worker 脚本缺失")
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    cmd = [
        python_exe,
        str(worker),
        "--input",
        str(source),
        "--outdir",
        str(output_dir),
        "--model",
        model,
        "--device",
        "cpu",
    ]
    if torch_home:
        cmd += ["--torch-home", torch_home]
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["HF_HUB_OFFLINE"] = "1"
    env["HF_HUB_DISABLE_TELEMETRY"] = "1"
    env["TRANSFORMERS_OFFLINE"] = "1"
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
        env=env,
        creationflags=flags,
    )
    if process_holder is not None:
        process_holder["process"] = proc
    result: dict[str, Any] = {}
    errors: list[str] = []
    try:
        assert proc.stdout is not None
        for raw_line in proc.stdout:
            if cancel and cancel.is_set():
                proc.terminate()
                raise Cancelled()
            line = raw_line.strip()
            if not line:
                continue
            if line.startswith("STAGE:"):
                if progress:
                    progress(8, line[6:])
            elif line.startswith("PROGRESS:"):
                try:
                    value = float(line[9:])
                    if progress:
                        progress(max(5, min(95, int(value))), "Demucs 正在分离…")
                except Exception:
                    pass
            elif line.startswith("RESULT:"):
                try:
                    result = json.loads(line[7:])
                except Exception:
                    pass
            elif line.startswith("ERROR:"):
                errors.append(line[6:])
            elif log:
                log(line)
        code = proc.wait()
    finally:
        if proc.poll() is None:
            proc.terminate()
    if cancel and cancel.is_set():
        raise Cancelled()
    if code != 0 or errors:
        message = "；".join(errors) or f"Demucs 进程退出码 {code}"
        raise AudioError(message)
    if not result:
        raise AudioError("Demucs 未返回结果")
    if progress:
        progress(96, "Demucs 分离完成")
    return result
