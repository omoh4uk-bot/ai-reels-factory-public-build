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
        (folder / "LICENSE").write_text("model license", encoding="utf-8")

    qwen = root / "models" / "qwen"
    qwen.mkdir(parents=True)
    for name in ("qwen2.5-1.5b-instruct", "qwen2.5-3b-instruct"):
        (qwen / f"{name}.gguf").write_bytes(b"model")
        (qwen / f"{name}.gguf.LICENSE").write_text("Apache-2.0", encoding="utf-8")


def test_release_asset_preflight_accepts_complete_bundle(tmp_path):
    _make_bundle(tmp_path)
    verify(tmp_path)


def test_release_asset_preflight_rejects_missing_model_license(tmp_path):
    _make_bundle(tmp_path)
    (tmp_path / "models" / "whisper" / "base" / "LICENSE").unlink()

    with pytest.raises(RuntimeError, match="Whisper base"):
        verify(tmp_path)


def test_release_asset_preflight_rejects_missing_ffmpeg_dll(tmp_path):
    _make_bundle(tmp_path)
    (tmp_path / "ffmpeg" / "bin" / "avcodec.dll").unlink()

    with pytest.raises(RuntimeError, match="DLL-зависимости"):
        verify(tmp_path)
