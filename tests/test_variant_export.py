from pathlib import Path

import pytest

from ai_reels_factory.engines.render import (
    TimeRange, build_ffmpeg_render_command,
)
from ai_reels_factory.engines.variant_export import (
    render_selected_variants, transcript_words_for_export,
    variants_require_speech_timing,
)
from ai_reels_factory.engines.speech import Transcript, TranscriptSegment
from ai_reels_factory.subtitles import SubtitleBlock, SubtitleSettings, SubtitleStyle, TranscriptWord
from ai_reels_factory.variants import SegmentVariants, VariantKind


def test_ffmpeg_command_applies_ass_after_concat(tmp_path: Path) -> None:
    source = tmp_path / "source.mp4"
    source.write_bytes(b"source")
    ass = tmp_path / "captions.ass"
    ass.write_text("[Events]", encoding="utf-8")
    command = build_ffmpeg_render_command(
        "ffmpeg.exe", source, tmp_path / "out.mp4",
        [TimeRange(0, 2), TimeRange(4, 6)], subtitle_path=ass,
    )
    graph = command[command.index("-filter_complex") + 1]
    assert "concat=n=2:v=1:a=1[joinedv][outa]" in graph
    assert "subtitles=filename=" in graph
    assert "[joinedv]" in graph and "[outv]" in graph
    assert command[command.index("-map") + 1] == "[outv]"


def test_ffmpeg_command_keeps_audio_map_when_video_has_subtitles(tmp_path: Path) -> None:
    source = tmp_path / "source.mp4"
    source.write_bytes(b"source")
    ass = tmp_path / "captions.ass"
    ass.write_text("[Events]", encoding="utf-8")
    command = build_ffmpeg_render_command(
        "ffmpeg.exe", source, tmp_path / "out.mp4",
        [TimeRange(0, 2)], subtitle_path=ass,
    )
    assert "[outa]" in command
    assert "-c:a" in command


def test_only_pause_shortening_variants_require_transcript_words() -> None:
    variants = SegmentVariants(segment_id="segment-1")
    original = variants.add_revision(
        VariantKind.ORIGINAL, "2026-12-11T12:00:00+00:00"
    )
    variants.select_for_export([original.id])
    assert not variants_require_speech_timing(variants)

    shortened = variants.add_revision(
        VariantKind.SHORTENED, "2026-12-11T12:01:00+00:00"
    )
    variants.select_for_export([shortened.id])
    assert variants_require_speech_timing(variants)

    captions = variants.add_revision(
        VariantKind.ORIGINAL_SUBTITLES,
        "2026-12-11T12:02:00+00:00",
        subtitle_block_ids=("caption-1",),
    )
    variants.select_for_export([captions.id])
    assert not variants_require_speech_timing(variants)


def test_export_requires_explicit_selection() -> None:
    variants = SegmentVariants(segment_id="segment-1")
    with pytest.raises(ValueError, match="отметьте"):
        render_selected_variants(
            "missing.mp4", ".", "segment-1", 0, 5, variants, [], []
        )


def test_export_rejects_variants_from_another_segment() -> None:
    variants = SegmentVariants(segment_id="other")
    with pytest.raises(ValueError, match="другому фрагменту"):
        render_selected_variants(
            "missing.mp4", ".", "segment-1", 0, 5, variants, [], []
        )


def test_export_word_fallback_uses_segment_timestamps_when_word_times_missing() -> None:
    transcript = Transcript(
        language="ru", language_probability=1.0,
        segments=(TranscriptSegment(1.25, 2.75, "Фраза без таймингов слов"),),
    )
    words = transcript_words_for_export(transcript)
    assert len(words) == 1
    assert words[0].text == "Фраза без таймингов слов"
    assert words[0].start == 1.25
    assert words[0].end == 2.75


def test_export_word_fallback_preserves_real_word_timestamps() -> None:
    timed = TranscriptWord(text="Привет", start=0.2, end=0.8)
    transcript = Transcript(
        language="ru", language_probability=1.0,
        segments=(TranscriptSegment(0.0, 1.0, "Привет", (timed,)),),
    )
    assert transcript_words_for_export(transcript) == [timed]


def test_export_worker_uses_selected_subtitle_style() -> None:
    from ai_reels_factory.variant_export_worker import VariantExportTask

    settings = SubtitleSettings(style=SubtitleStyle.WHITE_SHADOW)
    task = VariantExportTask(
        source_path="source.mp4",
        output_directory="exports",
        segment_id="segment-1",
        segment_start=0,
        segment_end=5,
        variants=SegmentVariants(segment_id="segment-1"),
        words=[],
        subtitle_blocks=[],
        has_audio=True,
        subtitle_settings=settings,
    )
    assert task.args["subtitle_settings"] is settings



