"""Background task for local, sequential Qwen semantic analysis."""

from __future__ import annotations

from pathlib import Path
from typing import Callable

from PySide6.QtCore import QObject, QRunnable, Signal

from ai_reels_factory.engines.local_qwen import LocalQwenRunner
from ai_reels_factory.engines.semantic_analysis import AnalysisSettings, analyze_transcript
from ai_reels_factory.engines.speech import Transcript


class SemanticAnalysisSignals(QObject):
    succeeded = Signal(dict)
    failed = Signal(str)
    progress = Signal(int, int)
    finished = Signal()


RunnerFactory = Callable[..., LocalQwenRunner]


class SemanticAnalysisTask(QRunnable):
    """Run all transcript chunks sequentially using one temporary local Qwen process."""

    def __init__(
        self,
        transcript: Transcript,
        *,
        executable: str | Path,
        model_path: str | Path,
        source_duration_seconds: float,
        settings: AnalysisSettings | None = None,
        threads: int = 4,
        context_size: int = 8192,
        runner_factory: RunnerFactory = LocalQwenRunner,
    ) -> None:
        super().__init__()
        self.setAutoDelete(False)
        self.transcript = transcript
        self.executable = Path(executable)
        self.model_path = Path(model_path)
        self.source_duration_seconds = source_duration_seconds
        self.settings = settings or AnalysisSettings()
        self.threads = threads
        self.context_size = context_size
        self.runner_factory = runner_factory
        self.signals = SemanticAnalysisSignals()

    def run(self) -> None:
        try:
            # One process handles every chunk and the global ranking pass.
            with self.runner_factory(
                self.executable,
                self.model_path,
                threads=self.threads,
                context_size=self.context_size,
            ) as runner:
                collection = analyze_transcript(
                    self.transcript,
                    runner,
                    settings=self.settings,
                    source_duration_seconds=self.source_duration_seconds,
                    progress=self.signals.progress.emit,
                )
            self.signals.succeeded.emit(collection.to_dict())
        except Exception as exc:
            self.signals.failed.emit(str(exc))
        finally:
            self.signals.finished.emit()
