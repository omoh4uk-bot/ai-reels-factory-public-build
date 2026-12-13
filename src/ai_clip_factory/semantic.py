"""Qwen semantic candidate discovery through an explicit local GGUF adapter."""
from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable, Iterable

from ai_clip_factory.domain import ClipCandidate
from ai_clip_factory.persistence import atomic_write_text
from ai_clip_factory.speech import TranscriptSegment


class SemanticError(RuntimeError):
    pass


@dataclass(frozen=True)
class AnalysisSettings:
    strictness: str = "balanced"
    min_duration: int = 15
    max_duration: int = 90
    profanity_mode: str = "allow"
    user_instruction: str = ""


def transcript_chunks(
    segments: list[TranscriptSegment], max_chars: int = 12000, overlap_seconds: float = 8.0
) -> Iterable[list[TranscriptSegment]]:
    """Split long transcripts while retaining global timestamps and a small overlap."""
    chunk: list[TranscriptSegment] = []
    size = 0
    for item in segments:
        line_size = len(item.text) + 32
        if chunk and size + line_size > max_chars:
            yield chunk
            cutoff = chunk[-1].end - overlap_seconds
            chunk = [s for s in chunk if s.end >= cutoff]
            size = sum(len(s.text) + 32 for s in chunk)
        chunk.append(item)
        size += line_size
    if chunk:
        yield chunk


def align_candidate_to_segments(
    proposed_start: float, proposed_end: float, chunk: list[TranscriptSegment]
) -> tuple[float, float] | None:
    """Validate global model timestamps and expand them to complete transcript segments."""
    if not chunk or proposed_start < 0 or proposed_end <= proposed_start:
        return None
    if proposed_start < chunk[0].start - 2.0 or proposed_end > chunk[-1].end + 2.0:
        return None
    if proposed_start > chunk[-1].end or proposed_end < chunk[0].start:
        return None
    word_times = [
        word
        for segment in chunk
        for word in segment.words
        if word.get("start") is not None and word.get("end") is not None
    ]
    if word_times:
        first_word = next((word for word in word_times if float(word["end"]) >= proposed_start), None)
        last_word = next((word for word in reversed(word_times) if float(word["start"]) <= proposed_end), None)
        if first_word is None or last_word is None or float(last_word["end"]) <= float(first_word["start"]):
            return None
        return max(0.0, float(first_word["start"]) - 1.0), float(last_word["end"]) + 1.0

    first = next((segment for segment in chunk if segment.end >= proposed_start), None)
    last = next((segment for segment in reversed(chunk) if segment.start <= proposed_end), None)
    if first is None or last is None or last.end <= first.start:
        return None
    return max(0.0, first.start - 1.0), last.end + 1.0


