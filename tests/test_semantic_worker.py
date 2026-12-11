import json

from ai_reels_factory.engines.semantic_analysis import AnalysisSettings
from ai_reels_factory.engines.speech import Transcript, TranscriptSegment
from ai_reels_factory.semantic_worker import SemanticAnalysisTask


class FakeRunner:
    def __init__(self, *_args, **_kwargs):
        self.closed = False

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        self.closed = True

    def __call__(self, prompt: str) -> str:
        if "общий этап сравнения" in prompt:
            return '{"order":[1,0]}'
        return json.dumps(
            {
                "candidates": [
                    {
                        "title": "Первый фрагмент",
                        "start_seconds": 2,
                        "end_seconds": 10,
                        "explanation": "Законченная мысль.",
                        "recommended": True,
                        "contains_profanity": False,
                    },
                    {
                        "title": "Второй фрагмент",
                        "start_seconds": 17,
                        "end_seconds": 25,
                        "explanation": "Ещё одна законченная мысль.",
                        "recommended": True,
                        "contains_profanity": False,
                    },
                ]
            }
        )


def _transcript() -> Transcript:
    return Transcript(
        language="ru",
        language_probability=1.0,
        segments=tuple(
            TranscriptSegment(float(i * 5), float(i * 5 + 4), f"Фраза номер {i}.")
            for i in range(12)
        ),
    )


def test_semantic_worker_emits_collection_progress_and_finishes() -> None:
    task = SemanticAnalysisTask(
        _transcript(),
        executable="llama-server.exe",
        model_path="qwen.gguf",
        source_duration_seconds=60,
        settings=AnalysisSettings(),
        runner_factory=FakeRunner,
    )
    succeeded = []
    failed = []
    progress = []
    finished = []
    task.signals.succeeded.connect(succeeded.append)
    task.signals.failed.connect(failed.append)
    task.signals.progress.connect(lambda done, total: progress.append((done, total)))
    task.signals.finished.connect(lambda: finished.append(True))

    task.run()

    assert failed == []
    assert len(succeeded) == 1
    assert [item["title"] for item in succeeded[0]["segments"]] == [
        "Второй фрагмент",
        "Первый фрагмент",
    ]
    assert progress == [(1, 1)]
    assert finished == [True]


def test_semantic_worker_reports_startup_error_and_still_finishes() -> None:
    class FailingRunner:
        def __init__(self, *_args, **_kwargs):
            pass

        def __enter__(self):
            raise RuntimeError("runtime unavailable")

        def __exit__(self, *_args):
            pass

    task = SemanticAnalysisTask(
        _transcript(),
        executable="missing.exe",
        model_path="missing.gguf",
        source_duration_seconds=60,
        runner_factory=FailingRunner,
    )
    failed = []
    finished = []
    task.signals.failed.connect(failed.append)
    task.signals.finished.connect(lambda: finished.append(True))

    task.run()

    assert failed == ["runtime unavailable"]
    assert finished == [True]
