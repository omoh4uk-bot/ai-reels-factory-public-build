import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from ai_reels_factory.engines import media


def test_extracts_frame_without_modifying_source(tmp_path, monkeypatch) -> None:
    source = tmp_path / "source.mov"
    source.write_bytes(b"original-video")
    source_before = source.read_bytes()
    app_dir = tmp_path / "app"
    bin_dir = app_dir / "ffmpeg" / "bin"
    bin_dir.mkdir(parents=True)
    ffmpeg = bin_dir / "ffmpeg.exe"
    ffmpeg.write_bytes(b"ffmpeg")
    executable = app_dir / "AIReelsFactory.exe"
    executable.write_bytes(b"app")
    monkeypatch.setattr(media.sys, "platform", "win32")
    monkeypatch.setattr(media.sys, "executable", str(executable))
    calls = []

    def fake_run(command, **_kwargs):
        calls.append(command)
        Path(command[-1]).write_bytes(b"preview-frame")
        return SimpleNamespace(returncode=0, stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    output = media.extract_video_frame(source, 3.25, tmp_path / "preview" / "frame.jpg")

    assert output.read_bytes() == b"preview-frame"
    assert source.read_bytes() == source_before
    assert calls[0][0] == str(ffmpeg)
    assert calls[0][calls[0].index("-ss") + 1] == "3.250"


def test_extract_frame_rejects_negative_timestamp(tmp_path) -> None:
    source = tmp_path / "source.mp4"
    source.write_bytes(b"video")
    with pytest.raises(ValueError, match="отрицательным"):
        media.extract_video_frame(source, -0.1, tmp_path / "frame.jpg")


def test_extract_frame_reports_missing_source(tmp_path) -> None:
    with pytest.raises(media.MediaProbeError, match="не найден"):
        media.extract_video_frame(tmp_path / "missing.mp4", 0, tmp_path / "frame.jpg")


def test_extract_frame_reports_ffmpeg_failure(tmp_path, monkeypatch) -> None:
    source = tmp_path / "source.mp4"
    source.write_bytes(b"video")
    monkeypatch.setattr(media, "find_ffmpeg_tool", lambda *_args: "ffmpeg.exe")
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *_args, **_kwargs: SimpleNamespace(
            returncode=1, stderr="decoder error"
        ),
    )
    with pytest.raises(media.MediaProbeError, match="decoder error"):
        media.extract_video_frame(source, 0, tmp_path / "frame.jpg")


def test_extract_frame_reports_timeout(tmp_path, monkeypatch) -> None:
    source = tmp_path / "source.mp4"
    source.write_bytes(b"video")
    monkeypatch.setattr(media, "find_ffmpeg_tool", lambda *_args: "ffmpeg.exe")

    def timeout(*_args, **_kwargs):
        raise subprocess.TimeoutExpired("ffmpeg", 30)

    monkeypatch.setattr(subprocess, "run", timeout)
    with pytest.raises(media.MediaProbeError, match="превысило"):
        media.extract_video_frame(source, 0, tmp_path / "frame.jpg")
