"""Resolve bundled read-only application resources for source and frozen builds."""

from __future__ import annotations

import sys
from pathlib import Path


def application_resource_root() -> Path:
    """Return the directory beside the executable, or the source project root."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]
