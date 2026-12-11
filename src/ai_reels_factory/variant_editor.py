"""Редактор шести вариантов Reels с неизменяемой историей редакций."""

from __future__ import annotations

from datetime import datetime, timezone

from PySide6.QtCore import QSignalBlocker, Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ai_reels_factory.segments import SegmentCandidate
from ai_reels_factory.subtitles import SubtitleBlock
from ai_reels_factory.variants import (
    SPEC_BY_KIND,
    VARIANT_SPECS,
    SegmentVariants,
    VariantKind,
)


class VariantEditorWidget(QWidget):
    """Creates immutable variant revisions and tracks explicit export selection."""

    variantsChanged = Signal(dict)
    validationError = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._segment_id: str | None = None
        self._subtitle_block_ids: tuple[str, ...] = ()
        self._variants = SegmentVariants(segment_id="pending")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        self.segment_label = QLabel("Выберите фрагмент, чтобы подготовить варианты.")
        self.segment_label.setObjectName("muted")
        self.segment_label.setWordWrap(True)
        layout.addWidget(self.segment_label)

        controls = QHBoxLayout()
        self.kind_combo = QComboBox()
        for spec in VARIANT_SPECS:
            self.kind_combo.addItem(spec.title, spec.kind.value)
        self.kind_combo.setAccessibleName("Тип варианта Reels")
        controls.addWidget(self.kind_combo, 2)

        self.hook_edit = QLineEdit()
        self.hook_edit.setPlaceholderText("Текст хука (только для вариантов с хуком)")
        self.hook_edit.setAccessibleName("Текст хука")
        controls.addWidget(self.hook_edit, 2)

        self.create_button = QPushButton("Создать редакцию")
        self.create_button.setObjectName("primaryButton")
        self.create_button.setEnabled(False)
        self.create_button.clicked.connect(self._create_revision)
        controls.addWidget(self.create_button)
        layout.addLayout(controls)

        self.hint_label = QLabel(
            "Субтитры автоматически привязываются только к словам внутри выбранного фрагмента."
        )
        self.hint_label.setObjectName("muted")
        self.hint_label.setWordWrap(True)
        layout.addWidget(self.hint_label)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(
            ["Вариант", "Редакция", "Хук", "В экспорт"]
        )
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setStretchLastSection(False)
        self.table.setColumnWidth(0, 280)
        self.table.setColumnWidth(1, 85)
        self.table.setColumnWidth(2, 260)
        self.table.setColumnWidth(3, 100)
        self.table.setMinimumHeight(130)
        self.table.itemChanged.connect(self._on_item_changed)
        layout.addWidget(self.table)

        self.kind_combo.currentIndexChanged.connect(self._update_controls)
        self._update_controls()

    def set_context(
        self,
        segment: SegmentCandidate | None,
        subtitle_blocks: list[SubtitleBlock],
        variants: SegmentVariants | None = None,
    ) -> None:
        """Load a segment's revision history and only its overlapping subtitle blocks."""
        blocker = QSignalBlocker(self.table)
        self._segment_id = segment.id if segment is not None else None
        if segment is None:
            self._subtitle_block_ids = ()
            self._variants = SegmentVariants(segment_id="pending")
            self.segment_label.setText("Выберите фрагмент, чтобы подготовить варианты.")
        else:
            assert segment.start_seconds is not None and segment.end_seconds is not None
            self._subtitle_block_ids = tuple(
                block.id
                for block in subtitle_blocks
                if block.end > segment.start_seconds and block.start < segment.end_seconds
            )
            self._variants = variants or SegmentVariants(segment_id=segment.id)
            if self._variants.segment_id != segment.id:
                raise ValueError("История вариантов относится к другому фрагменту.")
            self.segment_label.setText(
                f"Фрагмент: {segment.title or segment.id} · "
                f"{segment.start_seconds:.2f}–{segment.end_seconds:.2f} сек. · "
                f"подходящих блоков субтитров: {len(self._subtitle_block_ids)}"
            )
        del blocker
        self._render_revisions()
        self._update_controls()

    def variants(self) -> SegmentVariants:
        return self._variants

    def _update_controls(self, *_args) -> None:
        kind = VariantKind(self.kind_combo.currentData())
        spec = SPEC_BY_KIND[kind]
        has_subtitles = bool(self._subtitle_block_ids)
        self.hook_edit.setEnabled(
            self._segment_id is not None and spec.hook and has_subtitles
        )
        if not spec.hook:
            self.hook_edit.clear()
        self.create_button.setEnabled(
            self._segment_id is not None and (not spec.subtitles or has_subtitles)
        )
        if spec.subtitles and not has_subtitles:
            self.hint_label.setText(
                "В выбранном фрагменте нет блоков субтитров. "
                "Сначала выполните распознавание или проверьте границы фрагмента."
            )
        else:
            self.hint_label.setText(
                "Субтитры автоматически привязываются только к словам внутри выбранного фрагмента."
            )

    def _create_revision(self) -> None:
        if self._segment_id is None:
            return
        kind = VariantKind(self.kind_combo.currentData())
        spec = SPEC_BY_KIND[kind]
        hook_text = self.hook_edit.text().strip() if spec.hook else None
        try:
            revision = self._variants.add_revision(
                kind,
                datetime.now(timezone.utc).isoformat(timespec="seconds"),
                hook_text=hook_text,
                subtitle_block_ids=self._subtitle_block_ids if spec.subtitles else (),
            )
        except (TypeError, ValueError) as exc:
            self.validationError.emit(str(exc))
            return
        self._render_revisions()
        self.variantsChanged.emit(self._variants.to_dict())
        self.hint_label.setText(
            f"Создана редакция {revision.revision}. Предыдущие редакции сохранены."
        )

    def _render_revisions(self) -> None:
        blocker = QSignalBlocker(self.table)
        self.table.setRowCount(0)
        selected = set(self._variants.selected_revision_ids)
        for revision in self._variants.revisions:
            row = self.table.rowCount()
            self.table.insertRow(row)
            spec = SPEC_BY_KIND[revision.kind]
            values = (
                spec.title,
                str(revision.revision),
                revision.hook_text or "—",
            )
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setData(Qt.ItemDataRole.UserRole, revision.id)
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.table.setItem(row, column, item)
            export_item = QTableWidgetItem()
            export_item.setData(Qt.ItemDataRole.UserRole, revision.id)
            export_item.setFlags(
                (export_item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                & ~Qt.ItemFlag.ItemIsEditable
            )
            export_item.setCheckState(
                Qt.CheckState.Checked
                if revision.id in selected
                else Qt.CheckState.Unchecked
            )
            export_item.setToolTip("Отметьте только те редакции, которые нужно экспортировать.")
            self.table.setItem(row, 3, export_item)
        del blocker
        self.table.resizeRowsToContents()

    def _on_item_changed(self, item: QTableWidgetItem) -> None:
        if item.column() != 3:
            return
        revision_ids = []
        for row in range(self.table.rowCount()):
            export_item = self.table.item(row, 3)
            if export_item and export_item.checkState() == Qt.CheckState.Checked:
                revision_ids.append(str(export_item.data(Qt.ItemDataRole.UserRole)))
        try:
            self._variants.select_for_export(revision_ids)
        except ValueError as exc:
            self.validationError.emit(str(exc))
            self._render_revisions()
            return
        self.variantsChanged.emit(self._variants.to_dict())
