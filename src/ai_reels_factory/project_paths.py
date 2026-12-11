"""Resolve the persistent user-project folder without deleting existing data."""
from __future__ import annotations

import uuid
from pathlib import Path

DEFAULT_PROJECTS_ROOT = Path("D:/AI Reels Factory Projects")


def _ensure_writable(directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    probe = directory / f".write-check-{uuid.uuid4().hex}"
    try:
        with probe.open("xb") as stream:
            stream.write(b"ok")
    finally:
        probe.unlink(missing_ok=True)


def resolve_projects_root(
    fallback_root: str | Path,
    preferred_root: str | Path = DEFAULT_PROJECTS_ROOT,
) -> tuple[Path, bool]:
    """Return (usable folder, used_fallback) without moving or deleting user files."""
    preferred = Path(preferred_root)
    try:
        _ensure_writable(preferred)
        return preferred, False
    except OSError:
        fallback = Path(fallback_root)
        try:
            _ensure_writable(fallback)
        except OSError as exc:
            raise OSError(
                "Не удалось создать доступную папку для проектов ни на диске D:, "
                "ни в папке Документы."
            ) from exc
        return fallback, True
