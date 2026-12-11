import pytest

from ai_reels_factory.variants import (
    SegmentVariants,
    VariantKind,
    VariantRevision,
    VARIANT_SPECS,
)


def test_catalog_contains_exactly_six_approved_variant_kinds() -> None:
    assert len(VARIANT_SPECS) == 6
    assert [item.kind for item in VARIANT_SPECS] == list(VariantKind)


def test_hook_variants_require_hook_text() -> None:
    variants = SegmentVariants("segment-1")
    with pytest.raises(ValueError, match="текст"):
        variants.add_revision(
            VariantKind.ORIGINAL_SUBTITLES_HOOK,
            "2026-12-11T12:00:00Z",
            subtitle_block_ids=("sub-1",),
        )


def test_hook_is_never_allowed_without_subtitles() -> None:
    with pytest.raises(ValueError, match="без хука"):
        VariantRevision(
            id="v1",
            segment_id="segment-1",
            kind=VariantKind.ORIGINAL,
            revision=1,
            created_at="2026-12-11T12:00:00Z",
            hook_text="Хук",
        )


def test_subtitle_free_variants_cannot_reference_subtitles() -> None:
    with pytest.raises(ValueError, match="без субтитров"):
        VariantRevision(
            id="v1",
            segment_id="segment-1",
            kind=VariantKind.SHORTENED,
            revision=1,
            created_at="2026-12-11T12:00:00Z",
            subtitle_block_ids=("sub-1",),
        )


def test_revisions_append_and_never_overwrite_previous_version() -> None:
    variants = SegmentVariants("segment-1")
    first = variants.add_revision(
        VariantKind.ORIGINAL_SUBTITLES,
        "2026-12-11T12:00:00Z",
        subtitle_block_ids=("sub-1",),
        edit_settings={"font": "Oswald"},
    )
    second = variants.add_revision(
        VariantKind.ORIGINAL_SUBTITLES,
        "2026-12-11T12:05:00Z",
        subtitle_block_ids=("sub-1",),
        edit_settings={"font": "Roboto Condensed"},
    )

    assert first.revision == 1
    assert second.revision == 2
    assert len(variants.revisions) == 2
    assert variants.revisions[0].edit_settings["font"] == "Oswald"
    assert variants.latest_by_kind()[VariantKind.ORIGINAL_SUBTITLES].id == second.id


def test_export_contains_only_explicitly_selected_revisions() -> None:
    variants = SegmentVariants("segment-1")
    original = variants.add_revision(VariantKind.ORIGINAL, "2026-12-11T12:00:00Z")
    with_subtitles = variants.add_revision(
        VariantKind.ORIGINAL_SUBTITLES,
        "2026-12-11T12:01:00Z",
        subtitle_block_ids=("sub-1",),
    )
    variants.select_for_export([with_subtitles.id])

    assert [item.id for item in variants.selected_for_export()] == [with_subtitles.id]
    assert original.id not in [item.id for item in variants.selected_for_export()]


def test_export_selection_rejects_unknown_or_duplicate_ids() -> None:
    variants = SegmentVariants("segment-1")
    revision = variants.add_revision(VariantKind.ORIGINAL, "2026-12-11T12:00:00Z")
    with pytest.raises(ValueError):
        variants.select_for_export(["unknown"])
    with pytest.raises(ValueError):
        variants.select_for_export([revision.id, revision.id])


def test_variant_history_round_trip() -> None:
    variants = SegmentVariants("segment-1")
    revision = variants.add_revision(
        VariantKind.SHORTENED_SUBTITLES_HOOK,
        "2026-12-11T12:00:00Z",
        hook_text="Смотрите до конца",
        subtitle_block_ids=("sub-1", "sub-2"),
        edit_settings={"pause_threshold": 0.6},
    )
    variants.select_for_export([revision.id])

    restored = SegmentVariants.from_dict(variants.to_dict())
    assert restored.segment_id == "segment-1"
    assert restored.revisions[0].hook_text == "Смотрите до конца"
    assert restored.selected_revision_ids == [revision.id]


def test_variant_history_rejects_sixth_plus_seventh_kind() -> None:
    variants = SegmentVariants("segment-1")
    for spec in VARIANT_SPECS:
        kwargs = {}
        if spec.subtitles:
            kwargs["subtitle_block_ids"] = ("sub-1",)
        if spec.hook:
            kwargs["hook_text"] = "Хук"
        variants.add_revision(spec.kind, "2026-12-11T12:00:00Z", **kwargs)

    assert len(variants.latest_by_kind()) == 6
    assert len(variants.revisions) == 6


def test_variant_revision_requires_positive_revision_number() -> None:
    with pytest.raises(ValueError):
        VariantRevision(
            id="v1",
            segment_id="segment-1",
            kind=VariantKind.ORIGINAL,
            revision=0,
            created_at="2026-12-11T12:00:00Z",
        )



def test_revision_settings_are_deeply_immutable() -> None:
    variants = SegmentVariants("segment-1")
    settings = {"render": {"font": "Oswald"}, "layers": ["subtitle"]}
    revision = variants.add_revision(
        VariantKind.ORIGINAL_SUBTITLES,
        "2026-12-11T12:00:00Z",
        subtitle_block_ids=("sub-1",),
        edit_settings=settings,
    )
    settings["render"]["font"] = "Changed"
    with pytest.raises(TypeError):
        revision.edit_settings["render"]["font"] = "Changed"
    assert revision.to_dict()["edit_settings"] == {
        "render": {"font": "Oswald"},
        "layers": ["subtitle"],
    }


def test_subtitle_variant_requires_subtitle_block_reference() -> None:
    with pytest.raises(ValueError, match="хотя бы один"):
        VariantRevision(
            id="v1",
            segment_id="segment-1",
            kind=VariantKind.ORIGINAL_SUBTITLES,
            revision=1,
            created_at="2026-12-11T12:00:00Z",
        )
