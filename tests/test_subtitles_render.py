from ai_reels_factory.engines.render import TimeRange
from ai_reels_factory.engines.subtitles_render import build_variant_ass
from ai_reels_factory.subtitles import SubtitleBlock, SubtitleSettings, SubtitleStyle, TranscriptWord
from ai_reels_factory.variants import SegmentVariants, VariantKind


def block(block_id: str, start: float, end: float, text: str) -> SubtitleBlock:
    return SubtitleBlock(
        id=block_id,
        words=[TranscriptWord(text=text, start=start, end=end)],
        start=start,
        end=end,
    )


def revision(kind: VariantKind, *, hook: str | None = None, ids=()):
    variants = SegmentVariants(segment_id="segment-1")
    return variants.add_revision(
        kind, "2026-12-11T12:00:00+00:00",
        hook_text=hook, subtitle_block_ids=tuple(ids),
    )


def test_ass_subtitles_follow_timeline_after_pause_cut() -> None:
    item = revision(VariantKind.SHORTENED_SUBTITLES, ids=("a", "b"))
    document = build_variant_ass(
        item,
        [block("a", 1, 2, "Первое"), block("b", 7, 8, "Второе")],
        [TimeRange(0, 3), TimeRange(6, 10)],
    )
    assert "0:00:01.00,0:00:02.00,Subtitle" in document
    assert "0:00:04.00,0:00:05.00,Subtitle" in document
    assert "Первое" in document and "Второе" in document


def test_ass_ignores_blocks_not_selected_for_revision() -> None:
    item = revision(VariantKind.ORIGINAL_SUBTITLES, ids=("chosen",))
    document = build_variant_ass(
        item,
        [block("chosen", 1, 2, "Нужно"), block("other", 2, 3, "Лишнее")],
        [TimeRange(0, 5)],
    )
    assert "Нужно" in document
    assert "Лишнее" not in document


def test_hook_is_rendered_at_start_and_user_text_is_sanitized() -> None:
    item = revision(
        VariantKind.ORIGINAL_SUBTITLES_HOOK,
        hook="Привет {\\an7}\\NМир",
        ids=("a",),
    )
    document = build_variant_ass(
        item, [block("a", 1, 2, "Текст")], [TimeRange(0, 5)]
    )
    assert "Dialogue: 1,0:00:00.00,0:00:02.50,Hook" in document
    assert "{\\an7}" not in document
    assert "Привет (／an7)／NМир" in document


def test_subtitle_style_settings_control_font_and_uppercase() -> None:
    item = revision(VariantKind.ORIGINAL_SUBTITLES, ids=("a",))
    document = build_variant_ass(
        item,
        [block("a", 1, 2, "hello")],
        [TimeRange(0, 5)],
        SubtitleSettings(style=SubtitleStyle.WHITE_OUTLINE, font_family="Arial", uppercase_display=False),
    )
    assert "Style: Subtitle,Arial" in document
    assert ",hello\\n" in document



def test_long_subtitle_text_is_wrapped_to_at_most_two_lines() -> None:
    item = revision(VariantKind.ORIGINAL_SUBTITLES, ids=("a",))
    text = "ОДНО ДЛИННОЕ ПРЕДЛОЖЕНИЕ ДОЛЖНО ОСТАТЬСЯ ЧИТАЕМЫМ И НЕ ПРЕВЫШАТЬ ДВЕ СТРОКИ"
    document = build_variant_ass(
        item, [block("a", 1, 3, text)], [TimeRange(0, 5)]
    )
    event = next(line for line in document.splitlines() if ",Subtitle,," in line)
    rendered = event.rsplit(",,", 1)[-1]
    assert rendered.count(r"\N") == 1
    assert "ДВЕ СТРОКИ" in rendered
    assert "ПРЕВЫШАТЬ" in rendered



def test_long_hook_is_wrapped_and_font_name_cannot_inject_ass_lines() -> None:
    item = revision(
        VariantKind.ORIGINAL_SUBTITLES_HOOK,
        hook="ЭТО ОЧЕНЬ ДЛИННЫЙ ЗАГОЛОВОК КОТОРЫЙ ДОЛЖЕН БЫТЬ РАЗБИТ НА ДВЕ СТРОКИ",
        ids=("a",),
    )
    document = build_variant_ass(
        item,
        [block("a", 1, 2, "Текст")],
        [TimeRange(0, 5)],
        SubtitleSettings(font_family="Arial\nStyle: Injected"),
    )
    hook_event = next(line for line in document.splitlines() if ",Hook,," in line)
    hook_text = hook_event.rsplit(",,", 1)[-1]
    assert hook_text.count(r"\N") == 1
    assert "Style: Injected" not in document
    assert "Style: Subtitle,Arial Style: Injected" in document



def test_non_finite_hook_duration_is_rejected() -> None:
    import math
    import pytest

    item = revision(VariantKind.ORIGINAL_SUBTITLES_HOOK, hook="Хук", ids=("a",))
    with pytest.raises(ValueError):
        build_variant_ass(
            item, [block("a", 1, 2, "Текст")], [TimeRange(0, 5)],
            hook_duration_seconds=math.nan,
        )
