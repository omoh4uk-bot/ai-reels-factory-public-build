import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from ai_reels_factory.engines.media import MediaProbeError, inspect_video, validate_source_video


def _fake_result(payload: dict, returncode: int = 0, stderr: str = ""):
    return SimpleNamespace(
        returncode=returncode,
        stdout=json.dumps(payload),
        stderr=stderr,
    )


def test_inspects_video_metadata_without_modifying_source(tmp_path, monkeypatch) -> None:
    video = tmp_path / "original.mov"
    video.write_bytes(b"source-video")
    ffprobe = tmp_path / "ffprobe.exe"
    ffprobe.write_bytes(b"binary-placeholder")
    payload = {
        "format": {"duration": "541.25"},
        "streams": [
            {
                "codec_type": "video",
                "codec_name": "hevc",
                "width": 1920,
                "height": 1080,
                "avg_frame_rate": "30000/1001",
            },
            {"codec_type": "audio", "codec_name": "aac"},
        ],
    }
    calls = []

    def fake_run(command, **kwargs):
        calls.append((command, kwargs))
        return _fake_result(payload)

    monkeypatch.setattr(subprocess, "run", fake_run)
    before = video.read_bytes()

    info = inspect_video(video, ffprobe)

    assert info.duration_seconds == 541.25
    assert (info.width, info.height) == (1920, 1080)
    assert info.frame_rate == pytest.approx(29.97, abs=0.001)
    assert info.video_codec == "hevc"
    assert info.audio_codec == "aac"
    assert info.has_audio is True
    assert info.file_size_bytes == len(before)
    assert video.read_bytes() == before
    assert calls[0][1]["timeout"] == 30


def test_reports_video_without_audio(tmp_path, monkeypatch) -> None:
    video = tmp_path / "silent.mp4"
    video.write_bytes(b"video")
    ffprobe = tmp_path / "ffprobe.exe"
    ffprobe.write_bytes(b"tool")
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *_args, **_kwargs: _fake_result(
            {
                "format": {"duration": "12"},
                "streams": [
                    {
                        "codec_type": "video",
                        "codec_name": "h264",
                        "width": 720,
                        "height": 1280,
                        "r_frame_rate": "25/1",
                    }
                ],
            }
        ),
    )

    info = inspect_video(video, ffprobe)

    assert info.has_audio is False
    assert info.audio_codec is None
    assert info.frame_rate == 25.0


def test_rejects_missing_and_empty_files(tmp_path) -> None:
    with pytest.raises(MediaProbeError, match="не найден"):
        inspect_video(tmp_path / "missing.mp4")
    empty = tmp_path / "empty.mp4"
    empty.touch()
    with pytest.raises(MediaProbeError, match="пуст"):
        inspect_video(empty)


def test_rejects_files_without_video_stream(tmp_path, monkeypatch) -> None:
    video = tmp_path / "audio-only.mp4"
    video.write_bytes(b"audio")
    ffprobe = tmp_path / "ffprobe.exe"
    ffprobe.write_bytes(b"tool")
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *_args, **_kwargs: _fake_result(
            {"format": {"duration": "3"}, "streams": [
                {"codec_type": "audio", "codec_name": "aac"}
            ]}
        ),
    )
    with pytest.raises(MediaProbeError, match="видеодорожка"):
        inspect_video(video, ffprobe)


def test_handles_ffprobe_failure_and_timeout(tmp_path, monkeypatch) -> None:
    video = tmp_path / "broken.mp4"
    video.write_bytes(b"bad")
    ffprobe = tmp_path / "ffprobe.exe"
    ffprobe.write_bytes(b"tool")

    monkeypatch.setattr(
        subprocess, "run",
        lambda *_args, **_kwargs: _fake_result({}, 1, "Invalid data"),
    )
    with pytest.raises(MediaProbeError, match="Invalid data"):
        inspect_video(video, ffprobe)

    def timeout(*_args, **_kwargs):
        raise subprocess.TimeoutExpired("ffprobe", 30)

    monkeypatch.setattr(subprocess, "run", timeout)
    with pytest.raises(MediaProbeError, match="превысила"):
        inspect_video(video, ffprobe)



