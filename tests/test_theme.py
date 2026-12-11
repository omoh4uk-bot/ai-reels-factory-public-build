from ai_reels_factory.theme import ACCENT, BACKGROUND, DARK_STYLESHEET


def test_dark_theme_uses_required_palette():
    assert BACKGROUND.startswith("#")
    assert ACCENT.startswith("#")
    assert "QMainWindow" in DARK_STYLESHEET
    assert ACCENT in DARK_STYLESHEET
