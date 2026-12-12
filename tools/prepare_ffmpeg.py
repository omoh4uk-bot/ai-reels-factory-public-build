"""Fetch the Windows essentials FFmpeg build for offline packaging."""
from __future__ import annotations

import argparse
import shutil
import urllib.request
import zipfile
from pathlib import Path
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
            for executable in ("ffmpeg.exe", "ffprobe.exe"):
                matches = [name for name in names if name.endswith(f"/bin/{executable}")]
                if not matches:
                    raise RuntimeError(f"В архиве FFmpeg не найден {executable}")
                source = Path(temporary) / executable
                source.write_bytes(bundle.read(matches[0]))
                shutil.copy2(source, destination / executable)
            license_files = [name for name in names if name.lower().endswith(("license.txt", "copying.txt"))]
            if license_files:
                (destination / "FFmpeg-LICENSE.txt").write_bytes(bundle.read(license_files[0]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--destination", type=Path, default=Path("resources/ffmpeg/bin"))
    args = parser.parse_args()
    prepare_ffmpeg(args.destination)