def test_normalizes_portrait_rotation_from_iphone_display_matrix(tmp_path, monkeypatch) -> None:
    video = tmp_path / "iphone-portrait.mov"
    video.write_bytes(b"portrait-video")
    ffprobe = tmp_path / "ffprobe.exe"
    ffprobe.write_bytes(b"tool")
    calls = []

    def fake_run(command, **kwargs):
        calls.append(command)
        return _fake_result(
            {
                "format": {"duration": "30"},
                "streams": [
                    {
                        "codec_type": "video",
                        "codec_name": "hevc",
                        "width": 1920,
                        "height": 1080,
                        "avg_frame_rate": "30/1",
                        "side_data_list": [
                            {"side_data_type": "Display Matrix", "rotation": -90}
                        ],
                    }
                ],
            }
        )

    monkeypatch.setattr(subprocess, "run", fake_run)
    info = inspect_video(video, ffprobe)

    assert (info.width, info.height) == (1080, 1920)
    validate_source_video(info)
    assert "stream_side_data_list" in calls[0][calls[0].index("-show_entries") + 1]


def test_normalizes_portrait_rotation_from_legacy_rotate_tag(tmp_path, monkeypatch) -> None:
    video = tmp_path / "iphone-portrait.mp4"
    video.write_bytes(b"portrait-video")
    ffprobe = tmp_path / "ffprobe.exe"
    ffprobe.write_bytes(b"tool")
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *_args, **_kwargs: _fake_result(
            {
                "format": {"duration": "30"},
                "streams": [
                    {
                        "codec_type": "video",
                        "codec_name": "h264",
                        "width": 1920,
                        "height": 1080,
                        "tags": {"rotate": "90"},
                    }
                ],
            }
        ),
    )

    info = inspect_video(video, ffprobe)

    assert (info.width, info.height) == (1080, 1920)

def test_ignores_non_quarter_turn_rotation_and_malformed_side_data(tmp_path, monkeypatch) -> None:
    video = tmp_path / "unusual-rotation.mp4"
    video.write_bytes(b"video")
    ffprobe = tmp_path / "ffprobe.exe"
    ffprobe.write_bytes(b"tool")
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *_args, **_kwargs: _fake_result(
            {
                "format": {"duration": "30"},
                "streams": [
                    {
                        "codec_type": "video",
                        "codec_name": "h264",
                        "width": 1920,
                        "height": 1080,
                        "side_data_list": ["unexpected-entry", {"rotation": "45"}],
                    }
                ],
            }
        ),
    )

    info = inspect_video(video, ffprobe)

    assert (info.width, info.height) == (1920, 1080)




@pytest.mark.parametrize("duration", ["NaN", "Infinity", "-Infinity", "0"])
def test_rejects_non_finite_or_non_positive_media_duration(tmp_path, monkeypatch, duration):
    video = tmp_path / "invalid-duration.mp4"
    video.write_bytes(b"video")
    ffprobe = tmp_path / "ffprobe.exe"
    ffprobe.write_bytes(b"tool")
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *_args, **_kwargs: _fake_result(
            {
                "format": {"duration": duration},
                "streams": [{"codec_type": "video", "codec_name": "h264", "width": 1080, "height": 1920}],
            }
        ),
    )
    with pytest.raises(MediaProbeError, match="длительность"):
        inspect_video(video, ffprobe)


def test_ignores_non_finite_rotation_and_frame_rate(tmp_path, monkeypatch):
    video = tmp_path / "bad-metadata.mp4"
    video.write_bytes(b"video")
    ffprobe = tmp_path / "ffprobe.exe"
    ffprobe.write_bytes(b"tool")
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *_args, **_kwargs: _fake_result(
            {
                "format": {"duration": "30"},
                "streams": [{
                    "codec_type": "video", "codec_name": "h264",
                    "width": 1080, "height": 1920,
                    "side_data_list": [{"rotation": "NaN"}],
                    "avg_frame_rate": "NaN/1",
                }],
            }
        ),
    )
    info = inspect_video(video, ffprobe)
    assert (info.width, info.height) == (1080, 1920)
    assert info.frame_rate is None


def test_frame_extraction_rejects_non_finite_timestamp(tmp_path):
    from ai_reels_factory.engines.media import extract_video_frame

    video = tmp_path / "source.mp4"
    video.write_bytes(b"video")
    with pytest.raises(ValueError, match="конечным"):
        extract_video_frame(video, float("nan"), tmp_path / "frame.png")
