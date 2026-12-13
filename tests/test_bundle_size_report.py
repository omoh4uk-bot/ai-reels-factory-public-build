from pathlib import Path
from importlib.util import module_from_spec, spec_from_file_location

_SPEC = spec_from_file_location(
    "report_bundle_sizes", Path(__file__).parents[1] / "tools" / "report_bundle_sizes.py"
)
_MODULE = module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MODULE)
collect_sizes = _MODULE.collect_sizes
format_report = _MODULE.format_report


def test_bundle_size_report_accounts_for_each_file_once(tmp_path):
    files = {
        "_internal/resources/models/whisper/tiny/model.bin": b"tiny-model",
        "_internal/resources/models/whisper/base/model.bin": b"base-model-data",
        "_internal/resources/models/whisper/small/model.bin": b"small-model-data",
        "_internal/resources/models/qwen/qwen2.5-1.5b-instruct.gguf": b"qwen15",
        "_internal/resources/models/qwen/qwen2.5-3b-instruct.gguf": b"qwen3",
        "_internal/resources/ffmpeg/bin/ffmpeg.exe": b"ffmpeg",
        "_internal/PySide6/QtCore.pyd": b"qtcore",
        "_internal/PySide6/Qt/plugins/platforms/qwindows.dll": b"platform",
        "_internal/python311.dll": b"python",
        "_internal/other_library.pyd": b"other",
    }
    for relative, content in files.items():
        path = tmp_path / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)

    sizes = collect_sizes(tmp_path)
    assert sizes["Whisper Tiny"]["bytes"] == len(b"tiny-model")
    assert sizes["Whisper Base"]["bytes"] == len(b"base-model-data")
    assert sizes["Whisper Small"]["bytes"] == len(b"small-model-data")
    assert sizes["Qwen2.5 1.5B"]["bytes"] == len(b"qwen15")
    assert sizes["Qwen2.5 3B"]["bytes"] == len(b"qwen3")
    assert sizes["FFmpeg"]["bytes"] == len(b"ffmpeg")
    assert sizes["Qt / PySide6"]["bytes"] == len(b"qtcore") + len(b"platform")
    assert sizes["Python runtime"]["bytes"] == len(b"python")
    assert sizes["Остальная программа и ресурсы"]["bytes"] == len(b"other")
    assert sizes["ИТОГО"]["bytes"] == sum(map(len, files.values()))
    assert sizes["ИТОГО"]["files"] == len(files)


def test_bundle_size_report_handles_empty_categories_and_writes_report(tmp_path):
    (tmp_path / "app.exe").write_bytes(b"app")
    sizes = collect_sizes(tmp_path)
    report = format_report(tmp_path, sizes)

    assert "Whisper Tiny" in report
    assert "0.00" in report
    assert "Всего байт: 3" in report


def test_bundle_size_report_rejects_missing_directory(tmp_path):
    import pytest

    with pytest.raises(FileNotFoundError):
        collect_sizes(tmp_path / "missing")


def test_cli_writes_utf8_report_without_non_ascii_console_output(tmp_path):
    import os
    import subprocess
    import sys

    (tmp_path / "app.exe").write_bytes(b"app")
    report_path = tmp_path / "report.txt"
    script = Path(__file__).parents[1] / "tools" / "report_bundle_sizes.py"
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "cp1252"

    result = subprocess.run(
        [sys.executable, str(script), str(tmp_path), "--output", str(report_path)],
        env=env,
        capture_output=True,
        text=True,
        encoding="cp1252",
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "Bundle size report generated successfully."
    report_text = report_path.read_text(encoding="utf-8")
    assert "Остальная программа и ресурсы" in report_text
    assert "Всего байт: 3" in report_text
