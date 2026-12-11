from pathlib import Path

import pytest

from ai_reels_factory.engines.speech import (
    LocalSpeechRecognizer,
    REQUIRED_MODEL_FILES,
    SpeechRecognitionError,
    Transcript,
    TranscriptSegment,
    extract_audio,
    validate_model_bundle,
)


def test_transcript_text_joins_non_empty_segments():
    transcript = Transcript(
        language="ru",
        language_probability=0.99,
        segments=(
            TranscriptSegment(0.0, 1.0, "Привет."),
            TranscriptSegment(1.0, 2.0, ""),
            TranscriptSegment(2.0, 3.0, "Как дела?"),
        ),
    )
    assert transcript.text == "Привет. Как дела?"


def test_missing_video_is_reported(tmp_path: Path):
    with pytest.raises(SpeechRecognitionError, match="не найден"):
        extract_audio(tmp_path / "missing.mov", tmp_path / "audio.wav")


def test_missing_local_model_is_reported(tmp_path: Path):
    recognizer = LocalSpeechRecognizer(tmp_path / "missing-model")
    with pytest.raises(SpeechRecognitionError, match="модель Whisper не найдена"):
        recognizer._load_model()


def test_incomplete_model_bundle_lists_missing_files(tmp_path: Path):
    model_dir = tmp_path / "model"
    model_dir.mkdir()
    (model_dir / "model.bin").write_bytes(b"placeholder")
    with pytest.raises(SpeechRecognitionError, match="config.json"):
        validate_model_bundle(model_dir)


def test_complete_model_bundle_is_accepted(tmp_path: Path):
    model_dir = tmp_path / "model"
    model_dir.mkdir()
    for name in REQUIRED_MODEL_FILES:
        (model_dir / name).write_text("{}", encoding="utf-8")
    assert validate_model_bundle(model_dir) == model_dir



def test_whisper_model_can_be_unloaded_before_qwen_starts(tmp_path: Path):
    recognizer = LocalSpeechRecognizer(tmp_path / "model")
    recognizer._model = object()

    recognizer.unload_model()

    assert recognizer._model is None



def test_audio_extraction_uses_bundled_ffmpeg_locator(tmp_path: Path, monkeypatch):
    import subprocess

    import ai_reels_factory.engines.speech as speech_module

    source = tmp_path / "source.mp4"
    source.write_bytes(b"video")
    target_holder = {}

    def fake_run(command, **_kwargs):
        target = Path(command[-1])
        target.write_bytes(b"wav")
        target_holder["command"] = command
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    monkeypatch.setattr(
        speech_module, "find_ffmpeg_tool", lambda tool: "C:/app/ffmpeg/bin/ffmpeg.exe"
    )
    monkeypatch.setattr(speech_module.subprocess, "run", fake_run)

    output = speech_module.extract_audio(source, tmp_path / "audio.wav")

    assert output.is_file()
    assert target_holder["command"][0] == "C:/app/ffmpeg/bin/ffmpeg.exe"
    assert "-ar" in target_holder["command"]


def test_audio_extraction_reports_missing_bundled_ffmpeg(tmp_path: Path, monkeypatch):
    import ai_reels_factory.engines.speech as speech_module
    from ai_reels_factory.engines.media import MediaProbeError

    source = tmp_path / "source.mp4"
    source.write_bytes(b"video")

    def missing(_tool):
        raise MediaProbeError("Не найден ffmpeg")

    monkeypatch.setattr(speech_module, "find_ffmpeg_tool", missing)

    with pytest.raises(SpeechRecognitionError, match="Не найден ffmpeg"):
        speech_module.extract_audio(source, tmp_path / "audio.wav")



def test_transcript_word_timestamps_round_trip() -> None:
    from ai_reels_factory.subtitles import TranscriptWord

    transcript = Transcript(
        language="ru",
        language_probability=0.99,
        segments=(
            TranscriptSegment(
                0.0,
                1.5,
                "Привет мир",
                (
                    TranscriptWord("Привет", 0.0, 0.7),
                    TranscriptWord("мир", 0.8, 1.5),
                ),
            ),
        ),
    )

    restored = Transcript.from_dict(transcript.to_dict())

    assert restored == transcript
    assert [word.text for word in restored.segments[0].words] == ["Привет", "мир"]
