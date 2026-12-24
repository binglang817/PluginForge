"""在外部 Python（装有 demucs + torch）中运行的高质量分离 worker。

父进程通过 stdout 行协议读取：
  STAGE:<文字>
  PROGRESS:<0-100>
  RESULT:<json>
  ERROR:<文字>
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path


def emit(kind: str, payload) -> None:
    text = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)
    print(f"{kind}:{text.replace(chr(10), ' ')}", flush=True)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--outdir", required=True)
    parser.add_argument("--model", default="htdemucs")
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--torch-home", default="")
    args = parser.parse_args()

    if args.torch_home:
        os.environ["TORCH_HOME"] = args.torch_home
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
    os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

    try:
        import torch
    except Exception as exc:
        emit("ERROR", f"外部 Python 未安装 torch：{exc}")
        return 2
    cpu = os.cpu_count() or 4
    jobs = max(1, min(4, int(round(cpu / 4))))
    torch.set_num_threads(max(1, cpu // jobs))

    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    started = time.time()
    emit("STAGE", "加载 Demucs 模型（首次运行可能下载权重）")
    emit("PROGRESS", 4)

    try:
        from demucs.api import Separator
    except Exception as exc:
        emit("ERROR", f"外部 Python 无法导入 demucs：{exc}")
        return 3

    last = {"value": 0.0}

    def callback(info: dict) -> None:
        if info.get("state") != "end":
            return
        try:
            total = float(info.get("audio_length") or 1.0)
            offset = float(info.get("segment_offset") or 0.0)
            value = 8.0 + 84.0 * min(1.0, offset / max(total, 1.0))
            if value - last["value"] >= 1.0:
                last["value"] = value
                emit("PROGRESS", round(value, 1))
        except Exception:
            pass

    try:
        separator = Separator(
            model=args.model,
            device=args.device,
            shifts=1,
            overlap=0.25,
            split=True,
            jobs=jobs,
            progress=False,
            callback=callback,
        )
    except Exception as exc:
        emit("ERROR", f"模型加载失败：{exc}")
        return 4

    emit("STAGE", "正在分离各音轨…")
    emit("PROGRESS", 8)
    try:
        _origin, stems = separator.separate_audio_file(Path(args.input))
    except Exception as exc:
        emit("ERROR", f"分离失败：{exc}")
        return 5

    emit("STAGE", "写入分轨文件…")
    emit("PROGRESS", 94)
    try:
        import numpy as np
        import soundfile as sf

        files: dict[str, str] = {}
        arrays: dict[str, np.ndarray] = {}
        for name, tensor in stems.items():
            arr = tensor.detach().cpu().numpy()
            if arr.ndim == 1:
                arr = arr[None, :]
            arrays[name] = arr
            path = outdir / f"{name}.wav"
            sf.write(str(path), arr.T, 44100, subtype="PCM_24")
            files[name] = path.name
        if "vocals" in arrays:
            inst = np.zeros_like(next(iter(arrays.values())))
            for name, arr in arrays.items():
                if name != "vocals":
                    inst = inst + arr
            peak = float(np.max(np.abs(inst))) if inst.size else 0.0
            if peak > 0.999:
                inst = inst / peak * 0.99
            path = outdir / "instrumental.wav"
            sf.write(str(path), inst.T, 44100, subtype="PCM_24")
            files["instrumental"] = path.name
    except Exception as exc:
        emit("ERROR", f"写盘失败：{exc}")
        return 6

    emit("PROGRESS", 100)
    emit(
        "RESULT",
        {
            "dir": str(outdir),
            "files": files,
            "sources": sorted(arrays.keys()),
            "engine": "demucs",
            "model": args.model,
            "seconds": round(time.time() - started, 1),
        },
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
