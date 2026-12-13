import json
import threading

import pytest

from ai_clip_factory.semantic import AnalysisSettings, QwenSemanticEngine, SemanticError
from ai_clip_factory.speech import TranscriptSegment


class SequenceLLM:
    def __init__(self, responses):
        self.responses = iter(responses)
        self.calls = 0

    def create_chat_completion(self, **kwargs):
        self.calls += 1
        return {"choices": [{"message": {"content": next(self.responses)}}]}


def test_parse_extracts_json_array_from_markdown_and_prose():
    assert QwenSemanticEngine._parse('Вот результат:\n```json\n[]\n```') == []


def test_parse_ignores_brackets_before_valid_array():
    result = QwenSemanticEngine._parse('Пояснение [не JSON]. Результат: [{"title":"ok"}]')
    assert result == [{"title": "ok"}]


def test_analysis_retries_once_when_qwen_does_not_return_json(tmp_path, monkeypatch):
    llm = SequenceLLM(["Не могу вернуть JSON.", "```json\n[]\n```"])
    monkeypatch.setattr(QwenSemanticEngine, "load", lambda self: llm)
    checkpoint = tmp_path / "analysis_checkpoint.json"
    engine = QwenSemanticEngine(tmp_path / "model.gguf")

    result = engine.analyze(
        [TranscriptSegment(start=0, end=5, text="Короткая расшифровка.", words=[])],
        AnalysisSettings(),
        threading.Event(),
        checkpoint_path=checkpoint,
    )

    assert result == []
    assert llm.calls == 2
    assert checkpoint.is_file()
    report = json.loads((tmp_path / "qwen_analysis_report.json").read_text(encoding="utf-8"))
    assert report["candidate_count"] == 0
    assert report["chunks"][0]["parsed_candidates"] == 0
    raw_response = (tmp_path / "qwen_last_raw_response.txt").read_text(encoding="utf-8")
    assert "[]" in raw_response
    assert "```json" in raw_response


def test_analysis_saves_raw_response_if_retry_also_fails(tmp_path, monkeypatch):
    llm = SequenceLLM(["нет массива", "всё ещё нет массива"])
    monkeypatch.setattr(QwenSemanticEngine, "load", lambda self: llm)
    checkpoint = tmp_path / "analysis_checkpoint.json"
    engine = QwenSemanticEngine(tmp_path / "model.gguf")

    with pytest.raises(SemanticError, match="qwen_last_raw_response.txt"):
        engine.analyze(
            [TranscriptSegment(start=0, end=5, text="Короткая расшифровка.", words=[])],
            AnalysisSettings(),
            threading.Event(),
            checkpoint_path=checkpoint,
        )

    diagnostic = tmp_path / "qwen_last_raw_response.txt"
    assert diagnostic.read_text(encoding="utf-8") == "всё ещё нет массива"
    assert llm.calls == 2



def test_streamed_generation_reports_progress():
    class StreamingLLM:
        def create_chat_completion(self, **kwargs):
            assert kwargs["stream"] is True
            return (
                {"choices": [{"delta": {"content": str(index)}}]}
                for index in range(40)
            )

    updates = []
    content = QwenSemanticEngine._generate_content(
        StreamingLLM(), [], 0.0, updates.append, "часть 1 из 1"
    )

    assert content == "".join(str(index) for index in range(40))
    assert updates == ["Qwen: часть 1 из 1 — получено 32 токенов"]
