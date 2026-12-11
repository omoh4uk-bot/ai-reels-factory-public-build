"""Табличный редактор субтитров с правкой на уровне слов."""

from __future__ import annotations

from PySide6.QtCore import QSignalBlocker, Qt, Signal
from PySide6.QtWidgets import QHeaderView, QTableWidget, QTableWidgetItem

from ai_reels_factory.subtitles import SubtitleBlock


class SubtitleTableWidget(QTableWidget):
    """Показывает таймкоды и исходный/исправленный текст каждого слова."""

    blocksChanged = Signal(list)

    def __init__(self, parent=None) -> None:
        super().__init__(0, 5, parent)
        self.setHorizontalHeaderLabels(
            ["Блок", "Начало", "Конец", "Исходное слово", "Текст для субтитров"]
        )
        self.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.setAlternatingRowColors(True)
        self.setWordWrap(False)
        self.setToolTip(
            "Исправляйте слова в последнем столбце. Исходное распознавание сохраняется."
        )
        self._blocks: list[SubtitleBlock] = []
        self._row_to_word: list[tuple[int, int]] = []
        self.itemChanged.connect(self._on_item_changed)

    def set_blocks(self, blocks: list[SubtitleBlock]) -> None:
        self._blocks = blocks
        self._row_to_word = []
        blocker = QSignalBlocker(self)
        self.setRowCount(0)
        for block_index, block in enumerate(blocks):
            for word_index, word in enumerate(block.words):
                row = self.rowCount()
                self.insertRow(row)
                self._row_to_word.append((block_index, word_index))
                values = [
                    block.id,
                    f"{word.start:.2f}",
                    f"{word.end:.2f}",
                    word.text,
                    word.display_text,
                ]
                for column, value in enumerate(values):
                    item = QTableWidgetItem(value)
                    if column != 4:
                        item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                    self.setItem(row, column, item)
        del blocker

    def blocks(self) -> list[SubtitleBlock]:
        return self._blocks

    def _on_item_changed(self, item: QTableWidgetItem) -> None:
        if item.column() != 4 or not 0 <= item.row() < len(self._row_to_word):
            return
        block_index, word_index = self._row_to_word[item.row()]
        try:
            self._blocks[block_index].edit_word(word_index, item.text())
        except (ValueError, IndexError):
            word = self._blocks[block_index].words[word_index]
            blocker = QSignalBlocker(self)
            item.setText(word.display_text)
            del blocker
            return
        self.blocksChanged.emit([block.to_dict() for block in self._blocks])
