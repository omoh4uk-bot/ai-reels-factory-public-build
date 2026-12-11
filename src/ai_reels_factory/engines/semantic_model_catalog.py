"""Каталог согласованных локальных смысловых моделей Qwen в формате GGUF."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class SemanticModelSpec:
    key: str
    label: str
    repository: str
    filename: str
    directory_name: str
    license_name: str
    non_commercial_only: bool
    default: bool = False


SEMANTIC_MODELS = {
    "qwen2.5-1.5b": SemanticModelSpec(
        key="qwen2.5-1.5b",
        label="Qwen2.5 1.5B Instruct — основная модель",
        repository="Qwen/Qwen2.5-1.5B-Instruct-GGUF",
        filename="qwen2.5-1.5b-instruct-q4_k_m.gguf",
        directory_name="qwen2.5-1.5b-instruct",
        license_name="Apache-2.0",
        non_commercial_only=False,
        default=True,
    ),
    "qwen2.5-3b": SemanticModelSpec(
        key="qwen2.5-3b",
        label="Qwen2.5 3B Instruct — дополнительная модель",
        repository="Qwen/Qwen2.5-3B-Instruct-GGUF",
        filename="qwen2.5-3b-instruct-q4_k_m.gguf",
        directory_name="qwen2.5-3b-instruct",
        license_name="Qwen Research License",
        non_commercial_only=True,
        default=False,
    ),
}


def semantic_model_path(resource_root: str | Path, model_key: str) -> Path:
    """Return a model path inside the local application resource tree."""
    try:
        spec = SEMANTIC_MODELS[model_key]
    except KeyError as exc:
        raise ValueError(f"Неизвестная смысловая модель: {model_key}") from exc
    return Path(resource_root) / "models" / spec.directory_name / spec.filename


def validate_semantic_model(path: str | Path) -> bool:
    """Check that a plausible local GGUF model file is present."""
    model = Path(path)
    try:
        return model.is_file() and model.suffix.lower() == ".gguf" and model.stat().st_size >= 1_000_000
    except OSError:
        return False
