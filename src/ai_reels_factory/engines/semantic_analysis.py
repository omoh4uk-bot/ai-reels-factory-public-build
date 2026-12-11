"""Chunked local semantic analysis of a complete transcript.

The module is model-agnostic: a local Qwen adapter supplies text for each prompt.
No network access or model download is performed here.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from math import isfinite
from typing import Callable, Literal

from ai_reels_factory.engines.speech import Transcript, TranscriptSegment
from ai_reels_factory.segments import SegmentCandidate, SegmentCollection


class SemanticAnalysisError(RuntimeError):
    """Invalid model output or semantic-analysis configuration."""


@dataclass(frozen=True, slots=True)
class AnalysisSettings:
    user_instruction: str = ""
    result_count: Literal["10", "20", "all"] = "all"
    strictness: Literal["soft", "balanced", "strict"] = "balanced"
    minimum_duration_seconds: float = 15.0
    maximum_duration_seconds: float = 90.0
    profanity_policy: Literal["allow", "do_not_recommend"] = "allow"
    chunk_characters: int = 7000
    overlap_characters: int = 700

    def __post_init__(self) -> None:
        if self.result_count not in {"10", "20", "all"}:
            raise ValueError("Количество результатов: 10, 20 или all.")
        if self.strictness not in {"soft", "balanced", "strict"}:
            raise ValueError("Неизвестная строгость отбора.")
        if self.profanity_policy not in {"allow", "do_not_recommend"}:
            raise ValueError("Неизвестная настройка ненормативной лексики.")
        if not (
            isfinite(self.minimum_duration_seconds)
            and isfinite(self.maximum_duration_seconds)
            and 0 < self.minimum_duration_seconds < self.maximum_duration_seconds
        ):
            raise ValueError("Диапазон длительности должен быть положительным и корректным.")
        if self.chunk_characters < 1000 or not 0 <= self.overlap_characters < self.chunk_characters:
            raise ValueError("Некорректные размеры порции транскрипта.")


@dataclass(frozen=True, slots=True)
class TranscriptChunk:
    index: int
    start_seconds: float
    end_seconds: float
    text: str
    segments: tuple[TranscriptSegment, ...]


@dataclass(frozen=True, slots=True)
class _RawCandidate:
    start: float
    end: float
    title: str
    explanation: str
    recommended: bool
    contains_profanity: bool


def format_transcript_segment(segment: TranscriptSegment) -> str:
    return f"[{segment.start:.2f}–{segment.end:.2f}] {segment.text.strip()}"


def build_transcript_chunks(
    transcript: Transcript, *, max_characters: int = 7000, overlap_characters: int = 700
) -> list[TranscriptChunk]:
    """Split the whole transcript into timestamped portions with context overlap."""
    if max_characters < 1000 or not 0 <= overlap_characters < max_characters:
        raise ValueError("Некорректные размеры порции транскрипта.")
    source = [item for item in transcript.segments if item.text.strip()]
    if not source:
        raise SemanticAnalysisError("Транскрипт пуст: сначала выполните распознавание речи.")

    chunks: list[TranscriptChunk] = []
    cursor = 0
    while cursor < len(source):
        end = cursor
        char_count = 0
        while end < len(source):
            item_size = len(format_transcript_segment(source[end])) + 1
            if end > cursor and char_count + item_size > max_characters:
                break
            char_count += item_size
            end += 1
        selected = tuple(source[cursor:end])
        chunks.append(
            TranscriptChunk(
                index=len(chunks),
                start_seconds=selected[0].start,
                end_seconds=selected[-1].end,
                text="\n".join(format_transcript_segment(item) for item in selected),
                segments=selected,
            )
        )
        if end >= len(source):
            break
        # Move the next cursor back far enough to retain a small textual context.
        next_cursor = end
        overlap = 0
        while next_cursor > cursor + 1 and overlap < overlap_characters:
            next_cursor -= 1
            overlap += len(format_transcript_segment(source[next_cursor])) + 1
        cursor = next_cursor
    return chunks


def build_analysis_prompt(chunk: TranscriptChunk, settings: AnalysisSettings) -> str:
    """Create a constrained Russian prompt; user instruction cannot replace core rules."""
    instruction = settings.user_instruction.strip() or "Дополнительных пожеланий нет."
    return f"""Ты анализируешь часть единого транскрипта длинного вертикального видео.
Найди содержательные мысли, истории, инсайты, советы, яркие, эмоциональные и цепляющие высказывания.
Не пересказывай видео и не создавай фрагменты на основе выдуманных слов.

