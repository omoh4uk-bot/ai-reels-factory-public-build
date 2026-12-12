from pathlib import Path

from ai_clip_factory.runtime import resource_path


def test_bundled_model_roots_resolve_inside_single_resources_directory():
    resources = resource_path("")
    assert resource_path("models") == resources / "models"
    assert resource_path("models/whisper") == resources / "models" / "whisper"
    assert resource_path("ffmpeg/bin/ffmpeg.exe") == resources / "ffmpeg" / "bin" / "ffmpeg.exe"
