from ai_clip_factory.media import VideoInfo, validate_source, MediaError


def test_vertical_h264_is_accepted():
    validate_source(VideoInfo(1080, 1920, 30, 90, "h264", "aac"))


def test_horizontal_video_is_rejected():
    try:
        validate_source(VideoInfo(1920, 1080, 30, 90, "h264", "aac"))
    except MediaError:
        return
    raise AssertionError("Expected non-vertical video to be rejected")
