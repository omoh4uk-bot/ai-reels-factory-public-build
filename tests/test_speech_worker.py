from ai_reels_factory.engines.speech import Transcript, TranscriptSegment
from ai_reels_factory.speech_worker import SpeechRecognitionTask


class FakeRecognizer:
    instances = []

    def __init__(self, *_args, **_kwargs):
        self.unload_calls = 0
        self.instances.append(self)

    def transcribe(self, _video_path, *, language, progress):
        progress(3, "Привет")
        return Transcript(
            language=language,
            language_probability=0.98,
            segments=(TranscriptSegment(0, 3, "Привет"),),
        )

    def unload_model(self):
        self.unload_calls += 1


def test_speech_worker_emits_transcript_and_releases_whisper() -> None:
    task = SpeechRecognitionTask(
        "source.mp4",
        "whisper-base",
        recognizer_factory=FakeRecognizer,
    )
    succeeded = []
    failed = []
    progress = []
    finished = []
    task.signals.succeeded.connect(succeeded.append)
    task.signals.failed.connect(failed.append)
    task.signals.progress.connect(lambda seconds, text: progress.append((seconds, text)))
    task.signals.finished.connect(lambda: finished.append(True))

    task.run()

    assert failed == []
    assert succeeded[0]["language"] == "ru"
    assert succeeded[0]["segments"][0]["text"] == "Привет"
    assert progress == [(3, "Привет")]
    assert finished == [True]
    assert FakeRecognizer.instances[-1].unload_calls == 1


def test_speech_worker_reports_recognition_error() -> None:
    class FailingRecognizer(FakeRecognizer):
        def transcribe(self, *_args, **_kwargs):
            raise RuntimeError("recognition failed")

    task = SpeechRecognitionTask(
        "source.mp4",
        "whisper-base",
        recognizer_factory=FailingRecognizer,
    )
    failed = []
    finished = []
    task.signals.failed.connect(failed.append)
    task.signals.finished.connect(lambda: finished.append(True))

    task.run()

    assert failed == ["recognition failed"]
    assert finished == [True]
    assert FailingRecognizer.instances[-1].unload_calls == 1
