"""Local disk-space checks for safe project processing."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Callable

MINIMUM_FREE_SPACE_BYTES = 10 * 1024**3


def free_space_bytes(
    path: str | Path,
    *,
    disk_usage: Callable = shutil.disk_usage,
) -> int:
    """Return free bytes on the volume containing path."""
    return int(disk_usage(Path(path)).free)


def has_low_disk_space(
    path: str | Path,
    *,
    minimum_free_bytes: int = MINIMUM_FREE_SPACE_BYTES,
    disk_usage: Callable = shutil.disk_usage,
) -> bool:
    """True when the containing volume has less than the requested free space."""
    if minimum_free_bytes < 0:
        raise ValueError("Минимальный объём свободного места не может быть отрицательным.")
    return free_space_bytes(path, disk_usage=disk_usage) < minimum_free_bytes
