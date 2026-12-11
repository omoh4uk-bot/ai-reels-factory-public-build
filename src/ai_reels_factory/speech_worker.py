"""Background Whisper transcription task."""

from __future__ import annotations

from pathlib import Path
from typing import Callable

from PySide6.QtCore import QObject, QRunnable, Signal

from ai_reels_factory.engines.speech import LocalSpeechRecognizer, Transcript


class SpeechRecognitionSignals(QObject):
    succeeded = Signal(dict)
    failed = Signal(str)
    progress = Signal(int, str)
    finished = Signal()


RecognizerFactory = Callable[..., LocalSpeechRecognizer]


class SpeechRecognitionTask(QRunnable):
    """Run local Whisper on a worker thread and release it before Qwen can load."""

    def __init__(
        self,
        video_path: str | Path,
        model_path: str | Path,
        *,
        language: str = "ru",
        cpu_threads: int = 4,
        recognizer_factory: RecognizerFactory = LocalSpeechRecognizer,
    ) -> None:
        super().__init__()
        self.setAutoDelete(False)
        self.video_path = Path(video_path)
        self.model_path = Path(model_path)
        self.language = language
        self.cpu_threads = cpu_threads
        self.recognizer_factory = recognizer_factory
        self.signals = SpeechRecognitionSignals()

    def run(self) -> None:
        recognizer = None
        model_released = False
        try:
            recognizer = self.recognizer_factory(
                self.model_path, cpu_threads=self.cpu_threads
            )
            transcript: Transcript = recognizer.transcribe(
                self.video_path,
                language=self.language,
                progress=self.signals.progress.emit,
            )
            # Do not keep Whisper resident while semantic Qwen analysis runs.
            recognizer.unload_model()
            model_released = True
            self.signals.succeeded.emit(transcript.to_dict())
        except Exception as exc:
            self.signals.failed.emit(str(exc))
        finally:
            if recognizer is not None and not model_released:
                try:
                    recognizer.unload_model()
                except Exception:
                    pass
            self.signals.finished.emit()
