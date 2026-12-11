from ai_reels_factory.subtitles import (
    SubtitleBlock,
    SubtitleSettings,
    SubtitleStyle,
    TranscriptWord,
)


def make_block() -> SubtitleBlock:
    return SubtitleBlock(
        id="block-1",
        words=[
            TranscriptWord("Привет", 1.0, 1.4),
            TranscriptWord("мир", 1.4, 1.8),
        ],
    )


def test_word_edit_keeps_original_recognition_text() -> None:
    word = TranscriptWord("превет", 0.2, 0.6)
    word.edit("Привет")
    assert word.text == "превет"
    assert word.display_text == "Привет"


def test_block_exposes_original_and_edited_text() -> None:
    block = make_block()
    block.edit_word(1, "всем")
    assert block.original_text == "Привет мир"
    assert block.edited_text == "Привет всем"


def test_display_uppercase_does_not_change_transcript() -> None:
    block = make_block()
    settings = SubtitleSettings()
    assert settings.display_text(block) == "ПРИВЕТ МИР"
    assert block.original_text == "Привет мир"


def test_display_can_preserve_case() -> None:
    assert SubtitleSettings(uppercase_display=False).display_text(make_block()) == "Привет мир"


def test_default_style_and_safe_zone_match_specification() -> None:
    settings = SubtitleSettings()
    assert settings.style is SubtitleStyle.SOFT_YELLOW_OUTLINE
    assert settings.font_family == "Oswald"
    assert settings.max_lines == 2
    assert (settings.safe_top, settings.safe_bottom, settings.safe_side) == (0.14, 0.23, 0.06)


def test_invalid_word_timing_is_rejected() -> None:
    import pytest
    with pytest.raises(ValueError):
        TranscriptWord("слово", 1.0, 1.0)


def test_empty_word_edit_is_rejected() -> None:
    import pytest
    word = TranscriptWord("слово", 0.0, 0.5)
    with pytest.raises(ValueError):
        word.edit("  ")


def test_block_round_trip_preserves_word_timings_and_edits() -> None:
    block = make_block()
    block.edit_word(0, "Здравствуйте")
    restored = SubtitleBlock.from_dict(block.to_dict())
    assert restored.original_text == "Привет мир"
    assert restored.edited_text == "Здравствуйте мир"
    assert restored.words[0].start == 1.0
    assert restored.words[0].end == 1.4


def test_settings_round_trip() -> None:
    settings = SubtitleSettings(style=SubtitleStyle.WHITE_SHADOW, font_family="Roboto Condensed")
    restored = SubtitleSettings.from_dict(settings.to_dict())
    assert restored == settings


def test_only_two_lines_are_allowed() -> None:
    import pytest
    with pytest.raises(ValueError):
        SubtitleSettings(max_lines=3)


def test_invalid_safe_zone_is_rejected() -> None:
    import pytest
    with pytest.raises(ValueError):
        SubtitleSettings(safe_top=0.8, safe_bottom=0.3)



def test_non_finite_word_timing_is_rejected() -> None:
    import math
    import pytest

    for start, end in ((math.nan, 1.0), (0.0, math.inf), (-math.inf, 1.0)):
        with pytest.raises(ValueError):
            TranscriptWord("слово", start, end)


def test_non_finite_safe_zone_is_rejected() -> None:
    import math
    import pytest

    with pytest.raises(ValueError):
        SubtitleSettings(safe_top=math.nan)
