"""Модель найденных видеофрагментов и ручной коррекции их границ."""

from __future__ import annotations

from dataclasses import dataclass, field
from math import isfinite
from typing import Any
from uuid import uuid4


def _validate_bounds(start: float, end: float, duration: float) -> None:
    if not all(isfinite(value) for value in (start, end, duration)):
        raise ValueError("Временные отметки должны быть конечными числами.")
    if duration <= 0:
        raise ValueError("Длительность исходного видео должна быть положительной.")
    if start < 0 or end < 0:
        raise ValueError("Границы фрагмента не могут быть отрицательными.")
    if start >= end:
        raise ValueError("Начало фрагмента должно быть раньше конца.")
    if end > duration:
        raise ValueError("Конец фрагмента выходит за длительность исходного видео.")


@dataclass(slots=True)
class SegmentCandidate:
    """Кандидатный фрагмент с неизменяемой рекомендацией и рабочими границами."""

    source_duration_seconds: float
    suggested_start_seconds: float
    suggested_end_seconds: float
    start_seconds: float | None = None
    end_seconds: float | None = None
    id: str = field(default_factory=lambda: str(uuid4()))
    title: str = ""
    selected: bool = True
    origin: str = "manual"
    score: float | None = None
    explanation: str = ""
    recommended: bool = False
    duration_warning: bool = False

    def __post_init__(self) -> None:
        _validate_bounds(
            self.suggested_start_seconds,
            self.suggested_end_seconds,
            self.source_duration_seconds,
        )
        if self.start_seconds is None:
            self.start_seconds = self.suggested_start_seconds
        if self.end_seconds is None:
            self.end_seconds = self.suggested_end_seconds
        self._validate_current()
        if not self.id.strip():
            raise ValueError("ID фрагмента не может быть пустым.")
        if self.score is not None and (
            not isfinite(self.score) or not 0 <= self.score <= 1
        ):
            raise ValueError("Оценка кандидата должна быть в диапазоне от 0 до 1.")

    def _validate_current(self) -> None:
        assert self.start_seconds is not None and self.end_seconds is not None
        _validate_bounds(
            self.start_seconds, self.end_seconds, self.source_duration_seconds
        )

    @property
    def duration_seconds(self) -> float:
        assert self.start_seconds is not None and self.end_seconds is not None
        return self.end_seconds - self.start_seconds

    @property
    def boundaries_changed(self) -> bool:
        return (
            self.start_seconds != self.suggested_start_seconds
            or self.end_seconds != self.suggested_end_seconds
        )

    def adjust_boundaries(self, start_seconds: float, end_seconds: float) -> None:
        """Изменить рабочие границы, не затрагивая исходную рекомендацию."""
        _validate_bounds(start_seconds, end_seconds, self.source_duration_seconds)
        self.start_seconds = float(start_seconds)
        self.end_seconds = float(end_seconds)

    def reset_to_suggestion(self) -> None:
        self.start_seconds = self.suggested_start_seconds
        self.end_seconds = self.suggested_end_seconds

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "source_duration_seconds": self.source_duration_seconds,
            "suggested_start_seconds": self.suggested_start_seconds,
            "suggested_end_seconds": self.suggested_end_seconds,
            "start_seconds": self.start_seconds,
            "end_seconds": self.end_seconds,
            "title": self.title,
            "selected": self.selected,
            "origin": self.origin,
            "score": self.score,
            "explanation": self.explanation,
            "recommended": self.recommended,
            "duration_warning": self.duration_warning,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SegmentCandidate":
        return cls(
            id=str(data["id"]),
            source_duration_seconds=float(data["source_duration_seconds"]),
            suggested_start_seconds=float(data["suggested_start_seconds"]),
            suggested_end_seconds=float(data["suggested_end_seconds"]),
            start_seconds=float(data["start_seconds"]),
            end_seconds=float(data["end_seconds"]),
            title=str(data.get("title", "")),
            selected=bool(data.get("selected", True)),
            origin=str(data.get("origin", "manual")),
            score=None if data.get("score") is None else float(data["score"]),
            explanation=str(data.get("explanation", "")),
            recommended=bool(data.get("recommended", False)),
            duration_warning=bool(data.get("duration_warning", False)),
        )


@dataclass(slots=True)
class SegmentCollection:
    """Набор кандидатов одного исходного видео."""

    source_duration_seconds: float
    segments: list[SegmentCandidate] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not isfinite(self.source_duration_seconds) or self.source_duration_seconds <= 0:
            raise ValueError("Длительность исходного видео должна быть положительной.")
        self._validate_segments()

    def _validate_segments(self) -> None:
        ids: set[str] = set()
        for segment in self.segments:
            if segment.id in ids:
                raise ValueError("ID фрагментов должны быть уникальными.")
            ids.add(segment.id)
            if segment.source_duration_seconds != self.source_duration_seconds:
                raise ValueError("Фрагмент относится к другой длительности исходника.")

    def add(
        self,
        start_seconds: float,
        end_seconds: float,
        *,
        title: str = "",
        origin: str = "manual",
        score: float | None = None,
        explanation: str = "",
        recommended: bool = False,
        duration_warning: bool = False,
    ) -> SegmentCandidate:
        segment = SegmentCandidate(
            source_duration_seconds=self.source_duration_seconds,
            suggested_start_seconds=start_seconds,
            suggested_end_seconds=end_seconds,
            title=title,
            origin=origin,
            score=score,
            explanation=explanation,
            recommended=recommended,
            duration_warning=duration_warning,
        )
        self.segments.append(segment)
        return segment

    def get(self, segment_id: str) -> SegmentCandidate:
        for segment in self.segments:
            if segment.id == segment_id:
                return segment
        raise KeyError(f"Фрагмент не найден: {segment_id}")

    def selected(self) -> list[SegmentCandidate]:
        return [segment for segment in self.segments if segment.selected]

    def set_selected(self, segment_id: str, selected: bool) -> None:
        self.get(segment_id).selected = bool(selected)

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_duration_seconds": self.source_duration_seconds,
            "segments": [segment.to_dict() for segment in self.segments],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SegmentCollection":
        return cls(
            source_duration_seconds=float(data["source_duration_seconds"]),
            segments=[
                SegmentCandidate.from_dict(item) for item in data.get("segments", [])
            ],
        )
