"""Структуры данных субтитров с сохранением исходного текста распознавания."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
import math
from typing import Any


class SubtitleStyle(StrEnum):
    """Три утверждённых визуальных пресета субтитров."""

    WHITE_OUTLINE = "white_outline"
    SOFT_YELLOW_OUTLINE = "soft_yellow_outline"
    WHITE_SHADOW = "white_shadow"


@dataclass(slots=True)
class TranscriptWord:
    """Слово с исходным написанием и временными границами Whisper."""

    text: str
    start: float
    end: float
    edited_text: str | None = None

    def __post_init__(self) -> None:
        if not self.text.strip():
            raise ValueError("Текст слова не может быть пустым.")
        if not math.isfinite(self.start) or not math.isfinite(self.end):
            raise ValueError("Временные границы слова должны быть конечными числами.")
        if self.start < 0 or self.end <= self.start:
            raise ValueError("Некорректные временные границы слова.")

    @property
    def display_text(self) -> str:
        """Возвращает правку, не затирая оригинальное распознавание."""
        return self.edited_text if self.edited_text is not None else self.text

    def edit(self, text: str) -> None:
        clean = text.strip()
        if not clean:
            raise ValueError("Исправленный текст слова не может быть пустым.")
        self.edited_text = clean

    def to_dict(self) -> dict[str, Any]:
        return {
            "text": self.text,
            "start": self.start,
            "end": self.end,
            "edited_text": self.edited_text,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "TranscriptWord":
        return cls(
            text=str(data["text"]),
            start=float(data["start"]),
            end=float(data["end"]),
            edited_text=data.get("edited_text"),
        )


@dataclass(slots=True)
class SubtitleBlock:
    """Редактируемый блок субтитров, составленный из слов с таймкодами."""

    id: str
    words: list[TranscriptWord] = field(default_factory=list)
    start: float | None = None
    end: float | None = None

    def __post_init__(self) -> None:
        if not self.id.strip():
            raise ValueError("У блока субтитров должен быть идентификатор.")
        if not self.words:
            raise ValueError("Блок субтитров должен содержать хотя бы одно слово.")
        if self.start is None:
            self.start = self.words[0].start
        if self.end is None:
            self.end = self.words[-1].end
        if not math.isfinite(self.start) or not math.isfinite(self.end):
            raise ValueError("Временные границы блока должны быть конечными числами.")
        if self.start < 0 or self.end <= self.start:
            raise ValueError("Некорректные временные границы блока.")
        if self.words[0].start < self.start or self.words[-1].end > self.end:
            raise ValueError("Таймкоды слов должны находиться внутри блока.")

    @property
    def original_text(self) -> str:
        return " ".join(word.text for word in self.words)

    @property
    def edited_text(self) -> str:
        return " ".join(word.display_text for word in self.words)

    def edit_word(self, index: int, text: str) -> None:
        try:
            self.words[index].edit(text)
        except IndexError as exc:
            raise IndexError("Слово с таким номером отсутствует в блоке.") from exc

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "start": self.start,
            "end": self.end,
            "words": [word.to_dict() for word in self.words],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SubtitleBlock":
        return cls(
            id=str(data["id"]),
            start=float(data["start"]),
            end=float(data["end"]),
            words=[TranscriptWord.from_dict(item) for item in data["words"]],
        )


@dataclass(slots=True)
class SubtitleSettings:
    """Настройки внешнего вида и направляющих безопасной зоны."""

    style: SubtitleStyle = SubtitleStyle.SOFT_YELLOW_OUTLINE
    font_family: str = "Oswald"
    uppercase_display: bool = True
    max_lines: int = 2
    safe_top: float = 0.14
    safe_bottom: float = 0.23
    safe_side: float = 0.06

    def __post_init__(self) -> None:
        if self.max_lines != 2:
            raise ValueError("По требованиям субтитры отображаются максимум в две строки.")
        for name in ("safe_top", "safe_bottom", "safe_side"):
            value = getattr(self, name)
            if not math.isfinite(value) or not 0 <= value < 1:
                raise ValueError(f"Значение {name} должно быть конечным числом в диапазоне от 0 до 1.")
        if self.safe_top + self.safe_bottom >= 1:
            raise ValueError("Верхняя и нижняя безопасные зоны перекрывают весь кадр.")
        if self.safe_side * 2 >= 1:
            raise ValueError("Боковые безопасные зоны перекрывают всю ширину кадра.")

    def display_text(self, block: SubtitleBlock) -> str:
        """Форматирует только отображение; оригинальный регистр остаётся в данных."""
        text = block.edited_text
        return text.upper() if self.uppercase_display else text

    def to_dict(self) -> dict[str, Any]:
        return {
            "style": self.style.value,
            "font_family": self.font_family,
            "uppercase_display": self.uppercase_display,
            "max_lines": self.max_lines,
            "safe_top": self.safe_top,
            "safe_bottom": self.safe_bottom,
            "safe_side": self.safe_side,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SubtitleSettings":
        return cls(
            style=SubtitleStyle(data.get("style", SubtitleStyle.SOFT_YELLOW_OUTLINE.value)),
            font_family=str(data.get("font_family", "Oswald")),
            uppercase_display=bool(data.get("uppercase_display", True)),
            max_lines=int(data.get("max_lines", 2)),
            safe_top=float(data.get("safe_top", 0.14)),
            safe_bottom=float(data.get("safe_bottom", 0.23)),
            safe_side=float(data.get("safe_side", 0.06)),
        )
