"""Download and stage the pinned Windows FFmpeg build for packaging.

This script runs on the build machine only. The installed application is offline.
"""
from __future__ import annotations

import argparse
import hashlib
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

FFMPEG_VERSION = "9.1"
ARCHIVE_URL = (
    "https://github.com/FFmpeg-Builds/FFmpeg-Builds/releases/download/autobuild-2026-12-10-15-30/"
    "ffmpeg-n9.1-34-g0cad0744d7-win64-gpl-9.1.zip"
)
ARCHIVE_SHA256 = "6cf03dd7d3c6ef2a2f7fd75773c1a4103af6f7cd24d1af4f998e63b749907102"
EXECUTABLES = ("ffmpeg.exe", "ffprobe.exe")


class FFmpegPreparationError(RuntimeError):
    """Raised when the FFmpeg package cannot be safely prepared."""


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def prepare_ffmpeg(output_dir: Path) -> tuple[Path, Path]:
    """Download, verify and stage FFmpeg binaries into output_dir/bin."""
    output_dir = output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="ai-reels-ffmpeg-") as temp:
        archive = Path(temp) / "ffmpeg.zip"
        try:
            urllib.request.urlretrieve(ARCHIVE_URL, archive)
        except (OSError, urllib.error.URLError) as exc:
            raise FFmpegPreparationError(f"Не удалось скачать FFmpeg: {exc}") from exc

        actual_hash = sha256_file(archive)
        if actual_hash.lower() != ARCHIVE_SHA256:
            raise FFmpegPreparationError(
                "Контрольная сумма архива FFmpeg не совпала. "
                "Архив не будет использоваться."
            )

        destination = output_dir / "bin"
        destination.mkdir(parents=True, exist_ok=True)
        try:
            with zipfile.ZipFile(archive) as package:
                names = {Path(item.filename).name: item for item in package.infolist()}
                for executable in EXECUTABLES:
                    item = names.get(executable)
                    if item is None or item.is_dir():
                        raise FFmpegPreparationError(
                            f"В архиве отсутствует обязательный файл {executable}."
                        )
                    target = destination / executable
                    with package.open(item) as source, target.open("wb") as sink:
                        shutil.copyfileobj(source, sink)
        except (OSError, zipfile.BadZipFile) as exc:
            raise FFmpegPreparationError(f"Не удалось распаковать FFmpeg: {exc}") from exc

    ffmpeg = destination / "ffmpeg.exe"
    ffprobe = destination / "ffprobe.exe"
    for executable in (ffmpeg, ffprobe):
        try:
            subprocess.run(
                [str(executable), "-version"],
                check=True,
                capture_output=True,
                text=True,
                timeout=20,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise FFmpegPreparationError(
                f"Не удалось проверить {executable.name}: {exc}"
            ) from exc

    try:
        encoders = subprocess.run(
            [str(ffmpeg), "-hide_banner", "-encoders"],
            check=True,
            capture_output=True,
            text=True,
            timeout=30,
        ).stdout
    except (OSError, subprocess.SubprocessError) as exc:
        raise FFmpegPreparationError(f"Не удалось проверить кодеки: {exc}") from exc
    if "libx264" not in encoders:
        raise FFmpegPreparationError(
            "Сборка FFmpeg не содержит кодировщик libx264, необходимый для H.264."
        )
    try:
        filters = subprocess.run(
            [str(ffmpeg), "-hide_banner", "-filters"],
            check=True,
            capture_output=True,
            text=True,
            timeout=30,
        ).stdout
    except (OSError, subprocess.SubprocessError) as exc:
        raise FFmpegPreparationError(f"Не удалось проверить видеофильтры FFmpeg: {exc}") from exc
    if " subtitles " not in filters:
        raise FFmpegPreparationError(
            "Сборка FFmpeg не содержит фильтр subtitles (libass), необходимый для наложения субтитров."
        )
    return ffmpeg, ffprobe


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    ffmpeg, ffprobe = prepare_ffmpeg(args.output_dir)
    print(f"FFmpeg {FFMPEG_VERSION} staged: {ffmpeg.parent}")
    print(f"Verified: {ffmpeg.name}, {ffprobe.name}, libx264 encoder")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
