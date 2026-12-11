import hashlib
import subprocess
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from tools import prepare_ffmpeg


def test_sha256_file(tmp_path) -> None:
    archive = tmp_path / "sample.bin"
    archive.write_bytes(b"verified")
    assert prepare_ffmpeg.sha256_file(archive) == hashlib.sha256(b"verified").hexdigest()


def test_rejects_archive_with_wrong_checksum(tmp_path, monkeypatch) -> None:
    def fake_download(_url, filename):
        Path(filename).write_bytes(b"not the expected archive")

    monkeypatch.setattr(prepare_ffmpeg.urllib.request, "urlretrieve", fake_download)
    monkeypatch.setattr(prepare_ffmpeg, "ARCHIVE_SHA256", "0" * 64)

    with pytest.raises(prepare_ffmpeg.FFmpegPreparationError, match="Контрольная сумма"):
        prepare_ffmpeg.prepare_ffmpeg(tmp_path / "ffmpeg")
    assert not (tmp_path / "ffmpeg" / "bin" / "ffmpeg.exe").exists()


def test_extracts_only_verified_tools_and_checks_h264(tmp_path, monkeypatch) -> None:
    # Generate the archive once so the mocked download is byte-for-byte identical.
    sample = tmp_path / "sample.zip"
    with zipfile.ZipFile(sample, "w") as archive:
        archive.writestr("package/bin/ffmpeg.exe", b"ffmpeg binary")
        archive.writestr("package/bin/ffprobe.exe", b"ffprobe binary")
        archive.writestr("package/README.txt", b"not needed")
    expected_hash = hashlib.sha256(sample.read_bytes()).hexdigest()

    # ZIP metadata is deterministic for these fixed entries.
    def fake_download(_url, filename):
        Path(filename).write_bytes(sample.read_bytes())

    monkeypatch.setattr(prepare_ffmpeg.urllib.request, "urlretrieve", fake_download)
    monkeypatch.setattr(prepare_ffmpeg, "ARCHIVE_SHA256", expected_hash)

    def fake_run(command, **_kwargs):
        if command[-1] == "-encoders":
            return SimpleNamespace(stdout=" V..... libx264 H.264 encoder")
        if command[-1] == "-filters":
            return SimpleNamespace(stdout=" .. subtitles V->V Render text subtitles onto input video")
        return SimpleNamespace(stdout="ffmpeg version test")

    monkeypatch.setattr(prepare_ffmpeg.subprocess, "run", fake_run)
    ffmpeg, ffprobe = prepare_ffmpeg.prepare_ffmpeg(tmp_path / "output")

    assert ffmpeg.read_bytes() == b"ffmpeg binary"
    assert ffprobe.read_bytes() == b"ffprobe binary"
    assert sorted(p.name for p in ffmpeg.parent.iterdir()) == ["ffmpeg.exe", "ffprobe.exe"]


def test_fails_when_h264_encoder_is_missing(tmp_path, monkeypatch) -> None:
    sample = tmp_path / "sample.zip"
    with zipfile.ZipFile(sample, "w") as archive:
        archive.writestr("bin/ffmpeg.exe", b"ffmpeg")
        archive.writestr("bin/ffprobe.exe", b"ffprobe")
    def fake_download(_url, filename):
        Path(filename).write_bytes(sample.read_bytes())

    monkeypatch.setattr(prepare_ffmpeg.urllib.request, "urlretrieve", fake_download)
    monkeypatch.setattr(
        prepare_ffmpeg, "ARCHIVE_SHA256", hashlib.sha256(sample.read_bytes()).hexdigest()
    )
    monkeypatch.setattr(
        prepare_ffmpeg.subprocess,
        "run",
        lambda command, **_kwargs: SimpleNamespace(stdout="no H264 encoder")
        if command[-1] == "-encoders"
        else SimpleNamespace(stdout="version"),
    )

    with pytest.raises(prepare_ffmpeg.FFmpegPreparationError, match="libx264"):
        prepare_ffmpeg.prepare_ffmpeg(tmp_path / "output")


def test_fails_when_subtitles_filter_is_missing(tmp_path, monkeypatch) -> None:
    sample = tmp_path / "sample.zip"
    with zipfile.ZipFile(sample, "w") as archive:
        archive.writestr("bin/ffmpeg.exe", b"ffmpeg")
        archive.writestr("bin/ffprobe.exe", b"ffprobe")
    monkeypatch.setattr(
        prepare_ffmpeg.urllib.request, "urlretrieve",
        lambda _url, filename: Path(filename).write_bytes(sample.read_bytes()),
    )
    monkeypatch.setattr(
        prepare_ffmpeg, "ARCHIVE_SHA256", hashlib.sha256(sample.read_bytes()).hexdigest()
    )
    def fake_run(command, **_kwargs):
        if command[-1] == "-encoders":
            return SimpleNamespace(stdout=" V..... libx264 H.264 encoder")
        if command[-1] == "-filters":
            return SimpleNamespace(stdout=" ... scale V->V Scale video")
        return SimpleNamespace(stdout="ffmpeg version test")
    monkeypatch.setattr(prepare_ffmpeg.subprocess, "run", fake_run)

    with pytest.raises(prepare_ffmpeg.FFmpegPreparationError, match="subtitles"):
        prepare_ffmpeg.prepare_ffmpeg(tmp_path / "output")
