from __future__ import annotations

import re
import threading
import time
from pathlib import Path
from typing import Any

from PySide6.QtCore import QObject, QSize, QThread, QTimer, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from pluginforge.icons import icon
from pluginforge.plugin_api import PluginBase, human_size, open_path
from pluginforge.theme import Theme
from pluginforge.ui_kit import Card, DropZone, LogView, PathPicker, button, label

from audio_engine import (
    AudioError,
    Cancelled,
    find_engine_python,
    find_torch_home,
    probe_audio,
    run_demucs,
    separate_quick,
    to_mp3,
)
from audio_preview import PreviewError, StemPreviewEngine

AUDIO_EXTS = {
    ".mp3", ".wav", ".flac", ".m4a", ".aac", ".ogg", ".opus", ".wma", ".aiff", ".ape",
}


def _safe_dir_name(name: str) -> str:
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip().strip(".")
    return (value or "audio")[:120]


def _unique_dir(path: Path) -> Path:
    if not path.exists() or not any(path.iterdir()):
        return path
    for index in range(2, 1000):
        candidate = path.with_name(f"{path.name} ({index})")
        if not candidate.exists():
            return candidate
    return path


TRACK_LABELS = {
    "vocals": "人声",
    "drums": "鼓",
    "bass": "贝斯",
    "other": "其他",
    "guitar": "吉他",
    "piano": "钢琴",
    "instrumental": "伴奏",
}

TRACK_COLORS = {
    "vocals": "accent_text",
    "drums": "warning",
    "bass": "success",
    "other": "muted",
    "guitar": "accent_hover",
    "piano": "warning",
    "instrumental": "accent_text",
}


class TrackRow(QWidget):
    muteToggled = Signal(str, bool)
    soloToggled = Signal(str, bool)
    volumeChanged = Signal(str, int)

    def __init__(self, key: str, label_text: str, theme: Theme, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.key = key
        self._color_key = TRACK_COLORS.get(key, "accent")
        self.setFixedHeight(34)
        row = QHBoxLayout(self)
        row.setContentsMargins(2, 0, 2, 0)
        row.setSpacing(8)

        self.dot = QLabel()
        self.dot.setFixedSize(9, 9)
        self.name = QLabel(label_text)
        self.name.setProperty("role", "h3")
        self.name.setMinimumWidth(48)
        row.addWidget(self.dot)
        row.addWidget(self.name)

        self.mute = QPushButton("M")
        self.mute.setCheckable(True)
        self.mute.setProperty("chip", "mute")
        self.mute.setToolTip("静音此轨")
        self.mute.setCursor(Qt.CursorShape.PointingHandCursor)
        self.mute.setFixedSize(32, 24)
        self.mute.toggled.connect(lambda checked: self.muteToggled.emit(self.key, checked))
        row.addWidget(self.mute)

        self.solo = QPushButton("S")
        self.solo.setCheckable(True)
        self.solo.setProperty("chip", "solo")
        self.solo.setToolTip("独奏此轨")
        self.solo.setCursor(Qt.CursorShape.PointingHandCursor)
        self.solo.setFixedSize(32, 24)
        self.solo.toggled.connect(lambda checked: self.soloToggled.emit(self.key, checked))
        row.addWidget(self.solo)

        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0, 150)
        self.slider.setValue(100)
        self.slider.setMinimumWidth(80)
        self.slider.setToolTip("此轨音量")
        self.slider.valueChanged.connect(self._on_volume)
        row.addWidget(self.slider, 1)

        self.value = QLabel("100%")
        self.value.setProperty("role", "caption")
        self.value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.value.setFixedWidth(36)
        row.addWidget(self.value)
        self.apply_theme(theme)

    def _on_volume(self, value: int) -> None:
        self.value.setText(f"{value}%")
        self.volumeChanged.emit(self.key, value)

    def apply_theme(self, theme: Theme) -> None:
        color = getattr(theme, self._color_key, theme.accent)
        self.dot.setStyleSheet(f"background: {color}; border-radius: 4px;")

    def reset(self) -> None:
        self.mute.blockSignals(True)
        self.solo.blockSignals(True)
        self.slider.blockSignals(True)
        self.mute.setChecked(False)
        self.solo.setChecked(False)
        self.slider.setValue(100)
        self.value.setText("100%")
        self.mute.blockSignals(False)
        self.solo.blockSignals(False)
        self.slider.blockSignals(False)


