"""Fail closed when the offline release bundle is missing required assets or notices."""
from __future__ import annotations

import argparse
from pathlib import Path


def verify(root: Path) -> None:
    root = Path(root)
    errors: list[str] = []

    ffmpeg = root / "ffmpeg"
    for name in ("ffmpeg.exe", "ffprobe.exe"):
        path = ffmpeg / "bin" / name
        if not path.is_file() or path.stat().st_size == 0:
            errors.append(f"Отсутствует или пустой файл: {path}")
    dlls = list((ffmpeg / "bin").glob("*.dll")) if (ffmpeg / "bin").is_dir() else []
    if not dlls:
        errors.append("В комплекте FFmpeg не найдены DLL-зависимости.")
    ffmpeg_license = ffmpeg / "LICENSE.txt"
    if not ffmpeg_license.is_file() or ffmpeg_license.stat().st_size == 0:
        errors.append(f"Отсутствует лицензия выбранной сборки FFmpeg: {ffmpeg_license}")

    models = root / "models"
    for name in ("tiny", "base", "small"):
        folder = models / "whisper" / name
        for filename in ("config.json", "model.bin"):
            path = folder / filename
            if not path.is_file() or path.stat().st_size == 0:
                errors.append(f"Отсутствует или пустой файл модели Whisper: {path}")
        notices = [
            path for path in folder.iterdir()
            if path.is_file() and path.name.upper().startswith(("LICENSE", "COPYING", "NOTICE"))
        ] if folder.is_dir() else []
        if not notices:
            errors.append(f"Для Whisper {name} не найден файл лицензии/уведомления в {folder}")

    for name in ("qwen2.5-1.5b-instruct", "qwen2.5-3b-instruct"):
        model = models / "qwen" / f"{name}.gguf"
        license_file = models / "qwen" / f"{name}.gguf.LICENSE"
        if not model.is_file() or model.stat().st_size == 0:
            errors.append(f"Отсутствует или пустая модель Qwen: {model}")
        if not license_file.is_file() or license_file.stat().st_size == 0:
            errors.append(f"Отсутствует лицензия модели Qwen: {license_file}")

    if errors:
        raise RuntimeError("Проверка ресурсов сборки не пройдена:\\n- " + "\\n- ".join(errors))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--resources", type=Path, default=Path("resources"))
    verify(parser.parse_args().resources)