def test_export_renders_only_checked_revision_and_cleans_ass_sidecar(
    tmp_path: Path, monkeypatch
) -> None:
    import ai_reels_factory.engines.variant_export as export_module

    variants = SegmentVariants(segment_id="segment-1")
    variants.add_revision(VariantKind.ORIGINAL, "2026-12-11T12:00:00+00:00")
    selected = variants.add_revision(
        VariantKind.ORIGINAL_SUBTITLES,
        "2026-12-11T12:01:00+00:00",
        subtitle_block_ids=("caption-1",),
    )
    variants.select_for_export([selected.id])
    captions = [
        SubtitleBlock(
            id="caption-1",
            words=[TranscriptWord(text="Привет", start=1, end=2)],
            start=1,
            end=2,
        )
    ]
    rendered = []

    def fake_render(source, destination, ranges, **kwargs):
        sidecar = kwargs["subtitle_path"]
        assert sidecar is not None and Path(sidecar).is_file()
        rendered.append(Path(destination).name)
        Path(destination).write_bytes(b"mp4")
        return Path(destination)

    monkeypatch.setattr(export_module, "render_video", fake_render)
    outputs = export_module.render_selected_variants(
        source_path=tmp_path / "source.mp4",
        output_directory=tmp_path / "exports",
        segment_id="segment-1",
        segment_start=0,
        segment_end=5,
        variants=variants,
        words=[],
        subtitle_blocks=captions,
    )

    assert len(outputs) == 1
    assert outputs[0].name == "segment-1_original_subtitles_r1.mp4"
    assert rendered == [outputs[0].name]
    assert outputs[0].read_bytes() == b"mp4"
    assert list((tmp_path / "exports").glob("*.ass")) == []
    assert list((tmp_path / "exports").glob(".*.ass")) == []


def test_export_cleans_ass_sidecar_when_ffmpeg_render_fails(
    tmp_path: Path, monkeypatch
) -> None:
    import ai_reels_factory.engines.variant_export as export_module
    from ai_reels_factory.engines.render import RenderError

    variants = SegmentVariants(segment_id="segment-1")
    revision = variants.add_revision(
        VariantKind.ORIGINAL_SUBTITLES,
        "2026-12-11T12:00:00+00:00",
        subtitle_block_ids=("caption-1",),
    )
    variants.select_for_export([revision.id])
    captions = [
        SubtitleBlock(
            id="caption-1",
            words=[TranscriptWord(text="Привет", start=1, end=2)],
            start=1,
            end=2,
        )
    ]

    def fail_render(_source, _destination, _ranges, **kwargs):
        assert Path(kwargs["subtitle_path"]).is_file()
        raise RenderError("ffmpeg failed")

    monkeypatch.setattr(export_module, "render_video", fail_render)
    with pytest.raises(RenderError, match="ffmpeg failed"):
        export_module.render_selected_variants(
            source_path=tmp_path / "source.mp4",
            output_directory=tmp_path / "exports",
            segment_id="segment-1",
            segment_start=0,
            segment_end=5,
            variants=variants,
            words=[],
            subtitle_blocks=captions,
        )

    assert list((tmp_path / "exports").glob("*.ass")) == []
    assert list((tmp_path / "exports").glob(".*.ass")) == []


def test_original_variant_exports_without_transcript_words_or_subtitles(
    tmp_path: Path, monkeypatch
) -> None:
    import ai_reels_factory.engines.variant_export as export_module

    variants = SegmentVariants(segment_id="segment-1")
    original = variants.add_revision(
        VariantKind.ORIGINAL, "2026-12-11T12:00:00+00:00"
    )
    variants.select_for_export([original.id])
    captured = {}

    def fake_render(source, destination, ranges, **kwargs):
        captured["ranges"] = ranges
        captured["subtitle_path"] = kwargs["subtitle_path"]
        Path(destination).write_bytes(b"mp4")
        return Path(destination)

    monkeypatch.setattr(export_module, "render_video", fake_render)
    outputs = export_module.render_selected_variants(
        source_path=tmp_path / "source.mp4",
        output_directory=tmp_path / "exports",
        segment_id="segment-1",
        segment_start=2.0,
        segment_end=9.5,
        variants=variants,
        words=[],
        subtitle_blocks=[],
    )

    assert len(outputs) == 1
    assert captured["ranges"] == [TimeRange(2.0, 9.5)]
    assert captured["subtitle_path"] is None
    assert outputs[0].read_bytes() == b"mp4"

