"""Crash-tolerant JSON project persistence."""
from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from ai_clip_factory.domain import Project
from ai_clip_factory.persistence import atomic_write_text


class ProjectStore:
    def __init__(self, root: Path):
        self.root = Path(root)

    def create(self, name: str) -> Project:
        safe = self._safe_name(name)
        self.root.mkdir(parents=True, exist_ok=True)
        folder = self.root / f"{safe}_{uuid4().hex[:8]}"
        for child in ("Source", "Clips", "Settings", "Logs"):
            (folder / child).mkdir(parents=True, exist_ok=True)
        project = Project(id=uuid4().hex, name=name.strip(), folder=folder)
        self.save(project)
        return project

    def save(self, project: Project) -> None:
        project.folder.mkdir(parents=True, exist_ok=True)
        payload = project.to_dict()
        payload["updated_at"] = datetime.now(timezone.utc).isoformat()
        target = project.folder / "project.json"
        atomic_write_text(target, json.dumps(payload, ensure_ascii=False, indent=2))

    def load(self, folder: Path) -> Project:
        payload = json.loads((Path(folder) / "project.json").read_text(encoding="utf-8"))
        return Project.from_dict(payload)

    def list_projects(self) -> list[Project]:
        if not self.root.exists():
            return []
        projects = []
        for manifest in self.root.glob("*/project.json"):
            try:
                projects.append(self.load(manifest.parent))
            except (OSError, ValueError, TypeError, KeyError):
                continue
        def last_opened(project: Project) -> float:
            if project.last_opened_at:
                try:
                    return datetime.fromisoformat(project.last_opened_at).timestamp()
                except ValueError:
                    pass
            return project.folder.stat().st_mtime

        return sorted(projects, key=last_opened, reverse=True)

    def import_source(self, project: Project, source: Path) -> Path:
        source = Path(source)
        destination = project.folder / "Source" / source.name
        if source.resolve() != destination.resolve():
            if destination.exists():
                destination = destination.with_name(f"{destination.stem}_{uuid4().hex[:6]}{destination.suffix}")
            shutil.copy2(source, destination)
        project.source_video = destination
        self.save(project)
        return destination

    @staticmethod
    def _safe_name(name: str) -> str:
        cleaned = "".join(c for c in name.strip() if c not in '<>:"/\\|?*').strip(" .")
        if not cleaned:
            raise ValueError("Введите название проекта.")
        return cleaned[:80]

    def save_videos(self, project: Project, target: Path) -> Path:
        """Copy source and completed clips transactionally before project removal."""
        target = Path(target)
        staging = target.with_name(f".{target.name}.{uuid4().hex}.partial")
        source = Path(project.source_video) if project.source_video else None
        clips = project.folder / "Clips"
        try:
            staging.mkdir(parents=True, exist_ok=False)
            if source and source.is_file():
                (staging / "Source").mkdir()
                shutil.copy2(source, staging / "Source" / source.name)
            if clips.exists():
                shutil.copytree(clips, staging / "Clips", dirs_exist_ok=True)
            staging.replace(target)
            return target
        except Exception:
            shutil.rmtree(staging, ignore_errors=True)
            raise
