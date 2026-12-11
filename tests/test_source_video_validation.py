from pathlib import Path

import pytest

from ai_reels_factory.engines.media import MediaInfo, MediaProbeError, validate_source_video


def make_info(width: int, height: int, codec: str) -> MediaInfo:
    return MediaInfo(
        path="source.mov",
        duration_seconds=10.0,
        width=width,
        height=height,
        frame_rate=30.0,
        video_codec=codec,
        audio_codec="aac",
        has_audio=True,
        file_size_bytes=100,
    )


@pytest.mark.parametrize("width,height", [(1080, 1920), (720, 1280), (2160, 3840)])
def test_accepts_vertical_9_by_16_video(width: int, height: int) -> None:
    validate_source_video(make_info(width, height, "hevc"))
    validate_source_video(make_info(width, height, "h264"))


@pytest.mark.parametrize("width,height", [(1920, 1080), (1080, 1080), (1080, 1919)])
def test_rejects_non_9_by_16_video(width: int, height: int) -> None:
    with pytest.raises(MediaProbeError, match="9:16"):
        validate_source_video(make_info(width, height, "h264"))


def test_rejects_unsupported_video_codec() -> None:
    with pytest.raises(MediaProbeError, match="H.264 и HEVC"):
        validate_source_video(make_info(1080, 1920, "mpeg4"))


def test_rejects_missing_dimensions() -> None:
    with pytest.raises(MediaProbeError, match="разрешение"):
        validate_source_video(make_info(0, 0, "h264"))
