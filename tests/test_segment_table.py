import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from ai_reels_factory.segment_table import SegmentTableWidget
from ai_reels_factory.segments import SegmentCollection


def _app():
    return QApplication.instance() or QApplication([])


def test_segment_table_edits_bounds_and_emits_updated_collection() -> None:
    _app()
    collection = SegmentCollection(source_duration_seconds=300)
    candidate = collection.add(20, 50, title="Кандидат")
    table = SegmentTableWidget()
    emitted = []
    table.segmentsChanged.connect(emitted.append)
    table.set_segments(collection)

    table.item(0, 3).setText("18.5")
    table.item(0, 4).setText("55")

    assert candidate.start_seconds == 18.5
    assert candidate.end_seconds == 55
    assert table.item(0, 5).text() == "36.500"
    assert emitted[-1]["segments"][0]["start_seconds"] == 18.5


def test_segment_table_selection_is_persisted() -> None:
    _app()
    collection = SegmentCollection(source_duration_seconds=300)
    candidate = collection.add(20, 50)
    table = SegmentTableWidget()
    table.set_segments(collection)

    table.item(0, 0).setCheckState(Qt.CheckState.Unchecked)

    assert candidate.selected is False
    assert collection.selected() == []


def test_segment_table_can_return_selected_row_start_for_player_seek() -> None:
    _app()
    collection = SegmentCollection(source_duration_seconds=300)
    collection.add(20, 50)
    table = SegmentTableWidget()
    table.set_segments(collection)
    table.setCurrentCell(0, 1)

    assert table.selected_segment_start() == 20


def test_segment_table_rejects_invalid_edit_and_restores_last_valid_values() -> None:
    _app()
    collection = SegmentCollection(source_duration_seconds=300)
    candidate = collection.add(20, 50)
    table = SegmentTableWidget()
    table.set_segments(collection)

    table.item(0, 3).setText("60")

    assert candidate.start_seconds == 20
    assert candidate.end_seconds == 50
    assert table.item(0, 3).text() == "20.000"
    assert table.item(0, 4).text() == "50.000"



def test_segment_table_shows_recommendation_and_explanation_and_allows_rename() -> None:
    _app()
    collection = SegmentCollection(source_duration_seconds=300)
    candidate = collection.add(
        20,
        50,
        title="Исходное название",
        explanation="Короткое объяснение содержательной мысли.",
        recommended=True,
    )
    table = SegmentTableWidget()
    table.set_segments(collection)

    assert table.item(0, 1).text() == "Да"
    assert table.item(0, 6).text() == candidate.explanation
    table.item(0, 2).setText("Новое название")

    assert candidate.title == "Новое название"



def test_segment_table_marks_candidate_outside_preferred_duration() -> None:
    _app()
    collection = SegmentCollection(source_duration_seconds=300)
    collection.add(
        20,
        150,
        title="Длинная мысль",
        duration_warning=True,
    )
    table = SegmentTableWidget()
    table.set_segments(collection)

    assert "проверить" in table.item(0, 5).text()
    assert "не обрезали автоматически" in table.item(0, 5).toolTip()
