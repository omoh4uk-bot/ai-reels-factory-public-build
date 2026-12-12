import json
from types import SimpleNamespace

import pytest

from ai_clip_factory import media
from ai_clip_factory.media import MediaError, VideoInfo, probe_video, validate_source


def test_probe_video_reads_hevc_fractional_fps_and_audio_metadata(monkeypatch, tmp_path):
    source = tmp_path / "input.mp4"
    source.write_bytes(b"fixture")
    payload = {
        "streams": [
            {
                "codec_type": "video",
                "codec_name": "hevc",
                "width": 1080,
                "height": 1920,
                "avg_frame_rate": "30000/1001",
                "duration": "42.5",
            },
            {
                "codec_type": "audio",
                "codec_name": "aac",
                "sample_rate": "48000",
                "channels": 2,
            },
        ],
        "format": {"duration": "42.5"},
    }
    monkeypatch.setattr(
        media.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(stdout=json.dumps(payload)),
    )

    info = probe_video(source, ffprobe="ffprobe")

    assert info.video_codec == "hevc"
    assert info.fps == pytest.approx(29.97002997)
    assert info.duration == pytest.approx(42.5)
    assert info.audio_sample_rate == 48000
    assert info.audio_channels == 2
    validate_source(info)


def test_probe_video_handles_invalid_frame_rate_and_missing_audio(monkeypatch, tmp_path):
    source = tmp_path / "silent.mp4"
    source.write_bytes(b"fixture")
    payload = {
        "streams": [
            {
                "codec_type": "video",
                "codec_name": "h264",
                "width": 1080,
                "height": 1920,
                "avg_frame_rate": "0/0",
            }
        ],
        "format": {"duration": "10"},
    }
    monkeypatch.setattr(
        media.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(stdout=json.dumps(payload)),
    )

    info = probe_video(source, ffprobe="ffprobe")
    assert info.fps == 0
    assert info.audio_codec is None
    assert info.audio_sample_rate is None


def test_probe_video_reports_missing_video_stream(monkeypatch, tmp_path):
    source = tmp_path / "audio_only.mp4"
    source.write_bytes(b"fixture")
    payload = {"streams": [{"codec_type": "audio", "codec_name": "aac"}], "format": {"duration": "1"}}
    monkeypatch.setattr(
        media.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(stdout=json.dumps(payload)),
    )

    with pytest.raises(MediaError, match="видеодорожка"):
        probe_video(source, ffprobe="ffprobe")
