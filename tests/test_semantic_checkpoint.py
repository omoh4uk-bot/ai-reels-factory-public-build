import threading

from ai_clip_factory.semantic import AnalysisSettings, QwenSemanticEngine
from ai_clip_factory.speech import TranscriptSegment


class FakeLLM:
    def __init__(self, on_call=None):
        self.calls = 0
        self.on_call = on_call

    def create_chat_completion(self, **kwargs):
        self.calls += 1
        if self.on_call:
            self.on_call()
        return {"choices": [{"message": {"content": "[]"}}]}


def _segments():
    return [
        TranscriptSegment(start=0, end=5, text="а" * 6000, words=[]),
        TranscriptSegment(start=10, end=15, text="б" * 6000, words=[]),
        TranscriptSegment(start=20, end=25, text="в" * 6000, words=[]),
    ]


def test_semantic_analysis_resumes_after_last_saved_chunk(tmp_path, monkeypatch):
    checkpoint = tmp_path / "analysis_checkpoint.json"
    cancel = threading.Event()
    first_llm = FakeLLM(on_call=cancel.set)
    monkeypatch.setattr(QwenSemanticEngine, "load", lambda self: first_llm)

    first_engine = QwenSemanticEngine(tmp_path / "model.gguf")
    first_engine.analyze(_segments(), AnalysisSettings(), cancel, checkpoint_path=checkpoint)

    assert first_llm.calls == 1
    assert checkpoint.is_file()

    second_llm = FakeLLM()
    monkeypatch.setattr(QwenSemanticEngine, "load", lambda self: second_llm)
    second_engine = QwenSemanticEngine(tmp_path / "model.gguf")
    result = second_engine.analyze(
        _segments(), AnalysisSettings(), threading.Event(), checkpoint_path=checkpoint
    )

    assert second_llm.calls == 1
    assert result == []
    assert checkpoint.is_file()\n    import json\n    assert json.loads(checkpoint.read_text(encoding="utf-8"))["completed_chunks"] == 2


def test_semantic_checkpoint_is_invalidated_when_settings_change(tmp_path, monkeypatch):
    checkpoint = tmp_path / "analysis_checkpoint.json"
    cancel = threading.Event()
    first_llm = FakeLLM(on_call=cancel.set)
    monkeypatch.setattr(QwenSemanticEngine, "load", lambda self: first_llm)
    QwenSemanticEngine(tmp_path / "model.gguf").analyze(
        _segments(), AnalysisSettings(), cancel, checkpoint_path=checkpoint
    )
    assert checkpoint.is_file()

    second_llm = FakeLLM()
    monkeypatch.setattr(QwenSemanticEngine, "load", lambda self: second_llm)
    QwenSemanticEngine(tmp_path / "model.gguf").analyze(
        _segments(), AnalysisSettings(strictness="strict"), threading.Event(),
        checkpoint_path=checkpoint
    )

    assert second_llm.calls == 2
    import json\n    saved = json.loads(checkpoint.read_text(encoding="utf-8"))\n    assert saved["completed_chunks"] == saved["chunk_count"]
