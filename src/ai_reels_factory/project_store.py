"""SQLite-backed project metadata and autosave state.

The database is local to the user's machine. No network access is performed.
"""
from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ai_reels_factory.segments import SegmentCollection
from ai_reels_factory.engines.speech import Transcript
from ai_reels_factory.variants import SegmentVariants


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


class ProjectStore:
    """Persist projects and their latest recoverable editor state."""

    def __init__(self, database_path: str | Path) -> None:
        self.database_path = Path(database_path)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def _initialize(self) -> None:
        with self._connect() as db:
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS projects (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    source_video_path TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    state_json TEXT NOT NULL DEFAULT '{}'
                )
                """
            )
            db.execute(
                "CREATE INDEX IF NOT EXISTS idx_projects_updated_at "
                "ON projects(updated_at DESC)"
            )

    def create_project(
        self, name: str, source_video_path: str | Path | None = None
    ) -> dict[str, Any]:
        clean_name = name.strip()
        if not clean_name:
            raise ValueError("Название проекта не может быть пустым.")
        project_id = str(uuid.uuid4())
        now = _utc_now()
        source = str(source_video_path) if source_video_path is not None else None
        with self._connect() as db:
            db.execute(
                """INSERT INTO projects
                   (id, name, source_video_path, created_at, updated_at, state_json)
                   VALUES (?, ?, ?, ?, ?, '{}')""",
                (project_id, clean_name, source, now, now),
            )
        return self.get_project(project_id)

    def get_project(self, project_id: str) -> dict[str, Any]:
        with self._connect() as db:
            row = db.execute(
                "SELECT * FROM projects WHERE id = ?", (project_id,)
            ).fetchone()
        if row is None:
            raise KeyError(f"Проект не найден: {project_id}")
        return self._row_to_dict(row)

    def list_projects(self) -> list[dict[str, Any]]:
        with self._connect() as db:
            rows = db.execute(
                "SELECT * FROM projects ORDER BY updated_at DESC, name COLLATE NOCASE"
            ).fetchall()
        return [self._row_to_dict(row) for row in rows]

    def rename_project(self, project_id: str, name: str) -> dict[str, Any]:
        clean_name = name.strip()
        if not clean_name:
            raise ValueError("Название проекта не может быть пустым.")
        with self._connect() as db:
            cursor = db.execute(
                "UPDATE projects SET name = ?, updated_at = ? WHERE id = ?",
                (clean_name, _utc_now(), project_id),
            )
            if cursor.rowcount == 0:
                raise KeyError(f"Проект не найден: {project_id}")
        return self.get_project(project_id)

    def save_state(self, project_id: str, state: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(state, dict):
            raise TypeError("Состояние проекта должно быть словарём.")
        try:
            serialized = json.dumps(state, ensure_ascii=False, separators=(",", ":"))
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Состояние проекта нельзя сохранить: {exc}") from exc
        with self._connect() as db:
            cursor = db.execute(
                "UPDATE projects SET state_json = ?, updated_at = ? WHERE id = ?",
                (serialized, _utc_now(), project_id),
            )
            if cursor.rowcount == 0:
                raise KeyError(f"Проект не найден: {project_id}")
        return self.get_project(project_id)

    def save_transcript(self, project_id: str, transcript: Transcript) -> dict[str, Any]:
        """Append a new immutable recognition revision and mark it as current."""
        if not isinstance(transcript, Transcript):
            raise TypeError("Ожидается транскрипт Whisper.")
        project = self.get_project(project_id)
        state = project.get("state", {})
        history = state.setdefault("transcript_versions", [])
        revision = {
            "revision": len(history) + 1,
            "created_at": _utc_now(),
            "transcript": transcript.to_dict(),
        }
        history.append(revision)
        state["transcript"] = transcript.to_dict()
        state["active_transcript_revision"] = revision["revision"]
        return self.save_state(project_id, state)

    def get_transcript(self, project_id: str) -> Transcript | None:
        """Restore the current transcript, or return None before recognition."""
        project = self.get_project(project_id)
        state = project.get("state", {})
        stored = state.get("transcript")
        if stored is None:
            history = state.get("transcript_versions", [])
            if history:
                stored = history[-1].get("transcript")
        if stored is None:
            return None
        return Transcript.from_dict(stored)

    def get_transcript_versions(self, project_id: str) -> list[dict[str, Any]]:
        """Return recognition revision metadata and payloads in creation order."""
        project = self.get_project(project_id)
        state = project.get("state", {})
        history = state.get("transcript_versions")
        if history is not None:
            return history
        legacy = state.get("transcript")
        if legacy is None:
            return []
        return [{"revision": 1, "created_at": None, "transcript": legacy}]
    def save_segments(
        self, project_id: str, segments: SegmentCollection
    ) -> dict[str, Any]:
        """Persist the candidate segments and their current boundaries."""
        if not isinstance(segments, SegmentCollection):
            raise TypeError("Ожидается коллекция фрагментов.")
        project = self.get_project(project_id)
        state = project.get("state", {})
        state["segments"] = segments.to_dict()
        return self.save_state(project_id, state)

    def get_segments(self, project_id: str) -> SegmentCollection | None:
        """Restore saved candidates, or return None if analysis has not run."""
        project = self.get_project(project_id)
        stored = project.get("state", {}).get("segments")
        if stored is None:
            return None
        return SegmentCollection.from_dict(stored)

    def save_segment_variants(
        self, project_id: str, variants: SegmentVariants
    ) -> dict[str, Any]:
        """Append or persist the complete version history for one segment."""
        if not isinstance(variants, SegmentVariants):
            raise TypeError("Ожидается коллекция вариантов фрагмента.")
        project = self.get_project(project_id)
        state = project.get("state", {})
        all_variants = state.setdefault("segment_variants", {})
        all_variants[variants.segment_id] = variants.to_dict()
        return self.save_state(project_id, state)

    def get_segment_variants(
        self, project_id: str, segment_id: str
    ) -> SegmentVariants:
        """Restore variant history, returning an empty collection if absent."""
        project = self.get_project(project_id)
        stored = project.get("state", {}).get("segment_variants", {}).get(segment_id)
        if stored is None:
            return SegmentVariants(segment_id=segment_id)
        return SegmentVariants.from_dict(stored)

    @staticmethod
    def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
        item = dict(row)
        item["state"] = json.loads(item.pop("state_json"))
        return item
