from ai_clip_factory.runtime import bundled_executable


def test_development_lookup_returns_a_command_name_when_not_bundled():
    result = bundled_executable("ffprobe")
    assert isinstance(result, str)
    assert result
