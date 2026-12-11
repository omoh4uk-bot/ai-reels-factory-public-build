"""Таблица смысловых кандидатов с редактированием названий и границ."""

from __future__ import annotations

from PySide6.QtCore import QSignalBlocker, Qt, Signal
from PySide6.QtWidgets import QHeaderView, QTableWidget, QTableWidgetItem

from ai_reels_factory.segments import SegmentCollection


class SegmentTableWidget(QTableWidget):
    """Показывает рекомендацию, объяснение, выбор и рабочие границы кандидата."""

    segmentsChanged = Signal(dict)

    def __init__(self, parent=None) -> None:
        super().__init__(0, 7, parent)
        self.setHorizontalHeaderLabels(
            [
                "В экспорт",
                "Рекомендация",
                "Название",
                "Начало, сек",
                "Конец, сек",
                "Длительность",
                "Почему выбран",
            ]
        )
        header = self.horizontalHeader()
        for column in (0, 1, 3, 4, 5):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(6, QHeaderView.ResizeMode.Stretch)
        self.setAlternatingRowColors(True)
        self.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.setWordWrap(True)
        self._collection: SegmentCollection | None = None
        self.itemChanged.connect(self._on_item_changed)

    def set_segments(self, collection: SegmentCollection | None) -> None:
        self._collection = collection
        blocker = QSignalBlocker(self)
        self.setRowCount(0)
        if collection is not None:
            for segment in collection.segments:
                row = self.rowCount()
                self.insertRow(row)
                selected = QTableWidgetItem()
                selected.setFlags(
                    (selected.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                    & ~Qt.ItemFlag.ItemIsEditable
                )
                selected.setCheckState(
                    Qt.CheckState.Checked if segment.selected else Qt.CheckState.Unchecked
                )
                selected.setData(Qt.ItemDataRole.UserRole, segment.id)
                self.setItem(row, 0, selected)

                recommendation = QTableWidgetItem("Да" if segment.recommended else "—")
                recommendation.setFlags(recommendation.flags() & ~Qt.ItemFlag.ItemIsEditable)
                recommendation.setData(Qt.ItemDataRole.UserRole, segment.id)
                self.setItem(row, 1, recommendation)

                title = QTableWidgetItem(segment.title)
                title.setData(Qt.ItemDataRole.UserRole, segment.id)
                self.setItem(row, 2, title)

                for column, value in ((3, segment.start_seconds), (4, segment.end_seconds)):
                    item = QTableWidgetItem(f"{value:.3f}")
                    item.setData(Qt.ItemDataRole.UserRole, segment.id)
                    self.setItem(row, column, item)

                duration_text = f"{segment.duration_seconds:.3f}"
                if segment.duration_warning:
                    duration_text += " (проверить)"
                duration = QTableWidgetItem(duration_text)
                if segment.duration_warning:
                    duration.setToolTip(
                        "Фрагмент выходит за предпочтительный диапазон длительности. "
                        "Законченную мысль не обрезали автоматически."
                    )
                duration.setFlags(duration.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.setItem(row, 5, duration)

                explanation = QTableWidgetItem(segment.explanation)
                explanation.setFlags(explanation.flags() & ~Qt.ItemFlag.ItemIsEditable)
                explanation.setToolTip(segment.explanation)
                self.setItem(row, 6, explanation)
        del blocker
        self.resizeRowsToContents()

    def collection(self) -> SegmentCollection | None:
        return self._collection

    def selected_segment_start(self) -> float | None:
        if self._collection is None or self.currentRow() < 0:
            return None
        item = self.item(self.currentRow(), 0)
        if item is None:
            return None
        segment = self._collection.get(str(item.data(Qt.ItemDataRole.UserRole)))
        return float(segment.start_seconds)

    def _on_item_changed(self, item: QTableWidgetItem) -> None:
        if self._collection is None:
            return
        segment_id = item.data(Qt.ItemDataRole.UserRole)
        if not segment_id:
            return
        segment = self._collection.get(str(segment_id))
        if item.column() == 0:
            self._collection.set_selected(
                segment.id, item.checkState() == Qt.CheckState.Checked
            )
        elif item.column() == 2:
            segment.title = item.text().strip()
        elif item.column() in (3, 4):
            start_item = self.item(item.row(), 3)
            end_item = self.item(item.row(), 4)
            try:
                start = float(start_item.text().replace(",", "."))
                end = float(end_item.text().replace(",", "."))
                segment.adjust_boundaries(start, end)
            except (ValueError, AttributeError):
                blocker = QSignalBlocker(self)
                start_item.setText(f"{segment.start_seconds:.3f}")
                end_item.setText(f"{segment.end_seconds:.3f}")
                del blocker
                return
            blocker = QSignalBlocker(self)
            self.item(item.row(), 3).setText(f"{segment.start_seconds:.3f}")
            self.item(item.row(), 4).setText(f"{segment.end_seconds:.3f}")
            self.item(item.row(), 5).setText(f"{segment.duration_seconds:.3f}")
            del blocker
        self.segmentsChanged.emit(self._collection.to_dict())
