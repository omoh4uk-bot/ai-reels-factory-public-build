"""Local Whisper transcription. Models are never switched automatically."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable


@dataclass(frozen=True)
class TranscriptSegment:
    start: float
    end: float
    text: str
    words: list[dict] = field(default_factory=list)


class SpeechError(RuntimeError):
    pass


class WhisperEngine:
    SUPPORTED_MODELS = {"tiny", "base", "small"}

    def __init__(self, model_dir: Path, model_name: str = "base"):
        if model_name not in self.SUPPORTED_MODELS:
            raise ValueError(f"Неизвестная модель Whisper: {model_name}")
        self.model_dir = Path(model_dir)
        self.model_name = model_name
        self._model = None

    def load(self):
        if self._model is not None:
            return self._model
        model_path = self.model_dir / self.model_name
        if not model_path.is_dir():
            raise SpeechError(f"Локальная модель Whisper не установлена: {model_path}")
        try:
            from faster_whisper import WhisperModel
            self._model = WhisperModel(
                str(model_path),
                device="cpu",
                compute_type="int8",
            )
        except Exception as exc:
            raise SpeechError(
                f"Не удалось загрузить Whisper {self.model_name}. "
                "Проверьте наличие локальной модели и свободную RAM. "
                f"Подробности: {exc}"
            ) from exc
        return self._model

    def transcribe(
        self,
        video_path: Path,
        cancel=None,
        progress: Callable[[str], None] | None = None,
    ) -> list[TranscriptSegment]:
        model = self.load()
        try:
            segments, _info = model.transcribe(
                str(video_path),
                language="ru",
                task="transcribe",
                beam_size=5,
                vad_filter=False,
                word_timestamps=True,
                condition_on_previous_text=True,
            )
            output = []
            for segment in segments:
                if cancel is not None and cancel.is_set():
                    break
                text = segment.text.strip()
                if text:
                    words = [
                        {"start": float(word.start), "end": float(word.end), "text": word.word.strip()}
                        for word in (segment.words or [])
                        if word.start is not None and word.end is not None
                    ]
                    output.append(TranscriptSegment(float(segment.start), float(segment.end), text, words))
                    if progress:
                        progress(f"Распознано до {float(segment.end):.0f} сек.")
            return output
        except Exception as exc:
            raise SpeechError(f"Ошибка распознавания речи: {exc}") from exc
        finally:
            self._model = None
