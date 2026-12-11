"""Background worker for local sequential MP4 export of selected variants."""

from __future__ import annotations

from PySide6.QtCore import QObject, QRunnable, Signal

from ai_reels_factory.engines.variant_export import render_selected_variants
from ai_reels_factory.subtitles import SubtitleBlock, SubtitleSettings, TranscriptWord
from ai_reels_factory.variants import SegmentVariants


class VariantExportSignals(QObject):
    succeeded = Signal(list)
    failed = Signal(str)
    finished = Signal()


class VariantExportTask(QRunnable):
    def __init__(
        self,
        *,
        source_path: str,
        output_directory: str,
        segment_id: str,
        segment_start: float,
        segment_end: float,
        variants: SegmentVariants,
        words: list[TranscriptWord],
        subtitle_blocks: list[SubtitleBlock],
        has_audio: bool,
        subtitle_settings: SubtitleSettings | None = None,
    ) -> None:
        super().__init__()
        self.args = {
            "source_path": source_path,
            "output_directory": output_directory,
            "segment_id": segment_id,
            "segment_start": segment_start,
            "segment_end": segment_end,
            "variants": variants,
            "words": words,
            "subtitle_blocks": subtitle_blocks,
            "has_audio": has_audio,
            "subtitle_settings": subtitle_settings or SubtitleSettings(),
        }
        self.signals = VariantExportSignals()

    def run(self) -> None:
        try:
            outputs = render_selected_variants(**self.args)
            self.signals.succeeded.emit([str(path) for path in outputs])
        except Exception as exc:
            self.signals.failed.emit(str(exc))
        finally:
            self.signals.finished.emit()
