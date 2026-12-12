"""Single embedded vertical video player with seek, frame stepping, and timeline zoom."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QSlider, QVBoxLayout, QWidget


class VideoPlayer(QWidget):
    position_changed = Signal(float)
    playback_state_changed = Signal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.player.setAudioOutput(self.audio)
        self.video = QVideoWidget(self)
        self.player.setVideoOutput(self.video)
        self.fps = 30.0
        self.duration_ms = 0
        self.zoom = 1
        self._updating_slider = False

        self.play_button = QPushButton("Воспроизвести")
        self.play_button.clicked.connect(self.toggle_play)
        self.time_label = QLabel("00:00 / 00:00")
        self.timeline = QSlider(Qt.Orientation.Horizontal)
        self.timeline.sliderMoved.connect(self.player.setPosition)
        self.player.positionChanged.connect(self._position_changed)
        self.player.durationChanged.connect(self._duration_changed)
        self.player.playbackStateChanged.connect(self._playback_changed)

        zoom_out = QPushButton("−")
        zoom_in = QPushButton("+")
        zoom_out.clicked.connect(lambda: self.set_zoom(self.zoom - 1))
        zoom_in.clicked.connect(lambda: self.set_zoom(self.zoom + 1))
        controls = QHBoxLayout()
        controls.addWidget(self.play_button)
        controls.addWidget(self.timeline, 1)
        controls.addWidget(self.time_label)
        controls.addWidget(zoom_out)
        controls.addWidget(zoom_in)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.video, 1)
        layout.addLayout(controls)

        QShortcut(QKeySequence(Qt.Key.Key_Space), self, activated=self.toggle_play)
        QShortcut(QKeySequence(Qt.Key.Key_Left), self, activated=lambda: self.step_frame(-1))
        QShortcut(QKeySequence(Qt.Key.Key_Right), self, activated=lambda: self.step_frame(1))

    def load(self, path: Path, fps: float = 30.0):
        self.player.stop()
        self.fps = fps if fps > 0 else 30.0
        self.player.setSource(QUrl.fromLocalFile(str(Path(path).resolve())))

    def toggle_play(self):
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
        else:
            self.player.play()

    def step_frame(self, direction: int):
        frame_ms = max(1, round(1000 / self.fps))
        self.player.pause()
        self.player.setPosition(max(0, min(self.duration_ms, self.player.position() + direction * frame_ms)))

    def set_zoom(self, value: int):
        self.zoom = max(1, min(8, value))
        self._update_window(self.player.position())

    def _duration_changed(self, duration: int):
        self.duration_ms = duration
        self._update_window(self.player.position())

    def _position_changed(self, position: int):
        self._update_window(position)
        self.time_label.setText(f"{self._time(position)} / {self._time(self.duration_ms)}")
        self.position_changed.emit(position / 1000.0)

    def _update_window(self, position: int):
        span = max(15000, self.duration_ms // self.zoom) if self.duration_ms else 60000
        if self.zoom == 1:
            start, end = 0, max(1, self.duration_ms)
        else:
            start = max(0, position - span // 2)
            end = min(self.duration_ms, start + span)
            start = max(0, end - span)
        self._updating_slider = True
        self.timeline.setRange(int(start), max(int(start) + 1, int(end)))
        self.timeline.setValue(max(int(start), min(int(end), int(position))))
        self.timeline.setSingleStep(max(1, round(1000 / self.fps)))
        self.timeline.setPageStep(max(1000, span // 10))
        self._updating_slider = False

    def _playback_changed(self, state):
        playing = state == QMediaPlayer.PlaybackState.PlayingState
        self.play_button.setText("Пауза" if playing else "Воспроизвести")
        self.playback_state_changed.emit(playing)

    @staticmethod
    def _time(milliseconds: int) -> str:
        seconds = max(0, milliseconds // 1000)
        return f"{seconds // 60:02d}:{seconds % 60:02d}"
