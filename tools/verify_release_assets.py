"""Fail closed when the offline release bundle is missing required assets or notices."""
from __future__ import annotations

import argparse
import json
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
    cache_dirs = list(models.rglob(".cache")) if models.is_dir() else []
    if cache_dirs:
        errors.append(
            "В комплекте остались служебные кэши загрузчика моделей: "
            + ", ".join(str(path.relative_to(models)) for path in cache_dirs)
        )

    for name in ("tiny", "base", "small"):
        folder = models / "whisper" / name
        for filename in ("config.json", "model.bin"):
            path = folder / filename
            if not path.is_file() or path.stat().st_size == 0:
                errors.append(f"Отсутствует или пустой файл модели Whisper: {path}")
        model_card = folder / "README.md"
        if not model_card.is_file() or "license: mit" not in model_card.read_text(
            encoding="utf-8", errors="replace"
        ).lower():
            errors.append(
                f"Для Whisper {name} отсутствует model card с объявленной лицензией MIT: {model_card}"
            )

    qwen_dir = models / "qwen"
    duplicate_sources = list(qwen_dir.glob("qwen2.5-*-instruct-q4_k_m.gguf"))
    if duplicate_sources:
        errors.append(
            "В комплекте найдены лишние исходные копии Qwen GGUF: "
            + ", ".join(path.name for path in duplicate_sources)
        )

    for name in ("qwen2.5-1.5b-instruct", "qwen2.5-3b-instruct"):
        model = models / "qwen" / f"{name}.gguf"
        license_file = models / "qwen" / f"{name}.gguf.LICENSE"
        if not model.is_file() or model.stat().st_size == 0:
            errors.append(f"Отсутствует или пустая модель Qwen: {model}")
        if not license_file.is_file() or license_file.stat().st_size == 0:
            errors.append(f"Отсутствует лицензия модели Qwen: {license_file}")

    manifest_path = models / "MODEL_SOURCES.json"
    if not manifest_path.is_file():
        errors.append(f"Отсутствует манифест источников и ревизий моделей: {manifest_path}")
    else:
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            for family, names in (
                ("whisper", ("tiny", "base", "small")),
                ("qwen", ("qwen2.5-1.5b-instruct.gguf", "qwen2.5-3b-instruct.gguf")),
            ):
                for name in names:
                    entry = manifest.get(family, {}).get(name, {})
                    if not entry.get("repository") or not entry.get("revision"):
                        errors.append(f"В манифесте нет источника/ревизии: {family}/{name}")
        except (OSError, json.JSONDecodeError, AttributeError):
            errors.append(f"Манифест источников моделей повреждён: {manifest_path}")

    if errors:
        raise RuntimeError("Проверка ресурсов сборки не пройдена:\n- " + "\n- ".join(errors))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--resources", type=Path, default=Path("resources"))
    verify(parser.parse_args().resources)
