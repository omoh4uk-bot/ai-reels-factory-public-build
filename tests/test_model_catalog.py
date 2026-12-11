from pathlib import Path

import pytest

from ai_reels_factory.engines.model_catalog import (
    REQUIRED_MODEL_FILES,
    SPEECH_MODELS,
    model_directory,
    validate_model_directory,
)


def test_catalog_contains_multilingual_models():
    assert set(SPEECH_MODELS) == {"tiny", "base", "small"}
    assert all("faster-whisper-" in item.repository for item in SPEECH_MODELS.values())


def test_model_directory_is_local_and_does_not_download(tmp_path: Path):
    result = model_directory(tmp_path, "base")
    assert result == tmp_path / "models" / "whisper-base"
    assert not result.exists()


def test_unknown_model_is_rejected(tmp_path: Path):
    with pytest.raises(ValueError, match="Неизвестная модель"):
        model_directory(tmp_path, "large")


def test_model_validation_requires_complete_bundle(tmp_path: Path):
    model = tmp_path / "model"
    model.mkdir()
    for filename in REQUIRED_MODEL_FILES:
        (model / filename).write_text("test", encoding="utf-8")
    assert validate_model_directory(model)
    (model / "vocabulary.txt").unlink()
    assert not validate_model_directory(model)
