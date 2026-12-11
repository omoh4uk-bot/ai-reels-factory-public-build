from pathlib import Path

from ai_reels_factory.project_store import ProjectStore
from ai_reels_factory.variants import VariantKind


def test_segment_variant_history_persists_with_project(tmp_path: Path) -> None:
    store = ProjectStore(tmp_path / "projects.sqlite3")
    project = store.create_project("Варианты")
    variants = store.get_segment_variants(project["id"], "segment-1")
    first = variants.add_revision(VariantKind.ORIGINAL, "2026-12-11T12:00:00Z")
    variants.add_revision(
        VariantKind.ORIGINAL_SUBTITLES,
        "2026-12-11T12:01:00Z",
        subtitle_block_ids=("subtitle-1",),
    )
    variants.select_for_export([first.id])

    store.save_segment_variants(project["id"], variants)
    restored = ProjectStore(tmp_path / "projects.sqlite3").get_segment_variants(
        project["id"], "segment-1"
    )

    assert len(restored.revisions) == 2
    assert restored.selected_revision_ids == [first.id]
    assert restored.selected_for_export()[0].kind is VariantKind.ORIGINAL


def test_missing_segment_variant_history_is_empty(tmp_path: Path) -> None:
    store = ProjectStore(tmp_path / "projects.sqlite3")
    project = store.create_project("Пустой проект")
    variants = store.get_segment_variants(project["id"], "segment-x")
    assert variants.segment_id == "segment-x"
    assert variants.revisions == []
    assert variants.selected_for_export() == []
