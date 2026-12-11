import json

import pytest

from ai_reels_factory.engines.semantic_analysis import (
    AnalysisSettings,
    SemanticAnalysisError,
    analyze_transcript,
    build_analysis_prompt,
    build_transcript_chunks,
)
from ai_reels_factory.engines.speech import Transcript, TranscriptSegment


def make_transcript(count: int = 12) -> Transcript:
    return Transcript(
        language="ru",
        language_probability=0.99,
        segments=tuple(
            TranscriptSegment(
                start=float(index * 5),
                end=float(index * 5 + 4),
                text=("Это достаточно длинная тестовая фраза для проверки смыслового анализа. " * 2),
            )
            for index in range(count)
        ),
    )


def test_transcript_is_split_into_overlapping_timestamped_chunks() -> None:
    transcript = make_transcript(30)

    chunks = build_transcript_chunks(
        transcript, max_characters=1000, overlap_characters=250
    )

    assert len(chunks) > 1
    assert chunks[0].start_seconds == 0
    assert chunks[-1].end_seconds == transcript.segments[-1].end
    assert any(
        set(first.segments).intersection(second.segments)
        for first, second in zip(chunks, chunks[1:])
    )


def test_analysis_prompt_keeps_fixed_rules_separate_from_user_instruction() -> None:
    transcript = make_transcript(2)
    chunk = build_transcript_chunks(transcript)[0]

    prompt = build_analysis_prompt(
        chunk,
        AnalysisSettings(user_instruction="Ищи советы для начинающих."),
    )

    assert "Ищи советы для начинающих." in prompt
    assert "Не добавляй слова" in prompt
    assert "глобальные секунды" in prompt
    assert '"candidates"' in prompt


def test_analysis_returns_semantic_candidates_and_progress() -> None:
    transcript = make_transcript(12)
    calls = []
    progress = []

    def runner(prompt: str) -> str:
        calls.append(prompt)
        if "Порция 1;" not in prompt:
            return '{"candidates":[]}'
        return json.dumps(
            {
                "candidates": [
                    {
                        "title": "Практический совет",
                        "start_seconds": 1,
                        "end_seconds": 10,
                        "explanation": "Есть законченная полезная рекомендация.",
                        "recommended": True,
                        "contains_profanity": False,
                    }
                ]
            },
            ensure_ascii=False,
        )

    result = analyze_transcript(
        transcript,
        runner,
        source_duration_seconds=75,
        settings=AnalysisSettings(chunk_characters=1000, overlap_characters=200),
        progress=lambda done, total: progress.append((done, total)),
    )

    assert len(calls) > 1
    assert len(result.segments) == 1
    candidate = result.segments[0]
    assert candidate.title == "Практический совет"
    assert candidate.explanation == "Есть законченная полезная рекомендация."
    assert candidate.recommended is True
    assert candidate.origin == "semantic"
    assert result.source_duration_seconds == 75
    assert progress[-1] == (len(calls), len(calls))


def test_profanity_policy_keeps_candidate_but_removes_recommendation() -> None:
    transcript = make_transcript(4)

    def runner(prompt: str) -> str:
        if "общий этап сравнения" in prompt:
            return '{"order":[0]}'
        return json.dumps(
            {
                "candidates": [
                    {
                        "title": "История",
                        "start_seconds": 5,
                        "end_seconds": 15,
                        "explanation": "История содержит яркую мысль.",
                        "recommended": True,
                        "contains_profanity": True,
                    }
                ]
            }
        )

    result = analyze_transcript(
        transcript,
        runner,
        settings=AnalysisSettings(profanity_policy="do_not_recommend"),
    )

    assert len(result.segments) == 1
    assert result.segments[0].recommended is False


def test_candidate_outside_preferred_duration_is_kept_with_warning() -> None:
    transcript = make_transcript(30)

    def runner(prompt: str) -> str:
        return json.dumps(
            {
                "candidates": [
                    {
                        "title": "Длинная законченная мысль",
                        "start_seconds": 5,
                        "end_seconds": 130,
                        "explanation": "Мысль не следует обрезать только ради длительности.",
                        "recommended": True,
                        "contains_profanity": False,
                    }
                ]
            }
        )

    result = analyze_transcript(transcript, runner)

    assert len(result.segments) == 1
    assert result.segments[0].duration_warning is True


def test_model_candidate_with_timestamps_outside_chunk_is_rejected() -> None:
    transcript = make_transcript(3)

    def runner(prompt: str) -> str:
        return json.dumps(
            {
                "candidates": [
                    {
                        "title": "Неверный таймкод",
                        "start_seconds": -10,
                        "end_seconds": 5,
                        "explanation": "Проверка.",
                    }
                ]
            }
        )

    with pytest.raises(SemanticAnalysisError, match="вне анализируемой порции"):
        analyze_transcript(transcript, runner)


def test_invalid_model_json_is_reported_as_semantic_error() -> None:
    transcript = make_transcript(3)

    with pytest.raises(SemanticAnalysisError, match="JSON"):
        analyze_transcript(transcript, lambda prompt: "не JSON")


def test_analysis_rejects_source_duration_shorter_than_transcript() -> None:
    transcript = make_transcript(3)

    with pytest.raises(ValueError, match="меньше последней отметки"):
        analyze_transcript(transcript, lambda prompt: '{"candidates":[]}', source_duration_seconds=1)


def test_result_count_limits_final_candidate_list() -> None:
    transcript = make_transcript(12)

    def runner(prompt: str) -> str:
        if "общий этап сравнения" in prompt:
            return '{"order":[0,1,2,3]}'
        range_text = prompt.split("диапазон транскрипта ", 1)[1].split(" сек.", 1)[0]
        chunk_start, chunk_end = map(float, range_text.split("–"))
        return json.dumps(
            {
                "candidates": [
                    {
                        "title": f"Кандидат {start}",
                        "start_seconds": start,
                        "end_seconds": start + 8,
                        "explanation": "Самостоятельная мысль с рекомендацией.",
                        "recommended": True,
                        "contains_profanity": False,
                    }
                    for start in (2, 17, 32, 47)
                    if start >= chunk_start and start + 8 <= chunk_end
                ]
            }
        )

    result = analyze_transcript(
        transcript,
        runner,
        settings=AnalysisSettings(result_count="10"),
    )

    assert len(result.segments) <= 10



def test_candidates_are_compared_globally_after_chunk_analysis() -> None:
    transcript = make_transcript(12)

    def runner(prompt: str) -> str:
        if "общий этап сравнения" in prompt:
            return '{"order":[2,0,1]}'
        return json.dumps(
            {
                "candidates": [
                    {
                        "title": f"Фрагмент {start}",
                        "start_seconds": start,
                        "end_seconds": start + 8,
                        "explanation": "Самостоятельная законченная мысль.",
                        "recommended": True,
                        "contains_profanity": False,
                    }
                    for start in (2, 17, 32)
                ]
            }
        )

    result = analyze_transcript(transcript, runner)

    assert [item.title for item in result.segments] == [
        "Фрагмент 32",
        "Фрагмент 2",
        "Фрагмент 17",
    ]
