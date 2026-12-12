"""Locate bundled runtime tools; PATH fallback is development-only."""
from __future__ import annotations

import shutil
import sys
from pathlib import Path


def bundled_executable(name: str) -> str:
    filename = name + (".exe" if sys.platform == "win32" and not name.lower().endswith(".exe") else "")
    roots: list[Path] = []
    if getattr(sys, "frozen", False):
        roots.extend([Path(sys.executable).resolve().parent, Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))])
    else:
        project_root = Path(__file__).resolve().parents[2]
        roots.extend([project_root / "resources", project_root])

    relative_paths = (
        Path("resources") / "ffmpeg" / "bin" / filename,
        Path("ffmpeg") / "bin" / filename,
        Path("resources") / "ffmpeg" / filename,
        Path("ffmpeg") / filename,
        Path("bin") / filename,
        Path(filename),
    )
    for root in roots:
        for relative in relative_paths:
            candidate = root / relative
            if candidate.is_file():
                return str(candidate)

    if not getattr(sys, "frozen", False):
        return shutil.which(name) or name
    raise FileNotFoundError(f"В комплекте приложения отсутствует {filename}. Переустановите AI Clip Factory.")



def resource_path(relative: str | Path) -> Path:
    """Resolve read-only assets shipped with the app or available in a source checkout."""
    base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    if not getattr(sys, "frozen", False):
        base = Path(__file__).resolve().parents[2]
    return base / "resources" / relative
