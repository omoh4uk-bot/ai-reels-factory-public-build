from pathlib import Path
from types import SimpleNamespace

import pytest

from ai_clip_factory import render
from ai_clip_factory.media import MediaError, VideoInfo


class SuccessfulProcess:
    def __init__(self, command, **kwargs):
        self.command = command
        self.returncode = 0
        Path(command[-1]).write_bytes(b"rendered-video")

    def poll(self):
        return 0

    def wait(self, timeout=None):
        return 0

    def kill(self):
        self.returncode = -9


def test_export_preserves_requested_stream_properties_and_uses_unique_temp_file(tmp_path, monkeypatch):
    source = tmp_path / "source.mp4"
    source.write_bytes(b"source")
    destination = tmp_path / "clip.mp4"
    destination.write_bytes(b"previous-export")
    commands = []

    monkeypatch.setattr(render, "probe_video", lambda path: VideoInfo(1080, 1920, 29.97, 15, "h264", "aac", 48000, 2))

    def fake_popen(command, **kwargs):
        commands.append(command)
        return SuccessfulProcess(command)

    monkeypatch.setattr(render.subprocess, "Popen", fake_popen)
    result = render.export_clip(source, destination, 10, 25)

    assert result == tmp_path / "clip_2.mp4"
    assert result.read_bytes() == b"rendered-video"
    assert destination.read_bytes() == b"previous-export"
    command = commands[0]
    assert command[command.index("-ar") + 1] == "48000"
    assert command[command.index("-ac") + 1] == "2"
    assert command[command.index("-r") + 1] == "29.970000"
    assert command[command.index("-c:v") + 1] == "libx264"
    assert command[command.index("-c:a") + 1] == "aac"
    assert command[-1].endswith(".partial.mp4")
    assert not Path(command[-1]).exists()


def test_export_does_not_overwrite_source(tmp_path, monkeypatch):
    source = tmp_path / "source.mp4"
    source.write_bytes(b"source")
    with pytest.raises(ValueError, match="исходное видео"):
        render.export_clip(source, source, 0, 5)
    assert source.read_bytes() == b"source"


def test_export_rejects_invalid_ffmpeg_output_and_removes_partial_file(tmp_path, monkeypatch):
    source = tmp_path / "source.mp4"
    source.write_bytes(b"source")
    destination = tmp_path / "clip.mp4"
    calls = 0

    def fake_probe(path):
        nonlocal calls
        calls += 1
        if calls == 1:
            return VideoInfo(1080, 1920, 30, 60, "hevc", "aac", 48000, 2)
        raise MediaError("invalid output")

    monkeypatch.setattr(render, "probe_video", fake_probe)
    monkeypatch.setattr(render.subprocess, "Popen", SuccessfulProcess)

    with pytest.raises(render.RenderError, match="некорректный MP4"):
        render.export_clip(source, destination, 10, 25)

    assert not destination.exists()
    assert not list(tmp_path.glob("*.partial.mp4"))
    assert not list(tmp_path.glob(".*.partial.mp4"))


def test_export_rejects_output_with_changed_resolution(tmp_path, monkeypatch):
    source = tmp_path / "source.mp4"
    source.write_bytes(b"source")
    destination = tmp_path / "clip.mp4"
    calls = 0

    def fake_probe(path):
        nonlocal calls
        calls += 1
        if calls == 1:
            return VideoInfo(1080, 1920, 30, 60, "hevc", "aac", 48000, 2)
        return VideoInfo(720, 1280, 30, 15, "h264", "aac", 48000, 2)

    monkeypatch.setattr(render, "probe_video", fake_probe)
    monkeypatch.setattr(render.subprocess, "Popen", SuccessfulProcess)

    with pytest.raises(render.RenderError, match="Разрешение"):
        render.export_clip(source, destination, 10, 25)

    assert not destination.exists()
    assert not list(tmp_path.glob(".*.partial.mp4"))


def test_export_cancellation_removes_partial_file_and_preserves_source(tmp_path, monkeypatch):
    import threading

    source = tmp_path / "source.mp4"
    source.write_bytes(b"source")
    destination = tmp_path / "clip.mp4"
    cancel = threading.Event()
    cancel.set()

    class RunningProcess:
        def __init__(self, command, **kwargs):
            self.returncode = None
            Path(command[-1]).write_bytes(b"partial")

        def poll(self):
            return self.returncode

        def terminate(self):
            self.returncode = -15

        def wait(self, timeout=None):
            return self.returncode

        def kill(self):
            self.returncode = -9

    monkeypatch.setattr(
        render, "probe_video",
        lambda path: VideoInfo(1080, 1920, 30, 60, "hevc", "aac", 48000, 2),
    )
    monkeypatch.setattr(render.subprocess, "Popen", RunningProcess)

    with pytest.raises(render.RenderError, match="остановлен"):
        render.export_clip(source, destination, 10, 25, cancel=cancel)

    assert source.read_bytes() == b"source"
    assert not destination.exists()
    assert not list(tmp_path.glob(".*.partial.mp4"))