ОБЯЗАТЕЛЬНЫЕ ПРАВИЛА:
- Анализируй только данный текст. Не добавляй слова, факты или реплики, которых нет в транскрипте.
- Каждый фрагмент должен содержать законченную мысль; не начинай и не заканчивай посреди слова или предложения.
- Таймкоды — глобальные секунды исходного видео, а не время внутри этой порции. Используй временные метки транскрипта.
- Если уместно, оставь примерно по одной секунде контекста у краёв.
- Не делай отдельные фрагменты из одной и той же мысли.
- Верни все подходящие кандидаты этой порции, включая те, которые не являются лучшими.
- Не отбрасывай законченную мысль только ради ограничения длительности. Если она выходит за диапазон, всё равно верни её.
- Разделение спикеров не требуется.

НАСТРОЙКИ ПОЛЬЗОВАТЕЛЯ:
Дополнительная инструкция: {instruction}
Строгость: {settings.strictness}
Предпочтительная длительность: от {settings.minimum_duration_seconds:g} до {settings.maximum_duration_seconds:g} секунд.
Ненормативная лексика: {"разрешена" if settings.profanity_policy == "allow" else "оставлять кандидатов, но не рекомендовать содержащие её"}.

ФОРМАТ ОТВЕТА — только JSON без Markdown:
{{"candidates":[{{"title":"короткое название","start_seconds":12.3,"end_seconds":45.6,"explanation":"почему мысль интересна и закончена","recommended":true,"contains_profanity":false}}]}}
Если кандидатов нет, верни {{"candidates":[]}}.

Порция {chunk.index + 1}; диапазон транскрипта {chunk.start_seconds:.2f}–{chunk.end_seconds:.2f} сек.
ТРАНСКРИПТ:
{chunk.text}
"""


def _decode_json_object(text: str) -> dict:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^\`\`\`(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*\`\`\`$", "", cleaned)
    try:
        value = json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
        if not match:
            raise SemanticAnalysisError("Qwen вернула ответ не в формате JSON.")
        try:
            value = json.loads(match.group(0))
        except json.JSONDecodeError as exc:
            raise SemanticAnalysisError("Не удалось разобрать JSON-ответ Qwen.") from exc
    if not isinstance(value, dict):
        raise SemanticAnalysisError("Ответ Qwen должен быть JSON-объектом.")
    return value


def _extract_json(text: str) -> dict:
    value = _decode_json_object(text)
    if not isinstance(value.get("candidates"), list):
        raise SemanticAnalysisError("В ответе Qwen ожидается массив candidates.")
    return value


def _parse_candidates(response: str, chunk: TranscriptChunk) -> list[_RawCandidate]:
    payload = _extract_json(response)
    parsed: list[_RawCandidate] = []
    for index, item in enumerate(payload["candidates"]):
        if not isinstance(item, dict):
            raise SemanticAnalysisError(f"Кандидат {index + 1}: ожидался JSON-объект.")
        try:
            start = float(item["start_seconds"])
            end = float(item["end_seconds"])
            title = str(item["title"]).strip()
            explanation = str(item["explanation"]).strip()
            recommended = bool(item.get("recommended", False))
            profanity = bool(item.get("contains_profanity", False))
        except (KeyError, TypeError, ValueError) as exc:
            raise SemanticAnalysisError(f"Кандидат {index + 1}: не хватает обязательных полей.") from exc
        if not (isfinite(start) and isfinite(end) and chunk.start_seconds <= start < end <= chunk.end_seconds):
            raise SemanticAnalysisError(f"Кандидат {index + 1}: таймкоды вне анализируемой порции.")
        if not title or not explanation:
            raise SemanticAnalysisError(f"Кандидат {index + 1}: пустое название или объяснение.")
        parsed.append(_RawCandidate(start, end, title, explanation, recommended, profanity))
    return parsed


def _snap_to_transcript(candidate: _RawCandidate, transcript: Transcript) -> tuple[float, float]:
    """Avoid cutting recognized words; add a small context margin when possible."""
    start = max(0.0, candidate.start - 1.0)
    end = candidate.end + 1.0
    segments = transcript.segments
    preceding = [item.start for item in segments if item.start <= start]
    following = [item.end for item in segments if item.end >= end]
    if preceding:
        start = preceding[-1]
    else:
        start = max(0.0, segments[0].start)
    if following:
        end = following[0]
    else:
        end = segments[-1].end
    return start, end


def _overlap_ratio(left: SegmentCandidate, right: SegmentCandidate) -> float:
    intersection = max(0.0, min(left.end_seconds, right.end_seconds) - max(left.start_seconds, right.start_seconds))
    union = max(left.end_seconds, right.end_seconds) - min(left.start_seconds, right.start_seconds)
    return intersection / union if union > 0 else 0.0


def _merge_duplicates(candidates: list[SegmentCandidate]) -> list[SegmentCandidate]:
    """Merge candidates repeated in overlapping chunks, retaining the clearer record."""
    ranked = sorted(
        candidates,
        key=lambda item: (item.recommended, len(item.explanation), item.duration_seconds),
        reverse=True,
    )
    merged: list[SegmentCandidate] = []
    for candidate in ranked:
        duplicate = next((item for item in merged if _overlap_ratio(item, candidate) >= 0.55), None)
        if duplicate is None:
            merged.append(candidate)
        elif len(candidate.explanation) > len(duplicate.explanation):
            duplicate.title = candidate.title
            duplicate.explanation = candidate.explanation
            duplicate.recommended = candidate.recommended
    return sorted(merged, key=lambda item: item.start_seconds)


def _rank_candidates(
    candidates: list[SegmentCandidate], model_runner: ModelRunner, user_instruction: str
) -> list[SegmentCandidate]:
    """Compare candidates from every transcript portion in one global ranking pass."""
    if len(candidates) < 2:
        return candidates
    lines = []
    for index, candidate in enumerate(candidates):
        lines.append(
            f"{index}. {candidate.title} | {candidate.start_seconds:.2f}–"
            f"{candidate.end_seconds:.2f} сек. | {candidate.explanation}"
        )
    prompt = f"""Это общий этап сравнения кандидатов, найденных по всему видео.