class AudioWorker(QObject):
    progress = Signal(int, str)
    log = Signal(str)
    finished = Signal(dict)
    failed = Signal(str)
    cancelled = Signal()

    def __init__(
        self,
        source: str,
        output_dir: str,
        mode: str,
        engine: str,
        model: str,
        make_mp3: bool,
        torch_home: str,
    ) -> None:
        super().__init__()
        self.source = source
        self.output_dir = output_dir
        self.mode = mode
        self.engine = engine
        self.model = model
        self.make_mp3 = make_mp3
        self.torch_home = torch_home
        self.cancel_event = threading.Event()
        self.process_holder: dict[str, Any] = {}

    def cancel(self) -> None:
        self.cancel_event.set()
        process = self.process_holder.get("process")
        if process is not None and process.poll() is None:
            try:
                process.terminate()
            except Exception:
                pass

    def run(self) -> None:
        started = time.time()
        try:
            if self.mode == "demucs":
                result = run_demucs(
                    self.source,
                    self.output_dir,
                    self.engine,
                    model=self.model,
                    torch_home=self.torch_home,
                    progress=lambda p, t: self.progress.emit(p, t),
                    log=lambda text: self.log.emit(text),
                    cancel=self.cancel_event,
                    process_holder=self.process_holder,
                )
            else:
                result = separate_quick(
                    self.source,
                    self.output_dir,
                    progress=lambda p, t: self.progress.emit(p, t),
                    log=lambda text: self.log.emit(text),
                    cancel=self.cancel_event,
                )
            if self.cancel_event.is_set():
                raise Cancelled()
            if self.make_mp3:
                self.progress.emit(97, "正在导出 MP3…")
                mp3_files: dict[str, str] = {}
                for key, name in dict(result.get("files", {})).items():
                    if not str(name).lower().endswith(".wav"):
                        continue
                    source = Path(self.output_dir) / name
                    target = source.with_suffix(".mp3")
                    self.log.emit(f"导出 MP3：{target.name}")
                    if to_mp3(source, target):
                        mp3_files[key] = target.name
                result["mp3"] = mp3_files
            result["elapsed"] = round(time.time() - started, 1)
            self.progress.emit(100, "处理完成")
            self.finished.emit(result)
        except Cancelled:
            self.cancelled.emit()
        except AudioError as exc:
            self.failed.emit(str(exc))
        except Exception as exc:
            self.failed.emit(f"未预期的错误：{exc}")