class QwenSemanticEngine:
    MODEL_FILES = {
        "qwen2.5-1.5b-instruct": "qwen2.5-1.5b-instruct.gguf",
        "qwen2.5-3b-instruct": "qwen2.5-3b-instruct.gguf",
    }

    def __init__(self, model_path: Path, context_size: int = 8192):
        self.model_path = Path(model_path)
        self.context_size = context_size
        self._llm = None

    def load(self):
        if not self.model_path.is_file():
            raise SemanticError(f"Файл выбранной модели не найден: {self.model_path}")
        try:
            from llama_cpp import Llama
            self._llm = Llama(
                model_path=str(self.model_path),
                n_ctx=self.context_size,
                n_threads=max(1, os.cpu_count() or 1),
                n_gpu_layers=0,
                verbose=False,
            )
        except Exception as exc:
            raise SemanticError(
                f"Не удалось загрузить выбранную модель Qwen. "
                f"Модель не будет заменена автоматически. Подробности: {exc}"
            ) from exc
        return self._llm

    @staticmethod
    def _prompt(lines: str, settings: AnalysisSettings) -> str:
        profanity = (
            "Ненормативная лексика разрешена."
            if settings.profanity_mode == "allow"
            else "Фрагменты с ненормативной лексикой не исключай, но не помечай рекомендуемыми."
        )
        return f"""Ты анализируешь расшифровку длинного видео и ищешь самостоятельные короткие фрагменты.
Найди содержательные мысли, истории, инсайты, советы, яркие, эмоциональные и цепляющие высказывания.
Не выдумывай слова, не меняй смысл. Границы должны включать законченную мысль и не обрезать предложения.
{profanity}
Строгость отбора: {settings.strictness}.
Желаемая длительность: {settings.min_duration}–{settings.max_duration} секунд.
Инструкция пользователя: {settings.user_instruction or "Нет"}.

Верни только JSON-массив объектов с полями:
"title", "start", "end", "explanation", "recommended".
start/end — глобальные секунды исходного видео, выбирай по временным меткам строк.
Если подходящих фрагментов нет, верни [].
Не добавляй временные метки, которых нет в расшифровке.

Расшифровка:
{lines}
"""

    @staticmethod
    def _parse(text: str) -> list[dict]:
        decoder = json.JSONDecoder()
        # Models sometimes wrap JSON in Markdown or explanatory text. Decode the
        # first complete array instead of relying on a greedy regular expression.
        for match in re.finditer(r"\[", text):
            try:
                data, _ = decoder.raw_decode(text[match.start():])
            except json.JSONDecodeError:
                continue
            if isinstance(data, list):
                return [item for item in data if isinstance(item, dict)]
        raise SemanticError("Qwen вернула ответ без корректного JSON-массива кандидатов.")

    @staticmethod
    def _generate_content(llm, messages, temperature: float, progress=None, label: str = "") -> str:
        """Consume Qwen's streamed response so long inference remains observable."""
        response = llm.create_chat_completion(
            messages=messages,
            temperature=temperature,
            max_tokens=1800,
            stream=True,
        )
        # Keep compatibility with adapters and test doubles returning a normal response.
        if isinstance(response, dict):
            return response["choices"][0]["message"]["content"] or ""

        parts: list[str] = []
        token_count = 0
        for event in response:
            choices = event.get("choices", [])
            if not choices:
                continue
            piece = choices[0].get("delta", {}).get("content")
            if not piece:
                continue
            parts.append(piece)
            token_count += 1
            if progress and token_count % 32 == 0:
                progress(f"Qwen: {label} — получено {token_count} токенов")
        return "".join(parts)

    def _checkpoint_fingerprint(self, segments: list[TranscriptSegment], settings: AnalysisSettings) -> str:
        try:
            stat = self.model_path.stat()
            model_identity = [str(self.model_path.resolve()), stat.st_size, stat.st_mtime_ns]
        except OSError:
            model_identity = [str(self.model_path)]
        transcript = [
            {"start": s.start, "end": s.end, "text": s.text, "words": s.words}
            for s in segments
        ]
        payload = {
            "version": 1,
            "model": model_identity,
            "context_size": self.context_size,
            "settings": asdict(settings),
            "transcript": transcript,
        }
        encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()

    @staticmethod
    def _read_checkpoint(path: Path, fingerprint: str, chunk_count: int):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if data.get("fingerprint") != fingerprint or data.get("chunk_count") != chunk_count:
                return 0, []
            completed = int(data.get("completed_chunks", 0))
            if completed < 0 or completed > chunk_count:
                return 0, []
            candidates = [ClipCandidate.from_dict(item) for item in data.get("candidates", [])]
            return completed, candidates
        except (OSError, ValueError, TypeError, KeyError):
            return 0, []

    @staticmethod
    def _write_checkpoint(path: Path, fingerprint: str, chunk_count: int,
                          completed_chunks: int, candidates: list[ClipCandidate]) -> None:
        payload = {
            "version": 1,
            "fingerprint": fingerprint,
            "chunk_count": chunk_count,
            "completed_chunks": completed_chunks,
            "candidates": [asdict(candidate) for candidate in candidates],
        }
        atomic_write_text(path, json.dumps(payload, ensure_ascii=False, indent=2))

    def analyze(
        self,
        segments: list[TranscriptSegment],
        settings: AnalysisSettings,
        cancel=None,
        progress: Callable[[str], None] | None = None,
        checkpoint_path: Path | None = None,
    ) -> list[ClipCandidate]:
        chunks = list(transcript_chunks(segments))
        fingerprint = self._checkpoint_fingerprint(segments, settings)
        completed_chunks, candidates = (0, [])
        if checkpoint_path is not None and Path(checkpoint_path).is_file():
            completed_chunks, candidates = self._read_checkpoint(
                Path(checkpoint_path), fingerprint, len(chunks)
            )
        seen: set[tuple[int, int]] = {(round(c.start), round(c.end)) for c in candidates}
        raw_responses: list[str] = []
        chunk_reports: list[dict] = []
        try:
            if completed_chunks < len(chunks):
                llm = self.load()
            else:
                llm = None
            if progress and completed_chunks:
                progress(f"Продолжаю анализ с части {completed_chunks + 1} из {len(chunks)}")
            for index, chunk in enumerate(chunks, start=1):
                if index <= completed_chunks:
                    continue
                if cancel is not None and cancel.is_set():
                    break
                lines = "\n".join(f"[{s.start:.2f} - {s.end:.2f}] {s.text}" for s in chunk)
                messages = [
                    {"role": "system", "content": "Ты точный редактор видеоконтента. Соблюдай формат JSON."},
                    {"role": "user", "content": self._prompt(lines, settings)},
                ]
                content = ""
                if progress:
                    progress(f"Qwen анализирует часть {index} из {len(chunks)}…")
                try:
                    content = self._generate_content(
                        llm, messages, 0.15, progress, f"часть {index} из {len(chunks)}"
                    )
                    parsed_items = self._parse(content)
                except (SemanticError, KeyError, IndexError, TypeError) as first_error:
                    # Small local models occasionally ignore the requested output
                    # format. Retry once with an explicit, shorter format reminder.
                    retry_messages = messages + [{
                        "role": "user",
                        "content": (
                            "Повтори ответ. Верни ТОЛЬКО валидный JSON-массив вида "
                            '[{"title":"...","start":0,"end":20,"explanation":"...","recommended":false}]. '
                            "Без Markdown, вступления и пояснений. Если кандидатов нет — []."
                        ),
                    }]
                    try:
                        if progress:
                            progress(f"Qwen повторно формирует JSON для части {index}…")
                        content = self._generate_content(
                            llm, retry_messages, 0.0, progress, f"повтор части {index}"
                        )
                        parsed_items = self._parse(content)
                    except Exception as retry_error:
                        diagnostic_path = (
                            Path(checkpoint_path).with_name("qwen_last_raw_response.txt")
                            if checkpoint_path is not None
                            else self.model_path.parent / "qwen_last_raw_response.txt"
                        )
                        atomic_write_text(diagnostic_path, str(content))
                        raise SemanticError(
                            f"Qwen не вернула корректный JSON даже после повторной попытки. "
                            f"Исходный ответ сохранён: {diagnostic_path}. "
                            f"Причина: {retry_error}"
                        ) from first_error
                raw_responses.append(f"===== ЧАСТЬ {index} =====\n{content}")
                accepted_before = len(candidates)
                rejected_invalid_time = 0
                rejected_alignment = 0
                rejected_duplicate = 0
                for item in parsed_items:
                    try:
                        start, end = float(item["start"]), float(item["end"])
                    except (KeyError, TypeError, ValueError):
                        rejected_invalid_time += 1
                        continue
                    aligned = align_candidate_to_segments(start, end, chunk)
                    if aligned is None:
                        rejected_alignment += 1
                        continue
                    start, end = aligned
                    key = (round(start), round(end))
                    if key in seen:
                        continue
                    duplicate = any(
                        min(end, old.end) - max(start, old.start) > 0.8 * min(end - start, old.duration)
                        for old in candidates
                    )
                    if duplicate:
                        rejected_duplicate += 1
                        continue
                    seen.add(key)
                    candidates.append(ClipCandidate(
                        title=str(item.get("title") or "Интересный фрагмент")[:120],
                        start=start,
                        end=end,
                        explanation=str(item.get("explanation") or ""),
                        recommended=bool(item.get("recommended", False)),
                    ))
                chunk_reports.append({
                    "chunk": index,
                    "parsed_candidates": len(parsed_items),
                    "accepted_candidates": len(candidates) - accepted_before,
                    "rejected_invalid_time": rejected_invalid_time,
                    "rejected_outside_transcript": rejected_alignment,
                    "rejected_duplicates": rejected_duplicate,
                })
                completed_chunks = index
                if checkpoint_path is not None:
                    self._write_checkpoint(
                        Path(checkpoint_path), fingerprint, len(chunks), completed_chunks, candidates
                    )
                if progress:
                    progress(f"Анализ смысловых фрагментов: часть {index} из {len(chunks)}")
            result = sorted(candidates, key=lambda c: c.start)
            if checkpoint_path is not None:
                report_path = Path(checkpoint_path).with_name("qwen_analysis_report.json")
                atomic_write_text(report_path, json.dumps({
                    "chunks_total": len(chunks),
                    "chunks_completed": completed_chunks,
                    "candidate_count": len(result),
                    "chunks": chunk_reports,
                }, ensure_ascii=False, indent=2))
                if not result and raw_responses:
                    raw_path = Path(checkpoint_path).with_name("qwen_last_raw_response.txt")
                    atomic_write_text(raw_path, "\n\n".join(raw_responses))
            if progress:
                progress(f"Смысловой анализ завершён: найдено кандидатов — {len(result)}")
            return result
        except SemanticError:
            raise
        except Exception as exc:
            raise SemanticError(f"Ошибка смыслового анализа: {exc}") from exc
        finally:
            self._llm = None
