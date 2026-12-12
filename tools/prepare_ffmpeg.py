"""Fetch a Windows FFmpeg build and its complete bin directory for offline packaging."""
from __future__ import annotations

import argparse
import shutil
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory

ARCHIVE_URL = "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip"


def prepare_ffmpeg(destination: Path) -> None:
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="aicf-ffmpeg-") as temporary:
        archive = Path(temporary) / "ffmpeg.zip"
        urllib.request.urlretrieve(ARCHIVE_URL, archive)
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
            if license_names:
                license_target = destination.parent / "LICENSE.txt"
                license_target.write_bytes(bundle.read(license_names[0]))
            if copied == 0:
                raise RuntimeError("Не удалось извлечь файлы FFmpeg.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--destination", type=Path, default=Path("resources/ffmpeg/bin"))
    args = parser.parse_args()
    prepare_ffmpeg(args.destination)
