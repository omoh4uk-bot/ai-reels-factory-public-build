from pathlib import Path
import sys
import shutil
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import ai_clip_factory.runtime as runtime
from ai_clip_factory.runtime import bundled_executable
from tools.prepare_ffmpeg import prepare_ffmpeg


def test_development_lookup_returns_a_command_name_when_not_bundled():
    result = bundled_executable("ffprobe")
    assert isinstance(result, str)
    assert result



def test_development_resources_are_resolved_from_resources_directory():
    expected = Path(runtime.__file__).resolve().parents[2] / "resources" / "models"
    assert runtime.resource_path("models") == expected



def test_prepare_ffmpeg_extracts_runtime_dlls_and_license(tmp_path, monkeypatch):
    archive = tmp_path / "fake-ffmpeg.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr("ffmpeg-release/bin/ffmpeg.exe", b"ffmpeg")
        bundle.writestr("ffmpeg-release/bin/ffprobe.exe", b"ffprobe")
        bundle.writestr("ffmpeg-release/bin/avcodec-test.dll", b"dll")
        bundle.writestr("ffmpeg-release/LICENSE.txt", "FFmpeg license")
    monkeypatch.setattr(
        "tools.prepare_ffmpeg.urllib.request.urlretrieve",
        lambda url, target: shutil.copyfile(archive, target),
    )
    destination = tmp_path / "resources/ffmpeg/bin"
    prepare_ffmpeg(destination)
    assert (destination / "ffmpeg.exe").read_bytes() == b"ffmpeg"
    assert (destination / "ffprobe.exe").read_bytes() == b"ffprobe"
    assert (destination / "avcodec-test.dll").read_bytes() == b"dll"
    assert (destination.parent / "LICENSE.txt").read_text() == "FFmpeg license"
