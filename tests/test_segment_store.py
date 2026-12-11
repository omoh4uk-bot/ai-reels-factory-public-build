from pathlib import Path

from ai_reels_factory.project_store import ProjectStore
from ai_reels_factory.segments import SegmentCollection


def test_candidate_segments_and_manual_boundaries_persist(tmp_path: Path) -> None:
    store = ProjectStore(tmp_path / "projects.sqlite3")
    project = store.create_project("Проект с фрагментами")
    segments = SegmentCollection(source_duration_seconds=900)
    candidate = segments.add(120, 180, title="Кандидат", origin="semantic", score=0.9)
    candidate.adjust_boundaries(116.5, 184)
    candidate.selected = False

    store.save_segments(project["id"], segments)
    restored = ProjectStore(tmp_path / "projects.sqlite3").get_segments(project["id"])

    assert restored is not None
    item = restored.get(candidate.id)
    assert item.start_seconds == 116.5
    assert item.end_seconds == 184
    assert item.suggested_start_seconds == 120
    assert item.suggested_end_seconds == 180
    assert item.selected is False
    assert item.score == 0.9


def test_missing_candidate_segments_return_none(tmp_path: Path) -> None:
    store = ProjectStore(tmp_path / "projects.sqlite3")
    project = store.create_project("Без анализа")

    assert store.get_segments(project["id"]) is None
