from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest

_SPEC = spec_from_file_location(
    "verify_release_assets", Path(__file__).parents[1] / "tools" / "verify_release_assets.py"
)
_MODULE = module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MODULE)
verify = _MODULE.verify


def _make_bundle(root: Path) -> None:
    ffmpeg_bin = root / "ffmpeg" / "bin"
    ffmpeg_bin.mkdir(parents=True)
    for name in ("ffmpeg.exe", "ffprobe.exe", "avcodec.dll"):
        (ffmpeg_bin / name).write_bytes(b"binary")
    (root / "ffmpeg" / "LICENSE.txt").write_text("FFmpeg license", encoding="utf-8")

    for name in ("tiny", "base", "small"):
        folder = root / "models" / "whisper" / name
        folder.mkdir(parents=True)
        (folder / "config.json").write_text("{}", encoding="utf-8")
        (folder / "model.bin").write_bytes(b"model")
        (folder / "README.md").write_text("---\nlicense: mit\n---\nModel card", encoding="utf-8")

    qwen = root / "models" / "qwen"
    qwen.mkdir(parents=True)
    for name in ("qwen2.5-1.5b-instruct", "qwen2.5-3b-instruct"):
        (qwen / f"{name}.gguf").write_bytes(b"model")
        (qwen / f"{name}.gguf.LICENSE").write_text("Apache-2.0", encoding="utf-8")

    manifest = {
        "whisper": {
            name: {"repository": f"Systran/faster-whisper-{name}", "revision": "abc123"}
            for name in ("tiny", "base", "small")
        },
        "qwen": {
            f"{name}.gguf": {"repository": "Qwen/Qwen2.5-GGUF", "revision": "def456"}
            for name in ("qwen2.5-1.5b-instruct", "qwen2.5-3b-instruct")
        },
    }
    import json
    (root / "models" / "MODEL_SOURCES.json").write_text(
        json.dumps(manifest), encoding="utf-8"
    )


def test_release_asset_preflight_accepts_complete_bundle(tmp_path):
    _make_bundle(tmp_path)
    verify(tmp_path)


def test_release_asset_preflight_rejects_missing_whisper_model_card_license(tmp_path):
    _make_bundle(tmp_path)
    (tmp_path / "models" / "whisper" / "base" / "README.md").write_text("Model card without license metadata", encoding="utf-8")

    with pytest.raises(RuntimeError, match="Whisper base"):
        verify(tmp_path)


def test_release_asset_preflight_rejects_missing_ffmpeg_dll(tmp_path):
    _make_bundle(tmp_path)
    (tmp_path / "ffmpeg" / "bin" / "avcodec.dll").unlink()

    with pytest.raises(RuntimeError, match="DLL-зависимости"):
        verify(tmp_path)


def test_release_asset_preflight_rejects_missing_model_provenance(tmp_path):
    _make_bundle(tmp_path)
    (tmp_path / "models" / "MODEL_SOURCES.json").unlink()

    with pytest.raises(RuntimeError, match="манифест"):
        verify(tmp_path)


def test_release_asset_preflight_rejects_duplicate_qwen_source_copy(tmp_path):
    _make_bundle(tmp_path)
    duplicate = tmp_path / "models" / "qwen" / "qwen2.5-1.5b-instruct-q4_k_m.gguf"
    duplicate.write_bytes(b"duplicate-model")

    with pytest.raises(RuntimeError, match="лишние исходные копии Qwen"):
        verify(tmp_path)


def test_release_asset_preflight_rejects_hugging_face_cache_metadata(tmp_path):
    _make_bundle(tmp_path)
    cache = tmp_path / "models" / "whisper" / "small" / ".cache" / "huggingface"
    cache.mkdir(parents=True)
    (cache / "CACHEDIR.TAG").write_text("cache marker", encoding="utf-8")

    with pytest.raises(RuntimeError, match="служебные кэши"):
        verify(tmp_path)
