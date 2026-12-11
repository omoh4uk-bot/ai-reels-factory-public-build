"""End-to-end local export of explicitly selected Reels variant revisions."""

from __future__ import annotations

import re
from pathlib import Path
from collections.abc import Iterable

from ai_reels_factory.engines.render import TimeRange, render_video, shorten_pause_ranges
from ai_reels_factory.engines.subtitles_render import write_variant_ass
from ai_reels_factory.subtitles import SubtitleBlock, SubtitleSettings, TranscriptWord
from ai_reels_factory.engines.speech import Transcript
from ai_reels_factory.variants import SPEC_BY_KIND, SegmentVariants, VariantRevision


def variants_require_speech_timing(variants: SegmentVariants) -> bool:
    """Return whether selected variants need transcript words to shorten pauses."""
    return any(
        SPEC_BY_KIND[revision.kind].shortened_pauses
        for revision in variants.selected_for_export()
    )


def transcript_words_for_export(transcript: Transcript) -> list[TranscriptWord]:
    """Flatten timed words, falling back to segment-level timings when needed."""
    result: list[TranscriptWord] = []
    for segment in transcript.segments:
        if segment.words:
            result.extend(segment.words)
        elif segment.text.strip() and segment.end > segment.start:
            result.append(
                TranscriptWord(
                    text=segment.text.strip(), start=segment.start, end=segment.end
                )
            )
    return result


def render_selected_variants(
    source_path: str | Path,
    output_directory: str | Path,
    segment_id: str,
    segment_start: float,
    segment_end: float,
    variants: SegmentVariants,
    words: Iterable[TranscriptWord],
    subtitle_blocks: list[SubtitleBlock],
    *,
    has_audio: bool = True,
    subtitle_settings: SubtitleSettings | None = None,
    crf: int = 20,
    preset: str = "medium",
) -> list[Path]:
    """Render only checked revisions, sequentially, with temporary ASS sidecars."""
    if variants.segment_id != segment_id:
        raise ValueError("Выбранные варианты относятся к другому фрагменту.")
    selected = variants.selected_for_export()
    if not selected:
        raise ValueError("Сначала отметьте хотя бы одну редакцию для экспорта.")
    word_list = list(words)
    output_root = Path(output_directory)
    output_root.mkdir(parents=True, exist_ok=True)
    outputs: list[Path] = []
    safe_segment = re.sub(r"[^A-Za-z0-9_-]+", "_", segment_id).strip("_") or "segment"

    for revision in selected:
        spec = SPEC_BY_KIND[revision.kind]
        ranges = (
            shorten_pause_ranges(segment_start, segment_end, word_list)
            if spec.shortened_pauses
            else [TimeRange(segment_start, segment_end)]
        )
        needs_overlay = spec.subtitles or spec.hook
        ass_path: Path | None = None
        try:
            if needs_overlay:
                ass_path = output_root / (
                    f".{safe_segment}_{revision.kind.value}_r{revision.revision}.ass"
                )
                write_variant_ass(
                    ass_path, revision, subtitle_blocks, ranges, subtitle_settings
                )
            destination = output_root / (
                f"{safe_segment}_{revision.kind.value}_r{revision.revision}.mp4"
            )
            outputs.append(
                render_video(
                    source_path, destination, ranges, has_audio=has_audio,
                    crf=crf, preset=preset, subtitle_path=ass_path,
                )
            )
        finally:
            if ass_path is not None:
                ass_path.unlink(missing_ok=True)
    return outputs
