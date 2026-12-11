"""Локальное распознавание речи через faster-whisper и CTranslate2."""

from __future__ import annotations

import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from ai_reels_factory.engines.media import MediaProbeError, find_ffmpeg_tool
from ai_reels_factory.subtitles import TranscriptWord
from typing import Callable


class SpeechRecognitionError(RuntimeError):
    """Понятная ошибка подготовки аудио или распознавания речи."""


@dataclass(frozen=True, slots=True)
class TranscriptSegment:
    start: float
    end: float
    text: str
    words: tuple[TranscriptWord, ...] = ()

    def to_dict(self) -> dict:
        return {
            "start": self.start,
            "end": self.end,
            "text": self.text,
            "words": [word.to_dict() for word in self.words],
        }

    @classmethod
    def from_dict(cls, data: dict) -> "TranscriptSegment":
        return cls(
            start=float(data["start"]),
            end=float(data["end"]),
            text=str(data["text"]),
            words=tuple(TranscriptWord.from_dict(item) for item in data.get("words", [])),
        )


@dataclass(frozen=True, slots=True)
class Transcript:
    language: str
    language_probability: float
    segments: tuple[TranscriptSegment, ...]

    def to_dict(self) -> dict:
        return {
            "language": self.language,
            "language_probability": self.language_probability,
            "segments": [segment.to_dict() for segment in self.segments],
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Transcript":
        return cls(
            language=str(data["language"]),
            language_probability=float(data["language_probability"]),
            segments=tuple(TranscriptSegment.from_dict(item) for item in data["segments"]),
        )

    @property
    def text(self) -> str:
        return " ".join(segment.text.strip() for segment in self.segments if segment.text.strip())


ProgressCallback = Callable[[int, str], None]

# Required files are based on the upstream Systran/faster-whisper model folders.
# preprocessor_config.json is optional in these model revisions.
REQUIRED_MODEL_FILES = ("model.bin", "config.json", "tokenizer.json", "vocabulary.txt")


def validate_model_bundle(model_path: str | Path) -> Path:
    directory = Path(model_path)
    if not directory.is_dir():
        raise SpeechRecognitionError(
            "Локальная модель Whisper не найдена. " f"Ожидаемый каталог: {directory}"
        )
    missing = [name for name in REQUIRED_MODEL_FILES if not (directory / name).is_file()]
    if missing:
        raise SpeechRecognitionError(
            "Папка модели Whisper неполная. Отсутствуют файлы: " + ", ".join(missing)
        )
    return directory


def extract_audio(video_path: str | Path, destination: str | Path) -> Path:
    source, target = Path(video_path), Path(destination)
    if not source.is_file():
        raise SpeechRecognitionError(f"Видеофайл не найден: {source}")
    try:
        ffmpeg = find_ffmpeg_tool("ffmpeg")
    except MediaProbeError as exc:
        raise SpeechRecognitionError(str(exc)) from exc
    command = [
        ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
        "-i", str(source), "-vn", "-ac", "1", "-ar", "16000",
        "-c:a", "pcm_s16le", str(target),
    ]
    try:
        completed = subprocess.run(command, capture_output=True, text=True, check=False, timeout=1800)
    except subprocess.TimeoutExpired as exc:
        raise SpeechRecognitionError("Подготовка звука превысила допустимое время.") from exc
    if completed.returncode != 0 or not target.is_file():
        detail = (completed.stderr or "неизвестная ошибка FFmpeg").strip()
        raise SpeechRecognitionError(f"Не удалось извлечь звук: {detail[-1200:]}")
    return target


class LocalSpeechRecognizer:
    def __init__(self, model_path: str | Path, *, cpu_threads: int = 4) -> None:
        self.model_path = Path(model_path)
        self.cpu_threads = max(1, cpu_threads)
        self._model = None

    def _load_model(self):
        model_dir = validate_model_bundle(self.model_path)
        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:
            raise SpeechRecognitionError(
                "Компонент распознавания не установлен. В комплект приложения должен входить faster-whisper."
            ) from exc
        if self._model is None:
            try:
                import ctranslate2
                supported = ctranslate2.get_supported_compute_types("cpu")
            except Exception:
                supported = set()
            compute_type = "int8" if "int8" in supported else "float32"
            try:
                self._model = WhisperModel(
                    str(model_dir), device="cpu", compute_type=compute_type,
                    cpu_threads=self.cpu_threads,
                )
            except Exception as exc:
                raise SpeechRecognitionError(f"Не удалось загрузить локальную модель Whisper: {exc}") from exc
        return self._model

    def unload_model(self) -> None:
        """Release Whisper before starting another heavy local AI model."""
        self._model = None

    def transcribe(
        self, video_path: str | Path, *, language: str = "ru",
        progress: ProgressCallback | None = None,
    ) -> Transcript:
        model = self._load_model()
        with tempfile.TemporaryDirectory(prefix="airf-audio-") as temp_dir:
            wav_path = Path(temp_dir) / "audio.wav"
            extract_audio(video_path, wav_path)
            try:
                segments_iter, info = model.transcribe(
                    str(wav_path), language=language, beam_size=1,
                    vad_filter=False, condition_on_previous_text=True,
                    word_timestamps=True,
                )
                result: list[TranscriptSegment] = []
                for item in segments_iter:
                    words = tuple(
                        TranscriptWord(
                            text=str(word.word).strip(),
                            start=float(word.start),
                            end=float(word.end),
                        )
                        for word in (getattr(item, "words", None) or [])
                        if str(getattr(word, "word", "")).strip()
                        and getattr(word, "start", None) is not None
                        and getattr(word, "end", None) is not None
                    )
                    segment = TranscriptSegment(
                        float(item.start), float(item.end), str(item.text).strip(), words
                    )
                    result.append(segment)
                    if progress:
                        progress(int(segment.end), segment.text)
            except Exception as exc:
                raise SpeechRecognitionError(f"Ошибка распознавания речи: {exc}") from exc
        return Transcript(
            language=str(getattr(info, "language", language)),
            language_probability=float(getattr(info, "language_probability", 0.0)),
            segments=tuple(result),
        )
