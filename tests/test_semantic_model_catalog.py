from pathlib import Path

import pytest

from ai_reels_factory.engines.semantic_model_catalog import (
    SEMANTIC_MODELS,
    semantic_model_path,
    validate_semantic_model,
)


def test_qwen_15b_is_default_model_and_3b_is_additional() -> None:
    assert SEMANTIC_MODELS["qwen2.5-1.5b"].default is True
    assert SEMANTIC_MODELS["qwen2.5-3b"].default is False
    assert SEMANTIC_MODELS["qwen2.5-1.5b"].repository.endswith("1.5B-Instruct-GGUF")
    assert SEMANTIC_MODELS["qwen2.5-3b"].repository.endswith("3B-Instruct-GGUF")


def test_model_path_uses_local_resource_tree() -> None:
    path = semantic_model_path("C:/AIReelsFactory", "qwen2.5-1.5b")

    assert path == (
        Path("C:/AIReelsFactory")
        / "models"
        / "qwen2.5-1.5b-instruct"
        / "qwen2.5-1.5b-instruct-q4_k_m.gguf"
    )


def test_3b_catalog_marks_research_license_restriction() -> None:
    spec = SEMANTIC_MODELS["qwen2.5-3b"]

    assert spec.non_commercial_only is True
    assert spec.license_name == "Qwen Research License"


def test_model_validation_requires_nontrivial_gguf_file(tmp_path: Path) -> None:
    valid = tmp_path / "model.gguf"
    valid.write_bytes(b"0" * 1_000_000)
    invalid_extension = tmp_path / "model.bin"
    invalid_extension.write_bytes(b"0" * 1_000_000)
    too_small = tmp_path / "small.gguf"
    too_small.write_bytes(b"small")

    assert validate_semantic_model(valid) is True
    assert validate_semantic_model(invalid_extension) is False
    assert validate_semantic_model(too_small) is False
    assert validate_semantic_model(tmp_path / "missing.gguf") is False


def test_unknown_semantic_model_key_is_rejected() -> None:
    with pytest.raises(ValueError, match="Неизвестная"):
        semantic_model_path("C:/AIReelsFactory", "qwen2.5-7b")
