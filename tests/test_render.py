from pathlib import Path
from types import SimpleNamespace

import pytest

from ai_reels_factory.engines.render import (
    RenderError,
    TimeRange,
    build_ffmpeg_render_command,
    shorten_pause_ranges,
)
from ai_reels_factory.subtitles import TranscriptWord


def word(start: float, end: float) -> TranscriptWord:
    return TranscriptWord(text="слово", start=start, end=end)


def test_shortens_only_long_internal_pauses_and_keeps_quarter_second() -> None:
    ranges = shorten_pause_ranges(
        0, 12,
        [word(1, 2), word(2.2, 2.5), word(7, 8), word(8.2, 9)],
        keep_pause_seconds=0.25,
        cut_threshold_seconds=0.8,
    )
    assert ranges == [
        TimeRange(0, 2.625),
        TimeRange(6.875, 12),
    ]


def test_keeps_all_clip_when_no_word_gap_exceeds_threshold() -> None:
    assert shorten_pause_ranges(0, 5, [word(1, 2), word(2.5, 3)]) == [
        TimeRange(0, 5)
    ]


def test_clips_word_timestamps_and_shortens_internal_pause_to_segment_bounds() -> None:
    assert shorten_pause_ranges(3, 7, [word(1, 4), word(6, 9)]) == [
        TimeRange(3, 4.125),
        TimeRange(5.875, 7),
    ]


def test_rejects_invalid_pause_settings() -> None:
    with pytest.raises(ValueError):
        shorten_pause_ranges(0, 5, [], keep_pause_seconds=1, cut_threshold_seconds=1)


def test_rejects_empty_range_list_when_building_export(tmp_path: Path) -> None:
    source = tmp_path / "source.mp4"
    source.write_bytes(b"source")
    with pytest.raises(ValueError):
        build_ffmpeg_render_command("ffmpeg", source, tmp_path / "out.mp4", [])


def test_builds_h264_aac_mp4_concat_command(tmp_path: Path) -> None:
    source = tmp_path / "source.mp4"
    source.write_bytes(b"source")
    command = build_ffmpeg_render_command(
        "ffmpeg.exe", source, tmp_path / "out.mp4",
        [TimeRange(1, 3), TimeRange(8, 10)],
    )
    joined = " ".join(command)
    assert "-filter_complex" in command
    assert "concat=n=2:v=1:a=1" in joined
    assert "-c:v libx264" in joined
    assert "-c:a aac" in joined
    assert "out.mp4" in joined


def test_video_only_source_uses_video_concat_without_audio(tmp_path: Path) -> None:
    source = tmp_path / "source.mp4"
    source.write_bytes(b"source")
    command = build_ffmpeg_render_command(
        "ffmpeg.exe", source, tmp_path / "out.mp4",
        [TimeRange(1, 2)], has_audio=False,
    )
    joined = " ".join(command)
    assert "concat=n=1:v=1:a=0" in joined
    assert "-c:a" not in command



def test_render_publishes_mp4_only_after_success(tmp_path: Path, monkeypatch) -> None:
    import ai_reels_factory.engines.render as render_module

    source = tmp_path / "source.mp4"
    source.write_bytes(b"source")
    destination = tmp_path / "result.mp4"
    destination.write_bytes(b"previous-good-output")

    monkeypatch.setattr(render_module, "find_ffmpeg_tool", lambda _name: "ffmpeg.exe")

    def fake_run(command, **_kwargs):
        Path(command[-1]).write_bytes(b"new-mp4")
        return SimpleNamespace(returncode=0, stderr="")

    monkeypatch.setattr(render_module.subprocess, "run", fake_run)
    result = render_module.render_video(source, destination, [TimeRange(0, 2)])

    assert result == destination
    assert destination.read_bytes() == b"new-mp4"
    assert not (tmp_path / "result.partial.mp4").exists()


def test_failed_render_preserves_previous_mp4_and_removes_partial(tmp_path: Path, monkeypatch) -> None:
    import ai_reels_factory.engines.render as render_module

    source = tmp_path / "source.mp4"
    source.write_bytes(b"source")
    destination = tmp_path / "result.mp4"
    destination.write_bytes(b"previous-good-output")

    monkeypatch.setattr(render_module, "find_ffmpeg_tool", lambda _name: "ffmpeg.exe")

    def fake_run(command, **_kwargs):
        Path(command[-1]).write_bytes(b"broken-partial")
        return SimpleNamespace(returncode=1, stderr="encoding failed")

    monkeypatch.setattr(render_module.subprocess, "run", fake_run)
    with pytest.raises(RenderError, match="encoding failed"):
        render_module.render_video(source, destination, [TimeRange(0, 2)])

    assert destination.read_bytes() == b"previous-good-output"
    assert not (tmp_path / "result.partial.mp4").exists()
