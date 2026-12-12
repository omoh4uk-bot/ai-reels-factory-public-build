"""Background analysis pipeline; models are loaded sequentially and locally."""
from __future__ import annotations

import json
import threading
from pathlib import Path

from PySide6.QtCore import QThread, Signal

from ai_clip_factory.domain import Project
from ai_clip_factory.semantic import AnalysisSettings, QwenSemanticEngine
from ai_clip_factory.speech import WhisperEngine


class AnalysisWorker(QThread):
    progress = Signal(str)
    completed = Signal(object)
    failed = Signal(str)
    stopped = Signal()

    def __init__(self, project: Project, models_root: Path, parent=None):
        super().__init__(parent)
        self.project = project
        self.models_root = Path(models_root)
        self.cancel_event = threading.Event()

    def stop(self):
        self.cancel_event.set()

    def run(self):
        try:
            if not self.project.source_video or not self.project.source_video.is_file():
                raise RuntimeError("Исходное видео проекта не найдено.")

            transcript_file = self.project.folder / "Settings" / "transcript.json"
            if transcript_file.exists():
                self.progress.emit("Загружаю сохранённую расшифровку…")
                from ai_clip_factory.speech import TranscriptSegment
                payload = json.loads(transcript_file.read_text(encoding="utf-8"))
                transcript = [TranscriptSegment(**item) for item in payload]
            else:
                self.progress.emit("Распознавание речи Whisper (CPU INT8)…")
                whisper = WhisperEngine(self.models_root / "whisper", self.project.whisper_model)
                transcript = whisper.transcribe(
                    self.project.source_video,
                    cancel=self.cancel_event,
                    progress=self.progress.emit,
                )
                if self.cancel_event.is_set():
                    self.stopped.emit()
                    return
                transcript_file.parent.mkdir(parents=True, exist_ok=True)
                transcript_file.write_text(
                    json.dumps([s.__dict__ for s in transcript], ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )

            if self.cancel_event.is_set():
                self.stopped.emit()
                return
            if not transcript:
                raise RuntimeError("Whisper не распознала речь в исходном видео.")

            self.progress.emit("Смысловой анализ Qwen…")
            model_file = self.models_root / "qwen" / "qwen2.5-1.5b-instruct.gguf"
            engine = QwenSemanticEngine(model_file)
            settings = AnalysisSettings(
                strictness=self.project.strictness,
                min_duration=self.project.min_duration,
                max_duration=self.project.max_duration,
                profanity_mode=self.project.profanity_mode,
                user_instruction=self.project.user_instruction,
            )
            candidates = engine.analyze(
                transcript, settings, cancel=self.cancel_event, progress=self.progress.emit
            )
            if self.cancel_event.is_set():
                self.stopped.emit()
                return
            self.project.candidates = candidates
            self.project.last_operation = "Анализ завершён"
            from ai_clip_factory.project_store import ProjectStore
            ProjectStore(self.project.folder.parent).save(self.project)
            self.completed.emit(candidates)
        except Exception as exc:
            self.failed.emit(str(exc))
