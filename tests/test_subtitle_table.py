import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from ai_reels_factory.subtitle_table import SubtitleTableWidget
from ai_reels_factory.subtitles import SubtitleBlock, TranscriptWord


def _app():
    return QApplication.instance() or QApplication([])


def test_table_edits_word_and_emits_serializable_project_state() -> None:
    _app()
    block = SubtitleBlock(
        id="segment-1",
        words=[
            TranscriptWord("превет", 0.1, 0.5),
            TranscriptWord("мир", 0.5, 0.8),
        ],
    )
    table = SubtitleTableWidget()
    emitted = []
    table.blocksChanged.connect(emitted.append)
    table.set_blocks([block])

    assert table.rowCount() == 2
    assert table.item(0, 3).text() == "превет"
    table.item(0, 4).setText("Привет")

    assert block.words[0].text == "превет"
    assert block.words[0].display_text == "Привет"
    assert emitted[-1][0]["words"][0]["text"] == "превет"
    assert emitted[-1][0]["words"][0]["edited_text"] == "Привет"


def test_table_reload_restores_word_edits() -> None:
    _app()
    block = SubtitleBlock(
        id="segment-2",
        words=[TranscriptWord("слово", 1.0, 1.4, edited_text="правка")],
    )
    table = SubtitleTableWidget()
    table.set_blocks([block])
    restored = SubtitleBlock.from_dict(table.blocks()[0].to_dict())
    assert restored.words[0].text == "слово"
    assert restored.words[0].display_text == "правка"
