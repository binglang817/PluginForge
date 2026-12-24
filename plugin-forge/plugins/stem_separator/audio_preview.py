"""分轨试听引擎：基于 sounddevice + soundfile 的实时混音输出。

不预加载整首歌，回调里按块读取各分轨 WAV，因此多轨同步、静音、独奏、
音量调整都能实时生效，内存占用也很低。
"""
from __future__ import annotations

import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

import numpy as np
import soundfile as sf

from PySide6.QtCore import QObject


class PreviewError(Exception):
    pass


@dataclass
class PreviewTrack:
    key: str
    label: str
    path: str
    handle: sf.SoundFile
    volume: float = 1.0
    muted: bool = False
    solo: bool = False


class StemPreviewEngine(QObject):
    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._tracks: list[PreviewTrack] = []
        self._by_key: dict[str, PreviewTrack] = {}
        self._stream = None
        self._lock = threading.RLock()
        self._frame = 0
        self._total_frames = 0
        self._samplerate = 44100
        self._playing = False
        self._ended = False
        self._master = 0.9
        self._closed = True

    # ------------------------------------------------------------------ load
    def load(self, paths: Mapping[str, str], labels: Mapping[str, str] | None = None) -> float:
        self.close()
        labels = labels or {}
        tracks: list[PreviewTrack] = []
        for key, path in paths.items():
            source = Path(path)
            if not source.exists():
                continue
            try:
                handle = sf.SoundFile(str(source))
            except Exception as exc:
                raise PreviewError(f"无法读取分轨 {source.name}：{exc}") from exc
            if handle.channels < 1:
                handle.close()
                continue
            tracks.append(
                PreviewTrack(
                    key=str(key),
                    label=labels.get(str(key), str(key)),
                    path=str(source),
                    handle=handle,
                )
            )
        if not tracks:
            raise PreviewError("没有可试听的分轨文件")
        rates = {int(track.handle.samplerate) for track in tracks}
        if len(rates) != 1:
            for track in tracks:
                track.handle.close()
            raise PreviewError("分轨采样率不一致，无法同步试听")
        self._samplerate = rates.pop()
        self._total_frames = max(len(track.handle) for track in tracks)
        with self._lock:
            self._tracks = tracks
            self._by_key = {track.key: track for track in tracks}
            self._frame = 0
            self._playing = False
            self._ended = False
            self._closed = False
        self._open_stream()
        return self.duration

    def _open_stream(self) -> None:
        try:
            import sounddevice as sd
        except Exception as exc:
            self.close()
            raise PreviewError(
                "试听组件 sounddevice 不可用，请检查 PortAudio 音频库是否随程序打包。"
            ) from exc
        try:
            self._stream = sd.OutputStream(
                samplerate=self._samplerate,
                channels=2,
                dtype="float32",
                blocksize=1024,
                callback=self._callback,
            )
        except Exception as exc:
            self.close()
            raise PreviewError(f"无法打开音频输出设备：{exc}") from exc

    # -------------------------------------------------------------- callback
    def _callback(self, outdata, frames, _time_info, _status) -> None:
        outdata.fill(0)
        with self._lock:
            if self._closed or not self._playing:
                return
            if self._frame >= self._total_frames:
                self._ended = True
                self._playing = False
                return
            count = min(int(frames), self._total_frames - self._frame)
            if count <= 0:
                self._ended = True
                return
            any_solo = any(track.solo for track in self._tracks)
            mix = np.zeros((count, 2), dtype=np.float32)
            start = self._frame
            for track in self._tracks:
                if track.muted or (any_solo and not track.solo):
                    continue
                try:
                    track.handle.seek(start)
                    data = track.handle.read(count, dtype="float32", always_2d=True)
                except Exception:
                    continue
                if data.size == 0:
                    continue
                if data.shape[1] == 1:
                    data = np.repeat(data, 2, axis=1)
                elif data.shape[1] > 2:
                    data = data[:, :2]
                if len(data) < count:
                    data = np.pad(data, ((0, count - len(data)), (0, 0)))
                mix += data * float(track.volume)
            mix *= float(self._master)
            np.clip(mix, -1.0, 1.0, out=mix)
            outdata[:count] = mix
            self._frame += count
            if self._frame >= self._total_frames:
                self._ended = True

    # --------------------------------------------------------------- control
    def play(self) -> None:
        if self._stream is None or self._closed:
            raise PreviewError("试听引擎尚未加载")
        with self._lock:
            if self._frame >= self._total_frames:
                self._frame = 0
            self._ended = False
            self._playing = True
        try:
            # 播放到结尾后 PortAudio 流仍在运行，重新播放前要先停掉。
            if getattr(self._stream, "active", False):
                self._stream.stop()
            self._stream.start()
        except Exception as exc:
            with self._lock:
                self._playing = False
            raise PreviewError(f"无法开始播放：{exc}") from exc

    def pause(self) -> None:
        with self._lock:
            self._playing = False
        if self._stream is not None:
            try:
                self._stream.stop()
            except Exception:
                pass

    def stop(self) -> None:
        with self._lock:
            self._playing = False
            self._ended = False
            self._frame = 0
        if self._stream is not None:
            try:
                self._stream.stop()
            except Exception:
                pass

    def seek(self, seconds: float) -> None:
        was_playing = self.is_playing
        if was_playing:
            self.pause()
        with self._lock:
            frame = int(max(0.0, float(seconds)) * self._samplerate)
            self._frame = min(frame, max(0, self._total_frames - 1))
            self._ended = False
        if was_playing:
            self.play()

    def set_master_volume(self, value: float) -> None:
        with self._lock:
            self._master = max(0.0, min(1.0, float(value)))

    def set_track_volume(self, key: str, value: float) -> None:
        with self._lock:
            track = self._by_key.get(key)
            if track:
                track.volume = max(0.0, min(1.5, float(value)))

    def set_muted(self, key: str, muted: bool) -> None:
        with self._lock:
            track = self._by_key.get(key)
            if track:
                track.muted = bool(muted)

    def set_solo(self, key: str, solo: bool) -> None:
        with self._lock:
            track = self._by_key.get(key)
            if track:
                track.solo = bool(solo)

    def close(self) -> None:
        stream = self._stream
        self._stream = None
        with self._lock:
            self._playing = False
            self._closed = True
            tracks = list(self._tracks)
            self._tracks = []
            self._by_key = {}
            self._frame = 0
            self._total_frames = 0
        if stream is not None:
            try:
                stream.stop()
            except Exception:
                pass
            try:
                stream.close()
            except Exception:
                pass
        for track in tracks:
            try:
                track.handle.close()
            except Exception:
                pass

    # ------------------------------------------------------------- properties
    @property
    def duration(self) -> float:
        if not self._samplerate:
            return 0.0
        return self._total_frames / float(self._samplerate)

    @property
    def position(self) -> float:
        return self._frame / float(self._samplerate or 1)

    @property
    def is_playing(self) -> bool:
        with self._lock:
            return bool(self._playing)

    @property
    def ended(self) -> bool:
        with self._lock:
            return bool(self._ended)

    @property
    def loaded(self) -> bool:
        with self._lock:
            return bool(self._tracks)
