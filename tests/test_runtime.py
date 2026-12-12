from pathlib import Path

import ai_clip_factory.runtime as runtime
from ai_clip_factory.runtime import bundled_executable


def test_development_lookup_returns_a_command_name_when_not_bundled():
    result = bundled_executable("ffprobe")
    assert isinstance(result, str)
    assert result



def test_development_resources_are_resolved_from_resources_directory():
    expected = Path(runtime.__file__).resolve().parents[2] / "resources" / "models"
    assert runtime.resource_path("models") == expected
