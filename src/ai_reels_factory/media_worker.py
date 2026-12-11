"""Background inspection of selected videos for the Qt interface."""
from __future__ import annotations

from PySide6.QtCore import QObject, QRunnable, Signal, Slot

from ai_reels_factory.engines.media import (
    MediaProbeError,
    inspect_video,
    validate_source_video,
)


class MediaInspectionSignals(QObject):
    succeeded = Signal(str, str, object)
    failed = Signal(str)
    finished = Signal()


class MediaInspectionTask(QRunnable):
    """Inspect and validate a source video without blocking the UI thread."""

    def __init__(self, project_name: str, video_path: str) -> None:
        super().__init__()
        self.project_name = project_name
        self.video_path = video_path
        self.signals = MediaInspectionSignals()

    @Slot()
    def run(self) -> None:
        try:
            info = inspect_video(self.video_path)
            validate_source_video(info)
        except MediaProbeError as exc:
            self.signals.failed.emit(str(exc))
        except Exception as exc:  # Keep unexpected worker errors visible to the UI.
            self.signals.failed.emit(f"Не удалось проверить видео: {exc}")
        else:
            self.signals.succeeded.emit(self.project_name, self.video_path, info)
        finally:
            self.signals.finished.emit()


class FrameExtractionSignals(QObject):
    succeeded = Signal(str, str, str)
    failed = Signal(str)
    finished = Signal()


class FrameExtractionTask(QRunnable):
    """Extract a still preview frame in a worker thread."""

    def __init__(self, video_path: str, timestamp_seconds: float, output_path: str) -> None:
        super().__init__()
        self.video_path = video_path
        self.timestamp_seconds = timestamp_seconds
        self.output_path = output_path
        self.signals = FrameExtractionSignals()

    @Slot()
    def run(self) -> None:
        from ai_reels_factory.engines.media import extract_video_frame

        try:
            frame = extract_video_frame(
                self.video_path, self.timestamp_seconds, self.output_path
            )
        except Exception as exc:
            self.signals.failed.emit(f"Не удалось подготовить предпросмотр: {exc}")
        else:
            self.signals.succeeded.emit(
                self.video_path, self.output_path, str(frame)
            )
        finally:
            self.signals.finished.emit()
