"""Core project and clip data structures."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from uuid import uuid4


@dataclass
class ClipCandidate:
    id: str = field(default_factory=lambda: str(uuid4()))
    title: str = "Новый фрагмент"
    start: float = 0.0
    end: float = 15.0
    explanation: str = ""
    recommended: bool = False
    selected: bool = False

    @property
    def duration(self) -> float:
        return max(0.0, self.end - self.start)

    @classmethod
    def from_dict(cls, value: dict) -> "ClipCandidate":
        return cls(**value)


@dataclass
class Project:
    id: str
    name: str
    folder: Path
    source_video: Path | None = None
    candidates: list[ClipCandidate] = field(default_factory=list)
    user_instruction: str = ""
    strictness: str = "balanced"
    min_duration: int = 15
    max_duration: int = 90
    profanity_mode: str = "allow"
    whisper_model: str = "base"
    qwen_model: str = "qwen2.5-1.5b-instruct"
    quality: str = "Высокое"
    last_opened_at: str = ""
    last_operation: str = "Создан"

    def to_dict(self) -> dict:
        data = asdict(self)
        data["folder"] = str(self.folder)
        data["source_video"] = str(self.source_video) if self.source_video else None
        return data

    @classmethod
    def from_dict(cls, value: dict) -> "Project":
        data = dict(value)
        data.pop("updated_at", None)
        data["folder"] = Path(data["folder"])
        data["source_video"] = Path(data["source_video"]) if data.get("source_video") else None
        data["candidates"] = [ClipCandidate.from_dict(x) for x in data.get("candidates", [])]
        return cls(**data)