Расположи кандидатов от наиболее сильного к менее сильному с учётом:
- содержательности мысли, практической пользы или интересной истории;
- яркости, эмоциональности и цепляющей формулировки;
- законченности мысли и самостоятельности фрагмента.
Не изменяй и не дополняй содержание. Не объединяй разные фрагменты.
Дополнительная инструкция пользователя: {user_instruction.strip() or "нет"}.

Верни только JSON вида {{"order":[2,0,1]}}.
В order укажи все индексы ровно один раз, начиная с лучшего.

КАНДИДАТЫ:
{chr(10).join(lines)}
"""
    try:
        payload = _decode_json_object(model_runner(prompt))
        order = payload.get("order")
        if not isinstance(order, list):
            raise SemanticAnalysisError("В общем ранжировании ожидается массив order.")
        indices = [int(value) for value in order]
        if len(set(indices)) != len(indices) or any(
            index < 0 or index >= len(candidates) for index in indices
        ):
            raise SemanticAnalysisError("Общее ранжирование содержит повторные или неизвестные индексы.")
        indices.extend(index for index in range(len(candidates)) if index not in indices)
        return [candidates[index] for index in indices]
    except Exception as exc:
        if isinstance(exc, SemanticAnalysisError):
            raise
        raise SemanticAnalysisError(f"Не удалось выполнить общее ранжирование кандидатов: {exc}") from exc


ModelRunner = Callable[[str], str]


def analyze_transcript(
    transcript: Transcript,
    model_runner: ModelRunner,
    *,
    settings: AnalysisSettings | None = None,
    source_duration_seconds: float | None = None,
    progress: Callable[[int, int], None] | None = None,
) -> SegmentCollection:
    """Analyze the entire transcript sequentially and return a de-duplicated list."""
    settings = settings or AnalysisSettings()
    chunks = build_transcript_chunks(
        transcript,
        max_characters=settings.chunk_characters,
        overlap_characters=settings.overlap_characters,
    )
    candidates: list[SegmentCandidate] = []
    transcript_end = max(item.end for item in transcript.segments)
    source_duration = transcript_end if source_duration_seconds is None else float(source_duration_seconds)
    if not isfinite(source_duration) or source_duration < transcript_end:
        raise ValueError("Длительность исходного видео меньше последней отметки транскрипта.")
    for index, chunk in enumerate(chunks, start=1):
        try:
            response = model_runner(build_analysis_prompt(chunk, settings))
        except Exception as exc:
            raise SemanticAnalysisError(f"Ошибка локальной модели при анализе порции {index}: {exc}") from exc
        for raw in _parse_candidates(response, chunk):
            start, end = _snap_to_transcript(raw, transcript)
            if start >= end:
                continue
            outside = not (
                settings.minimum_duration_seconds <= end - start <= settings.maximum_duration_seconds
            )
            recommended = raw.recommended and not (
                settings.profanity_policy == "do_not_recommend" and raw.contains_profanity
            )
            candidates.append(
                SegmentCandidate(
                    source_duration_seconds=source_duration,
                    suggested_start_seconds=start,
                    suggested_end_seconds=end,
                    title=raw.title,
                    origin="semantic",
                    recommended=recommended,
                    explanation=raw.explanation,
                    duration_warning=outside,
                )
            )
        if progress:
            progress(index, len(chunks))

    candidates = _merge_duplicates(candidates)
    candidates = _rank_candidates(candidates, model_runner, settings.user_instruction)
    if settings.result_count != "all":
        candidates = candidates[: int(settings.result_count)]
    else:
        # Keep every candidate visible, while placing recommended items first.
        candidates = sorted(candidates, key=lambda item: not item.recommended)
    return SegmentCollection(source_duration_seconds=source_duration, segments=candidates)
