"""Smoke checks for the Qt Multimedia player dependency."""

def test_qt_multimedia_player_modules_are_available():
    from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
    from PySide6.QtMultimediaWidgets import QVideoWidget

    assert QMediaPlayer is not None
    assert QAudioOutput is not None
    assert QVideoWidget is not None