class Plugin(PluginBase):
    def __init__(self, context) -> None:
        super().__init__(context)
        self.source = ""
        self._alive = True
        self._running = False
        self._theme = context.theme
        self.thread: QThread | None = None
        self.worker: AudioWorker | None = None
        self.last_dir = ""
        self._build()
        self._autodetect_engine(silent=True)

    def create_widget(self):
        return self.page

    # ------------------------------------------------------------------ build
    def _build(self) -> None:
        self.page, body, layout = self.make_page()
        theme = self._theme

        self.drop = DropZone(
            theme,
            "把音频拖到这里",
            "或点击选择文件 · MP3 / WAV / FLAC / M4A / OGG 等",
            AUDIO_EXTS,
            "wave",
            136,
        )
        self.drop.clicked.connect(self._pick_file)
        self.drop.filesDropped.connect(self._drop_files)
        layout.addWidget(self.drop)
        self._build_preview(theme, layout)

        columns = QHBoxLayout()
        columns.setSpacing(15)
        layout.addLayout(columns, 1)
        left = QVBoxLayout()
        left.setSpacing(15)
        columns.addLayout(left, 3)
        right = QVBoxLayout()
        right.setSpacing(15)
        columns.addLayout(right, 2)

        self.file_card = Card("输入音频", "选择后会显示时长与格式信息", "file")
        self.file_card.setMaximumHeight(216)
        left.addWidget(self.file_card)
        self.file_name = label("尚未选择文件", "h2")
        self.file_name.setWordWrap(True)
        self.file_meta = label("拖入或点击上方区域选择音频。", "muted")
        self.file_meta.setWordWrap(True)
        self.file_card.add(self.file_name)
        self.file_card.add(self.file_meta)
        file_actions = QHBoxLayout()
        self.remove_btn = button("移除", theme, "ghost", "close")
        self.remove_btn.clicked.connect(self._clear_file)
        self.remove_btn.setEnabled(False)
        file_actions.addWidget(self.remove_btn)
        file_actions.addStretch(1)
        self.file_card.add(file_actions)

        self.settings_card = Card("分离设置", "快速模式无需任何模型；Demucs 需要本机环境", "settings")
        left.addWidget(self.settings_card)
        self.settings_card.add(label("分离引擎", "h3"))
        self.mode_combo = QComboBox()
        self.mode_combo.addItem("快速分离（内置 DSP，开箱即用）")
        self.mode_combo.addItem("Demucs 高质量（四轨，需要本机 Python + demucs）")
        self.mode_combo.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.mode_combo.setMinimumContentsLength(12)
        self.mode_combo.setCurrentIndex(int(self.ctx.settings.get("audio.mode", 0) or 0))
        self.mode_combo.currentIndexChanged.connect(self._mode_changed)
        self.settings_card.add(self.mode_combo)

        self.engine_box = QWidget()
        engine_layout = QVBoxLayout(self.engine_box)
        engine_layout.setContentsMargins(0, 2, 0, 0)
        engine_layout.setSpacing(7)
        engine_layout.addWidget(label("引擎 Python", "h3"))
        engine_row = QHBoxLayout()
        engine_row.setSpacing(7)
        self.engine_picker = PathPicker(
            theme, "file", "自动检测或选择装有 demucs 的 python.exe", "Python (*.exe);;所有文件 (*.*)"
        )
        self.engine_picker.set_path(str(self.ctx.settings.get("audio.engine_python", "")))
        engine_row.addWidget(self.engine_picker, 1)
        self.detect_btn = button("自动检测", theme, "secondary", "refresh")
        self.detect_btn.clicked.connect(lambda: self._autodetect_engine(silent=False))
        engine_row.addWidget(self.detect_btn)
        engine_layout.addLayout(engine_row)
        self.engine_hint = label("", "caption")
        self.engine_hint.setWordWrap(True)
        engine_layout.addWidget(self.engine_hint)
        engine_layout.addWidget(label("模型", "h3"))
        self.model_combo = QComboBox()
        self.model_combo.addItem("htdemucs · 人声 / 鼓 / 贝斯 / 其他（推荐）", "htdemucs")
        self.model_combo.addItem("htdemucs_6s · 额外拆出吉他 / 钢琴（较慢）", "htdemucs_6s")
        self.model_combo.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.model_combo.setMinimumContentsLength(12)
        self.model_combo.setCurrentIndex(int(self.ctx.settings.get("audio.model", 0) or 0))
        engine_layout.addWidget(self.model_combo)
        self.settings_card.add(self.engine_box)

        self.settings_card.add(label("输出目录", "h3"))
        self.out_picker = PathPicker(theme, "dir", "选择输出文件夹")
        self.out_picker.set_path(
            str(self.ctx.settings.get("audio.output_dir", str(Path.home() / "Music" / "音轨分离")))
        )
        self.settings_card.add(self.out_picker)
        option_row = QHBoxLayout()
        option_row.setSpacing(16)
        self.subfolder_box = QCheckBox("以歌曲名建立子文件夹")
        self.subfolder_box.setChecked(bool(self.ctx.settings.get("audio.subfolder", True)))
        option_row.addWidget(self.subfolder_box)
        self.mp3_box = QCheckBox("同时导出 MP3 320k")
        self.mp3_box.setChecked(bool(self.ctx.settings.get("audio.mp3", False)))
        option_row.addWidget(self.mp3_box)
        option_row.addStretch(1)
        self.settings_card.add(option_row)
        note = label(
            "快速模式使用中置声道与频谱掩膜，适合人声居中的流行歌曲；"
            "Demucs 模式会调用外部 Python，首次使用可能自动下载约 80 MB 模型。",
            "caption",
        )
        note.setWordWrap(True)
        note.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.settings_card.add(note)
        left.addStretch(1)

        self.task_card = Card("分离任务", "输出 24-bit WAV 分轨", "play")
        right.addWidget(self.task_card)
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setTextVisible(False)
        self.task_card.add(self.progress)
        self.stage_label = label("等待开始", "muted")
        self.stage_label.setWordWrap(True)
        self.task_card.add(self.stage_label)
        action_row = QHBoxLayout()
        action_row.setSpacing(8)
        self.start_btn = button("开始分离", theme, "primary", "play")
        self.start_btn.clicked.connect(self._start_or_stop)
        self.start_btn.setEnabled(False)
        action_row.addWidget(self.start_btn, 1)
        self.open_btn = button("打开输出", theme, "secondary", "folder")
        self.open_btn.clicked.connect(self._open_output)
        self.open_btn.setEnabled(False)
        action_row.addWidget(self.open_btn)
        self.task_card.add(action_row)
        self.result_label = label("", "caption")
        self.result_label.setWordWrap(True)
        self.task_card.add(self.result_label)

        self.log_card = Card("日志", "解码、分离与导出过程", "file")
        right.addWidget(self.log_card, 1)
        self.log = LogView(min_height=236)
        self.log_card.add(self.log)

        self._mode_changed()

    # ---------------------------------------------------------------- preview
    def _build_preview(self, theme: Theme, layout: QVBoxLayout) -> None:
        self.preview_engine = StemPreviewEngine(self)
        self.preview_playing = False
        self.preview_dragging = False
        self.preview_duration = 0.0
        self.track_rows: dict[str, TrackRow] = {}
        self.preview_timer = QTimer(self)
        self.preview_timer.setInterval(120)
        self.preview_timer.timeout.connect(self._tick_preview)

        self.preview_card = Card(
            "分轨试听",
            "M 静音 · S 独奏 · 每轨独立调节音量，播放时全部同步",
            "wave",
        )
        self.preview_card.hide()
        layout.addWidget(self.preview_card)

        transport = QHBoxLayout()
        transport.setSpacing(8)
        self.preview_play_btn = button("播放", theme, "primary", "play")
        self.preview_play_btn.setMinimumWidth(88)
        self.preview_play_btn.clicked.connect(self._toggle_preview)
        transport.addWidget(self.preview_play_btn)
        self.preview_stop_btn = button("停止", theme, "secondary", "stop")
        self.preview_stop_btn.clicked.connect(self._stop_preview)
        transport.addWidget(self.preview_stop_btn)
        self.preview_time = label("00:00 / 00:00", "mono")
        self.preview_time.setMinimumWidth(96)
        transport.addWidget(self.preview_time)
        self.preview_seek = QSlider(Qt.Orientation.Horizontal)
        self.preview_seek.setRange(0, 1000)
        self.preview_seek.setValue(0)
        self.preview_seek.setToolTip("拖动定位")
        self.preview_seek.sliderPressed.connect(self._preview_seek_started)
        self.preview_seek.sliderMoved.connect(self._preview_seek_moved)
        self.preview_seek.sliderReleased.connect(self._preview_seek_released)
        transport.addWidget(self.preview_seek, 1)
        transport.addSpacing(10)
        transport.addWidget(label("总音量", "caption"))
        self.master_slider = QSlider(Qt.Orientation.Horizontal)
        self.master_slider.setRange(0, 100)
        self.master_slider.setValue(90)
        self.master_slider.setFixedWidth(92)
        self.master_slider.valueChanged.connect(self._master_volume_changed)
        transport.addWidget(self.master_slider)
        self.master_value = label("90%", "caption")
        self.master_value.setFixedWidth(34)
        transport.addWidget(self.master_value)
        self.preview_card.add(transport)

        self.preview_tracks_box = QWidget()
        self.preview_tracks_layout = QVBoxLayout(self.preview_tracks_box)
        self.preview_tracks_layout.setContentsMargins(0, 0, 0, 0)
        self.preview_tracks_layout.setSpacing(2)
        self.preview_card.add(self.preview_tracks_box)
        self.preview_status = label("", "caption")
        self.preview_status.setWordWrap(True)
        self.preview_status.hide()
        self.preview_card.add(self.preview_status)
        self._set_preview_enabled(False)
        self.preview_engine.set_master_volume(0.9)

    def _set_preview_enabled(self, enabled: bool) -> None:
        for widget in (
            self.preview_play_btn,
            self.preview_stop_btn,
            self.preview_seek,
            self.master_slider,
        ):
            widget.setEnabled(enabled)
        for row in self.track_rows.values():
            row.setEnabled(enabled)

    def _clear_track_rows(self) -> None:
        while self.preview_tracks_layout.count():
            item = self.preview_tracks_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self.track_rows.clear()

    def _load_preview(self, files: dict[str, str], output_dir: str) -> None:
        self._reset_preview(hide=True)
        order = [
            key
            for key in ("vocals", "drums", "bass", "other", "guitar", "piano", "instrumental")
            if key in files
        ]
        if "instrumental" in order and any(
            key in files for key in ("drums", "bass", "other", "guitar", "piano")
        ):
            order.remove("instrumental")
        for key in files:
            if key not in order:
                order.append(key)
        paths = {key: str(Path(output_dir) / files[key]) for key in order}
        try:
            duration = self.preview_engine.load(paths, TRACK_LABELS)
        except PreviewError as exc:
            self.preview_card.show()
            self.preview_status.setText(f"试听不可用：{exc}")
            self.preview_status.show()
            self._set_preview_enabled(False)
            self.log.append_line(f"试听不可用：{exc}")
            return
        self.preview_duration = duration
        self._clear_track_rows()
        for key in order:
            row = TrackRow(key, TRACK_LABELS.get(key, key), self._theme)
            row.muteToggled.connect(self.preview_engine.set_muted)
            row.soloToggled.connect(self.preview_engine.set_solo)
            row.volumeChanged.connect(
                lambda track_key, value: self.preview_engine.set_track_volume(
                    track_key, value / 100.0
                )
            )
            self.preview_tracks_layout.addWidget(row)
            self.track_rows[key] = row
        self.preview_status.hide()
        self.preview_card.show()
        self._set_preview_enabled(True)
        self.preview_play_btn.setEnabled(True)
        self.preview_seek.setValue(0)
        self.preview_time.setText(f"00:00 / {self._fmt_time(duration)}")
        self._update_preview_button()
        self.preview_timer.start()
        self.log.append_line(f"试听已就绪：{len(order)} 轨同步播放")
        QTimer.singleShot(
            120, lambda: self.page.ensureWidgetVisible(self.preview_card, 0, 18)
        )

    def _reset_preview(self, hide: bool = True) -> None:
        self.preview_timer.stop()
        self.preview_playing = False
        self.preview_dragging = False
        self.preview_duration = 0.0
        try:
            self.preview_engine.stop()
        except Exception:
            pass
        try:
            self.preview_engine.close()
        except Exception:
            pass
        self._clear_track_rows()
        if hasattr(self, "preview_seek"):
            self.preview_seek.setValue(0)
            self.preview_time.setText("00:00 / 00:00")
            self.preview_status.hide()
            self._set_preview_enabled(False)
            self._update_preview_button()
        if hide and hasattr(self, "preview_card"):
            self.preview_card.hide()

    def _toggle_preview(self) -> None:
        if not self.preview_engine.loaded:
            return
        try:
            if self.preview_engine.is_playing:
                self.preview_engine.pause()
                self.preview_playing = False
            else:
                self.preview_engine.play()
                self.preview_playing = True
            self.preview_status.hide()
        except PreviewError as exc:
            self.preview_playing = False
            self.preview_status.setText(str(exc))
            self.preview_status.show()
        self._update_preview_button()

    def _stop_preview(self) -> None:
        try:
            self.preview_engine.stop()
        except Exception:
            pass
        self.preview_playing = False
        self.preview_seek.setValue(0)
        self.preview_time.setText(f"00:00 / {self._fmt_time(self.preview_duration)}")
        self._update_preview_button()

    def _preview_seek_started(self) -> None:
        self.preview_dragging = True

    def _preview_seek_moved(self, value: int) -> None:
        if self.preview_duration:
            seconds = self.preview_duration * value / 1000.0
            self.preview_time.setText(
                f"{self._fmt_time(seconds)} / {self._fmt_time(self.preview_duration)}"
            )

    def _preview_seek_released(self) -> None:
        self.preview_dragging = False
        if self.preview_duration:
            seconds = self.preview_duration * self.preview_seek.value() / 1000.0
            try:
                self.preview_engine.seek(seconds)
            except PreviewError as exc:
                self.preview_status.setText(str(exc))
                self.preview_status.show()
            self.preview_time.setText(
                f"{self._fmt_time(seconds)} / {self._fmt_time(self.preview_duration)}"
            )

    def _master_volume_changed(self, value: int) -> None:
        self.master_value.setText(f"{value}%")
        self.preview_engine.set_master_volume(value / 100.0)

    def _tick_preview(self) -> None:
        if not self.preview_engine.loaded:
            return
        duration = self.preview_duration
        if not self.preview_dragging:
            position = min(self.preview_engine.position, duration)
            self.preview_seek.setValue(int(position / duration * 1000) if duration else 0)
            self.preview_time.setText(
                f"{self._fmt_time(position)} / {self._fmt_time(duration)}"
            )
        if self.preview_playing and not self.preview_engine.is_playing:
            self.preview_playing = False
            self._update_preview_button()
            if self.preview_engine.ended:
                self.preview_seek.setValue(1000)
                self.preview_time.setText(
                    f"{self._fmt_time(duration)} / {self._fmt_time(duration)}"
                )

    def _update_preview_button(self) -> None:
        if not hasattr(self, "preview_play_btn"):
            return
        if self.preview_playing:
            text, name = "暂停", "pause"
        else:
            text, name = "播放", "play"
        self.preview_play_btn.setText(text)
        color = self._theme.on_accent
        self.preview_play_btn.setIcon(icon(name, color, 32))
        self.preview_play_btn.setIconSize(QSize(16, 16))

    @staticmethod
    def _fmt_time(seconds: float) -> str:
        seconds = max(0, int(float(seconds or 0.0)))
        minutes = seconds // 60
        return f"{minutes:02d}:{seconds % 60:02d}"

    # ------------------------------------------------------------------ files
    def _pick_file(self) -> None:
        file, _ = QFileDialog.getOpenFileName(
            self.page,
            "选择音频",
            "",
            "音频文件 (*.mp3 *.wav *.flac *.m4a *.aac *.ogg *.opus *.wma *.aiff *.ape);;所有文件 (*.*)",
        )
        if file:
            self._set_file(file)

    def _drop_files(self, paths: list[str]) -> None:
        if not paths:
            return
        if len(paths) > 1:
            self.log.append_line("一次只处理一个文件，已取第一个")
        self._set_file(paths[0])

    def _set_file(self, path: str) -> None:
        if self._running:
            return
        candidate = Path(path)
        if not candidate.exists():
            return
        self.source = str(candidate)
        self.file_name.setText(candidate.name)
        info = probe_audio(candidate)
        size = human_size(candidate.stat().st_size)
        if info.get("duration"):
            seconds = float(info["duration"])
            minutes = int(seconds // 60)
            duration = f"{minutes}:{seconds % 60:04.1f}"
            detail = (
                f"{size}    ·    {duration}    ·    "
                f"{info.get('samplerate', 0)} Hz / {info.get('channels', 0)} 声道"
            )
        else:
            detail = f"{size}    ·    {candidate.suffix.upper().lstrip('.')}"
        self.file_meta.setText(detail)
        self.remove_btn.setEnabled(True)
        self.start_btn.setEnabled(True)
        self.open_btn.setEnabled(False)
        self.progress.setValue(0)
        self.stage_label.setText("准备就绪")
        self.result_label.setText("")
        self.log.append_line(f"已选择：{candidate}")

    def _clear_file(self) -> None:
        if self._running:
            return
        self.source = ""
        self.file_name.setText("尚未选择文件")
        self.file_meta.setText("拖入或点击上方区域选择音频。")
        self.remove_btn.setEnabled(False)
        self.start_btn.setEnabled(False)
        self.stage_label.setText("等待开始")
        self.result_label.setText("")
        self.progress.setValue(0)
        self.open_btn.setEnabled(False)
        self._reset_preview(hide=True)

    # ------------------------------------------------------------------ engine
    def _mode_changed(self, *_args) -> None:
        self.engine_box.setVisible(self.mode_combo.currentIndex() == 1)
        self._update_engine_hint()

    def _autodetect_engine(self, silent: bool = False) -> None:
        preferred = self.engine_picker.path() if hasattr(self, "engine_picker") else ""
        found = find_engine_python(preferred)
        if found:
            self.engine_picker.set_path(found)
            if not silent:
                self.log.append_line(f"检测到 Demucs 环境：{found}")
        elif not silent:
            QMessageBox.information(
                self.page,
                "未检测到 Demucs",
                "没有找到装有 demucs 的 Python 环境。\n\n"
                "快速分离可以直接使用；如需高质量四轨，请安装 Python 依赖 demucs 与 torch，"
                "然后在这里选择对应的 python.exe。",
            )
        self._update_engine_hint()

    def _update_engine_hint(self) -> None:
        if not hasattr(self, "engine_hint"):
            return
        path = self.engine_picker.path()
        if path and Path(path).exists():
            torch_home = find_torch_home()
            suffix = f" · 模型缓存：{torch_home}" if torch_home else " · 首次运行会下载模型"
            self.engine_hint.setText(f"已选择外部引擎{suffix}")
        else:
            self.engine_hint.setText(
                "未检测到 demucs 环境。快速模式不受影响；也可以手动选择 python.exe。"
            )

    # ------------------------------------------------------------------ run
    def _start_or_stop(self) -> None:
        if self._running:
            self._stop()
            return
        self._start()

    def _start(self) -> None:
        if not self.source:
            QMessageBox.information(self.page, "还没有音频", "请先选择一个音频文件。")
            return
        output_base = Path(self.out_picker.path())
        if not str(output_base).strip():
            QMessageBox.warning(self.page, "缺少输出目录", "请选择输出目录。")
            return
        target = output_base
        if self.subfolder_box.isChecked():
            target = _unique_dir(output_base / _safe_dir_name(Path(self.source).stem))
        try:
            target.mkdir(parents=True, exist_ok=True)
        except Exception as exc:
            QMessageBox.warning(self.page, "输出目录不可用", str(exc))
            return
        mode = "demucs" if self.mode_combo.currentIndex() == 1 else "quick"
        engine = self.engine_picker.path()
        if mode == "demucs" and not engine:
            QMessageBox.warning(
                self.page,
                "缺少 Demucs 引擎",
                "当前是 Demucs 高质量模式，请先选择装有 demucs 的 python.exe，"
                "或切换到快速分离。",
            )
            return
        self._save_settings()
        self._reset_preview(hide=True)
        self._running = True
        self.progress.setValue(0)
        self.stage_label.setText("准备中…")
        self.result_label.setText("")
        self.start_btn.setText("停止")
        self._set_variant(self.start_btn, "danger")
        self.start_btn.setEnabled(True)
        self.remove_btn.setEnabled(False)
        self.open_btn.setEnabled(False)
        self.log.clear_log()
        self.log.append_line(
            f"开始分离：{Path(self.source).name}  ·  "
            f"{'Demucs ' + self.model_combo.currentData() if mode == 'demucs' else '快速 DSP'}"
        )
        self.last_dir = str(target)

        self.thread = QThread(self.page)
        self.worker = AudioWorker(
            self.source,
            str(target),
            mode,
            engine,
            str(self.model_combo.currentData()),
            self.mp3_box.isChecked(),
            find_torch_home(),
        )
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.progress.connect(self._on_progress)
        self.worker.log.connect(self.log.append_line)
        self.worker.finished.connect(self._on_finished)
        self.worker.failed.connect(self._on_failed)
        self.worker.cancelled.connect(self._on_cancelled)
        self.worker.finished.connect(self.thread.quit)
        self.worker.failed.connect(self.thread.quit)
        self.worker.cancelled.connect(self.thread.quit)
        self.thread.finished.connect(self._on_thread_finished)
        self.thread.start()

    def _stop(self) -> None:
        if not self._running or not self.worker:
            return
        self.stage_label.setText("正在停止…")
        self.start_btn.setEnabled(False)
        self.worker.cancel()

    def _on_progress(self, value: int, text: str) -> None:
        self.progress.setValue(max(0, min(100, value)))
        self.stage_label.setText(text)

    def _on_finished(self, result: dict) -> None:
        self._running = False
        files = dict(result.get("files", {}))
        mp3 = dict(result.get("mp3", {}))
        self.progress.setValue(100)
        names = "、".join(files.keys()) if files else "分轨"
        self.stage_label.setText(f"完成 · {names}")
        self.result_label.setText(
            f"输出目录：{result.get('dir', self.last_dir)}    ·    "
            f"耗时 {result.get('elapsed', 0):.1f} 秒"
            + (f"    ·    MP3 {len(mp3)} 个" if mp3 else "")
        )
        self.log.append_line(f"分离完成，共 {len(files)} 个 WAV" + (f"、{len(mp3)} 个 MP3" if mp3 else ""))
        for name in files.values():
            self.log.append_line(f"  {name}")
        self.open_btn.setEnabled(True)
        self._reset_start_button()
        self._load_preview(files, str(result.get("dir", self.last_dir)))

    def _on_failed(self, message: str) -> None:
        self._running = False
        self.stage_label.setText("分离失败")
        self.log.append_line(f"错误：{message}")
        self._reset_start_button()
        QMessageBox.warning(self.page, "分离失败", message)

    def _on_cancelled(self) -> None:
        self._running = False
        self.stage_label.setText("已停止")
        self.log.append_line("任务已停止，已写入的部分文件会保留。")
        self._reset_start_button()

    def _reset_start_button(self) -> None:
        self.start_btn.setText("开始分离")
        self._set_variant(self.start_btn, "primary")
        self.start_btn.setEnabled(bool(self.source))
        self.remove_btn.setEnabled(bool(self.source) and not self._running)

    def _set_variant(self, widget, variant: str) -> None:
        widget.setProperty("variant", variant)
        widget.style().unpolish(widget)
        widget.style().polish(widget)
        color = self._theme.on_accent if variant == "primary" else self._theme.text
        widget.setIcon(icon("play", color, 32))
        widget.setIconSize(QSize(16, 16))

    def _on_thread_finished(self) -> None:
        if self.thread:
            self.thread.deleteLater()
        self.thread = None
        self.worker = None
        self._reset_start_button()

    def _open_output(self) -> None:
        path = self.last_dir or self.out_picker.path()
        if path:
            open_path(path)

    # ------------------------------------------------------------------ theme
    def apply_theme(self, theme: Theme) -> None:
        self._theme = theme
        if getattr(self, "page", None) is None:
            return
        self.page.setPalette(theme.palette())
        self.page.setStyleSheet(theme.qss(scope=f"PluginPage_{self.manifest.id}"))
        self.drop.apply_theme(theme)
        for card in (
            self.file_card,
            self.settings_card,
            self.task_card,
            self.preview_card,
            self.log_card,
        ):
            card.apply_theme(theme)
        self.detect_btn.setIcon(icon("refresh", theme.text, 32))
        self.detect_btn.setIconSize(QSize(16, 16))
        self.open_btn.setIcon(icon("folder", theme.text, 32))
        self.open_btn.setIconSize(QSize(16, 16))
        self.remove_btn.setIcon(icon("close", theme.muted, 32))
        self.remove_btn.setIconSize(QSize(16, 16))
        self.preview_stop_btn.setIcon(icon("stop", theme.text, 32))
        self.preview_stop_btn.setIconSize(QSize(16, 16))
        for row in self.track_rows.values():
            row.apply_theme(theme)
        variant = str(self.start_btn.property("variant") or "primary")
        color = theme.on_accent if variant == "primary" else theme.text
        self.start_btn.setIcon(icon("play", color, 32))
        self.start_btn.setIconSize(QSize(16, 16))
        self._update_preview_button()

    def activate(self) -> None:
        if self.preview_card.isVisible() and self.preview_engine.loaded:
            self.preview_timer.start()

    def deactivate(self) -> None:
        if self.preview_playing:
            try:
                self.preview_engine.pause()
            except Exception:
                pass
            self.preview_playing = False
            self._update_preview_button()
        self.preview_timer.stop()

    def _save_settings(self) -> None:
        settings = self.ctx.settings
        settings.set("audio.mode", self.mode_combo.currentIndex(), save=False)
        settings.set("audio.model", self.model_combo.currentIndex(), save=False)
        settings.set("audio.engine_python", self.engine_picker.path(), save=False)
        settings.set("audio.output_dir", self.out_picker.path(), save=False)
        settings.set("audio.subfolder", self.subfolder_box.isChecked(), save=False)
        settings.set("audio.mp3", self.mp3_box.isChecked(), save=True)

    def shutdown(self) -> None:
        self._alive = False
        self._save_settings()
        if hasattr(self, "preview_timer"):
            self.preview_timer.stop()
        if hasattr(self, "preview_engine"):
            self.preview_engine.close()
        if self.worker:
            self.worker.cancel()
        if self.thread:
            self.thread.quit()
            self.thread.wait(6000)
