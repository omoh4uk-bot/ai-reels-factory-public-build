from pathlib import Path

import pytest

from ai_reels_factory.engines import media


def test_finds_tools_bundled_next_to_application(tmp_path, monkeypatch) -> None:
    app_dir = tmp_path / "installed"
    binary_dir = app_dir / "ffmpeg" / "bin"
    binary_dir.mkdir(parents=True)
    ffprobe = binary_dir / "ffprobe.exe"
    ffmpeg = binary_dir / "ffmpeg.exe"
    ffprobe.write_bytes(b"ffprobe")
    ffmpeg.write_bytes(b"ffmpeg")
    fake_executable = app_dir / "AIReelsFactory.exe"
    fake_executable.write_bytes(b"app")

    monkeypatch.setattr(media.sys, "platform", "win32")
    monkeypatch.setattr(media.sys, "executable", str(fake_executable))

    assert Path(media.find_ffmpeg_tool("ffprobe")) == ffprobe
    assert Path(media.find_ffmpeg_tool("ffmpeg")) == ffmpeg


def test_explicit_tool_path_takes_precedence(tmp_path, monkeypatch) -> None:
    tool = tmp_path / "custom-ffprobe.exe"
    tool.write_bytes(b"tool")
    monkeypatch.setattr(media.sys, "platform", "win32")

    assert media.find_ffmpeg_tool("ffprobe", tool) == str(tool)


def test_rejects_unknown_tool_name() -> None:
    with pytest.raises(ValueError, match="только ffmpeg и ffprobe"):
        media.find_ffmpeg_tool("ffplay")


def test_reports_missing_explicit_tool(tmp_path) -> None:
    with pytest.raises(media.MediaProbeError, match="не найден"):
        media.find_ffmpeg_tool("ffprobe", tmp_path / "missing.exe")

def test_inspect_video_uses_bundled_ffprobe_by_default(tmp_path, monkeypatch) -> None:
    import json
    import subprocess
    from types import SimpleNamespace

    video = tmp_path / "clip.mp4"
    video.write_bytes(b"video")
    app_dir = tmp_path / "app"
    binary_dir = app_dir / "ffmpeg" / "bin"
    binary_dir.mkdir(parents=True)
    ffprobe = binary_dir / "ffprobe.exe"
    ffprobe.write_bytes(b"ffprobe")
    fake_executable = app_dir / "AIReelsFactory.exe"
    fake_executable.write_bytes(b"app")

    monkeypatch.setattr(media.sys, "platform", "win32")
    monkeypatch.setattr(media.sys, "executable", str(fake_executable))
    calls = []

    def fake_run(command, **_kwargs):
        calls.append(command)
        return SimpleNamespace(
            returncode=0,
            stderr="",
            stdout=json.dumps({
                "format": {"duration": "5"},
                "streams": [{
                    "codec_type": "video",
                    "codec_name": "h264",
                    "width": 720,
                    "height": 1280,
                    "avg_frame_rate": "30/1",
                }],
            }),
        )

    monkeypatch.setattr(subprocess, "run", fake_run)
    info = media.inspect_video(video)

    assert info.duration_seconds == 5
    assert calls[0][0] == str(ffprobe)
