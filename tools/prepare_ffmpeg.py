"""Fetch a pinned Windows FFmpeg build and its complete bin directory for offline packaging."""
from __future__ import annotations

import argparse
import hashlib
import shutil
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory

# Pinned FFmpeg 8.1.4 LGPL/GPL shared Windows build from the FFmpeg-Builds
# GitHub release. SHA-256 is checked before any executable is extracted.
ARCHIVE_URL = (
    "https://github.com/FFmpeg-Builds/FFmpeg-Builds/releases/download/"
    "autobuild-2026-12-10-15-30/"
    "ffmpeg-n8.1.4-18-g22b33bc196-win64-gpl-shared-8.1.zip"
)
ARCHIVE_SHA256 = "4d48deea03d9fa22f4e3f57fad56787825a93af4aa2159617f0338a1d7dd3d1e"


def prepare_ffmpeg(destination: Path) -> None:
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="aicf-ffmpeg-") as temporary:
        archive = Path(temporary) / "ffmpeg.zip"
        request = urllib.request.Request(
            ARCHIVE_URL, headers={"User-Agent": "AI-Clip-Factory-build"}
        )
        with urllib.request.urlopen(request, timeout=120) as response, archive.open("wb") as output:
            shutil.copyfileobj(response, output)
        digest = hashlib.sha256(archive.read_bytes()).hexdigest()
        if digest.lower() != ARCHIVE_SHA256:
            raise RuntimeError(
                f"FFmpeg archive SHA-256 mismatch: expected {ARCHIVE_SHA256}, got {digest}"
            )
        with zipfile.ZipFile(archive) as bundle:
            names = bundle.namelist()
            executable = next(
                (name for name in names if name.endswith("/bin/ffmpeg.exe")), None
            )
            if executable is None:
                raise RuntimeError("В архиве FFmpeg не найден ffmpeg.exe")
            bin_prefix = executable.rsplit("/", 1)[0] + "/"
            copied = 0
            for name in names:
                if not name.startswith(bin_prefix) or name.endswith("/"):
                    continue
                relative = PurePosixPath(name[len(bin_prefix):])
                target = destination.joinpath(*relative.parts)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(bundle.read(name))
                copied += 1
            for required in ("ffmpeg.exe", "ffprobe.exe"):
                if not (destination / required).is_file():
                    raise RuntimeError(f"В архиве FFmpeg не найден {required}")
            license_names = [
                name for name in names
                if PurePosixPath(name).name.lower() in {"license.txt", "copying.txt"}
            ]
            if not license_names:
                raise RuntimeError("В архиве FFmpeg не найден файл лицензии.")
            license_target = destination.parent / "LICENSE.txt"
            license_target.write_bytes(bundle.read(license_names[0]))
            if copied == 0:
                raise RuntimeError("Не удалось извлечь файлы FFmpeg.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--destination", type=Path, default=Path("resources/ffmpeg/bin"))
    args = parser.parse_args()
    prepare_ffmpeg(args.destination)
