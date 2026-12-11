from pathlib import Path

from ai_reels_factory.engines.media import MediaInfo, MediaProbeError
from ai_reels_factory import media_worker


def make_info() -> MediaInfo:
    return MediaInfo(
        path="source.mp4",
        duration_seconds=12.0,
        width=1080,
        height=1920,
        frame_rate=30.0,
        video_codec="h264",
        audio_codec="aac",
        has_audio=True,
        file_size_bytes=100,
    )


def test_media_worker_emits_validated_video(monkeypatch) -> None:
    info = make_info()
    monkeypatch.setattr(media_worker, "inspect_video", lambda _path: info)
    validated = []
    monkeypatch.setattr(
        media_worker, "validate_source_video", lambda result: validated.append(result)
    )
    task = media_worker.MediaInspectionTask("Test", "source.mp4")
    succeeded = []
    failed = []
    task.signals.succeeded.connect(lambda *args: succeeded.append(args))
    task.signals.failed.connect(failed.append)

    task.run()

    assert validated == [info]
    assert succeeded == [("Test", "source.mp4", info)]
    assert failed == []


def test_media_worker_reports_invalid_video(monkeypatch) -> None:
    monkeypatch.setattr(
        media_worker,
        "inspect_video",
        lambda _path: (_ for _ in ()).throw(MediaProbeError("Bad video")),
    )
    task = media_worker.MediaInspectionTask("Test", "bad.mp4")
    failed = []
    task.signals.failed.connect(failed.append)

    task.run()

    assert failed == ["Bad video"]


def test_frame_worker_emits_preview_path(monkeypatch, tmp_path) -> None:
    output = tmp_path / "preview.jpg"
    monkeypatch.setattr(
        "ai_reels_factory.engines.media.extract_video_frame",
        lambda _video, _timestamp, target: Path(target),
    )
    task = media_worker.FrameExtractionTask("source.mp4", 2.0, str(output))
    succeeded = []
    failed = []
    task.signals.succeeded.connect(lambda *args: succeeded.append(args))
    task.signals.failed.connect(failed.append)

    task.run()

    assert succeeded == [("source.mp4", str(output), str(output))]
    assert failed == []
