"""Каталог моделей распознавания, поставляемых вместе с приложением."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class SpeechModelSpec:
    key: str
    repository: str
    directory_name: str
    label: str


SPEECH_MODELS = {
    "tiny": SpeechModelSpec("tiny", "Systran/faster-whisper-tiny", "whisper-tiny",
                            "Tiny — минимальная нагрузка, черновое распознавание"),
    "base": SpeechModelSpec("base", "Systran/faster-whisper-base", "whisper-base",
                            "Base — предварительный баланс качества и скорости"),
    "small": SpeechModelSpec("small", "Systran/faster-whisper-small", "whisper-small",
                             "Small — выше требования к памяти и скорости"),
}

REQUIRED_MODEL_FILES = ("model.bin", "config.json", "tokenizer.json", "vocabulary.txt")


def model_directory(resource_root: str | Path, model_key: str) -> Path:
    """Вернуть путь к включённой в поставку модели, не скачивая её."""
    try:
        spec = SPEECH_MODELS[model_key]
    except KeyError as exc:
        raise ValueError(f"Неизвестная модель речи: {model_key}") from exc
    return Path(resource_root) / "models" / spec.directory_name


def validate_model_directory(path: str | Path) -> bool:
    """Проверить полный обязательный набор файлов модели CTranslate2."""
    folder = Path(path)
    return folder.is_dir() and all((folder / name).is_file() for name in REQUIRED_MODEL_FILES)
