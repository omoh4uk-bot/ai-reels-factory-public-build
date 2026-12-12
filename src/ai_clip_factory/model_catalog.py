"""Installed and user-added local model catalogue."""
from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4


@dataclass(frozen=True)
class ModelEntry:
    name: str
    path: Path
    built_in: bool


class ModelCatalog:
    BUILT_IN_QWEN = {
        "qwen2.5-1.5b-instruct": "qwen2.5-1.5b-instruct.gguf",
        "qwen2.5-3b-instruct": "qwen2.5-3b-instruct.gguf",
    }

    def __init__(self, bundled_root: Path, user_root: Path):
        self.bundled_root = Path(bundled_root)
        self.user_root = Path(user_root)
        self.custom_root = self.user_root / "Qwen" / "Custom"

    def qwen_models(self) -> list[ModelEntry]:
        entries = []
        for name, filename in self.BUILT_IN_QWEN.items():
            path = self.bundled_root / "qwen" / filename
            if path.is_file():
                entries.append(ModelEntry(name, path, True))
        if self.custom_root.exists():
            for path in sorted(self.custom_root.glob("*.gguf")):
                entries.append(ModelEntry(path.stem, path, False))
        return entries

    def add_qwen_model(self, source: Path) -> ModelEntry:
        source = Path(source)
        if not source.is_file() or source.suffix.lower() != ".gguf":
            raise ValueError("Поддерживаются локальные модели Qwen в формате GGUF.")
        self.custom_root.mkdir(parents=True, exist_ok=True)
        target = self.custom_root / source.name
        if target.exists():
            target = self.custom_root / f"{source.stem}_{uuid4().hex[:6]}{source.suffix}"
        shutil.copy2(source, target)
        return ModelEntry(target.stem, target, False)

    def remove_custom_model(self, entry: ModelEntry) -> None:
        if entry.built_in:
            raise ValueError("Встроенную модель нельзя удалить.")
        resolved = entry.path.resolve()
        if resolved.parent != self.custom_root.resolve():
            raise ValueError("Можно удалять только модели, добавленные пользователем.")
        resolved.unlink(missing_ok=True)
