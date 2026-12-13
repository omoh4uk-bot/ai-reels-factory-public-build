""""Report a disjoint size breakdown of a PyInstaller onedir bundle."""
from __future__ import annotations

import argparse
from pathlib import Path

CATEGORIES = (
    ("Whisper Tiny", "whisper/tiny/"),
    ("Whisper Base", "whisper/base/"),
    ("Whisper Small", "whisper/small/"),
    ("Qwen2.5 1.5B", "qwen/qwen2.5-1.5b-instruct.gguf"),
    ("Qwen2.5 3B", "qwen/qwen2.5-3b-instruct.gguf"),
)


def _category(relative_path: str) -> str:
    path = relative_path.lower().replace("\\\\", "/")
    for name, marker in CATEGORIES:
        if marker in path:
            return name
    if "/resources/ffmpeg/" in f"/{path}":
        return "FFmpeg"
    parts = path.split("/")
    if "pyside6" in parts or "shiboken6" in parts:
        return "Qt / PySide6"
    filename = parts[-1]
    if (
        filename in {"python.exe", "pythonw.exe", "base_library.zip"}
        or (filename.startswith("python3") and filename.endswith(".dll"))
        or "python3" in parts
    ):
        return "Python runtime"
    return "Остальная программа и ресурсы"


def collect_sizes(root: Path) -> dict[str, dict[str, int]]:
    """Return per-category byte and file totals; each file belongs to one category."""
    root = root.resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Staged application directory does not exist: {root}")

    result: dict[str, dict[str, int]] = {}
    for file_path in sorted(root.rglob("*")):
        if not file_path.is_file():
            continue
        category = _category(file_path.relative_to(root).as_posix())
        bucket = result.setdefault(category, {"bytes": 0, "files": 0})
        bucket["bytes"] += file_path.stat().st_size
        bucket["files"] += 1

    total_bytes = sum(item["bytes"] for item in result.values())
    total_files = sum(item["files"] for item in result.values())
    result["ИТОГО"] = {"bytes": total_bytes, "files": total_files}
    return result


def format_report(root: Path, sizes: dict[str, dict[str, int]]) -> str:
    lines = [
        "AI Clip Factory — размер staged PyInstaller directory",
        f"Каталог: {root.resolve()}",
        "Размеры категорий взаимоисключающие: каждый файл учтён ровно один раз.",
        "",
        f"{'Компонент':38} {'Размер, MiB':>14} {'Размер, GiB':>14} {'Файлов':>10}",
        "-" * 80,
    ]
    order = [
        "Whisper Tiny", "Whisper Base", "Whisper Small", "Qwen2.5 1.5B",
        "Qwen2.5 3B", "FFmpeg", "Qt / PySide6", "Python runtime",
        "Остальная программа и ресурсы",
    ]
    for name in order:
        item = sizes.get(name, {"bytes": 0, "files": 0})
        size = item["bytes"]
        lines.append(
            f"{name:38} {size / 1024**2:14.2f} {size / 1024**3:14.3f} "
            f"{item['files']:10d}"
        )
    total = sizes["ИТОГО"]
    lines.extend([
        "-" * 80,
        f"{'ВСЕГО':38} {total['bytes'] / 1024**2:14.2f} "
        f"{total['bytes'] / 1024**3:14.3f} {total['files']:10d}",
        f"Всего байт: {total['bytes']}",
    ])
    return "\\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("staged_directory", type=Path)
    parser.add_argument("--output", type=Path, help="Also save the report as UTF-8 text.")
    args = parser.parse_args()

    sizes = collect_sizes(args.staged_directory)
    report = format_report(args.staged_directory, sizes)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(report + "\\n", encoding="utf-8")
        # Keep CI console output ASCII-safe; the full localized report is in the UTF-8 artifact.
        print("Bundle size report generated successfully.")
    else:
        # Console encoding varies across Windows hosts; never let reporting break packaging.
        print(f"Bundle size report generated ({sizes['ИТОГО']['files']} files).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
