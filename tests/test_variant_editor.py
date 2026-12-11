from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from ai_reels_factory.segments import SegmentCandidate
from ai_reels_factory.subtitle_table import SubtitleTableWidget
from ai_reels_factory.subtitles import SubtitleBlock, TranscriptWord
from ai_reels_factory.variant_editor import VariantEditorWidget
from ai_reels_factory.variants import SegmentVariants, VariantKind


def _app():
    return QApplication.instance() or QApplication([])


def _segment():
    return SegmentCandidate(
        id="segment-1",
        source_duration_seconds=60,
        suggested_start_seconds=5,
        suggested_end_seconds=20,
        title="Проверка мысли",
    )


def _blocks():
    return [
        SubtitleBlock(
            id="inside",
            start=7,
            end=9,
            words=[TranscriptWord("Привет", 7, 8), TranscriptWord("мир", 8, 9)],
        ),
        SubtitleBlock(
            id="outside",
            start=25,
            end=27,
            words=[TranscriptWord("Позже", 25, 27)],
        ),
    ]


def test_variant_editor_binds_only_subtitles_inside_selected_segment():
    _app()
    widget = VariantEditorWidget()
    widget.set_context(_segment(), _blocks())
    assert widget._subtitle_block_ids == ("inside",)
    assert widget.create_button.isEnabled()


def test_variant_editor_creates_hook_revision_and_requires_hook_text():
    _app()
    widget = VariantEditorWidget()
    widget.set_context(_segment(), _blocks())
    widget.kind_combo.setCurrentIndex(
        widget.kind_combo.findData(VariantKind.ORIGINAL_SUBTITLES_HOOK.value)
    )
    errors = []
    widget.validationError.connect(errors.append)

    widget._create_revision()
    assert errors
    assert widget.variants().revisions == []

    widget.hook_edit.setText("Смотрите до конца")
    widget._create_revision()
    assert len(widget.variants().revisions) == 1
    assert widget.variants().revisions[0].hook_text == "Смотрите до конца"
    assert widget.variants().revisions[0].subtitle_block_ids == ("inside",)


def test_variant_editor_keeps_previous_revisions_and_persists_export_selection():
    _app()
    widget = VariantEditorWidget()
    widget.set_context(_segment(), _blocks())
    widget._create_revision()
    widget._create_revision()
    assert len(widget.variants().revisions) == 2

    first = widget.table.item(0, 3)
    first.setCheckState(Qt.CheckState.Checked)

    assert widget.variants().selected_revision_ids == [
        widget.variants().revisions[0].id
    ]
    assert len(widget.variants().revisions) == 2


def test_variant_editor_disables_hook_field_for_non_hook_variants():
    _app()
    widget = VariantEditorWidget()
    widget.set_context(_segment(), _blocks())
    assert not widget.hook_edit.isEnabled()
    widget.kind_combo.setCurrentIndex(
        widget.kind_combo.findData(VariantKind.SHORTENED_SUBTITLES_HOOK.value)
    )
    assert widget.hook_edit.isEnabled()


def test_variant_editor_without_segment_cannot_create_revisions():
    _app()
    widget = VariantEditorWidget()
    widget.set_context(None, [])
    assert not widget.create_button.isEnabled()


def test_subtitle_variant_cannot_be_created_without_overlapping_blocks():
    _app()
    widget = VariantEditorWidget()
    widget.set_context(_segment(), [])
    widget.kind_combo.setCurrentIndex(
        widget.kind_combo.findData(VariantKind.ORIGINAL_SUBTITLES.value)
    )
    assert not widget.create_button.isEnabled()
    assert not widget.hook_edit.isEnabled()
