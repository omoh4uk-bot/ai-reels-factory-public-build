"""Неизменяемые версии шести вариантов монтажа одного фрагмента."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from types import MappingProxyType
from typing import Any
from uuid import uuid4


def _freeze(value: Any) -> Any:
    if isinstance(value, dict):
        return MappingProxyType({key: _freeze(item) for key, item in value.items()})
    if isinstance(value, list):
        return tuple(_freeze(item) for item in value)
    if isinstance(value, tuple):
        return tuple(_freeze(item) for item in value)
    return value


def _thaw(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {key: _thaw(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_thaw(item) for item in value]
    return value


class VariantKind(StrEnum):
    """Шесть разрешённых сочетаний исходника, субтитров и хука."""

    ORIGINAL = "original"
    ORIGINAL_SUBTITLES = "original_subtitles"
    ORIGINAL_SUBTITLES_HOOK = "original_subtitles_hook"
    SHORTENED = "shortened"
    SHORTENED_SUBTITLES = "shortened_subtitles"
    SHORTENED_SUBTITLES_HOOK = "shortened_subtitles_hook"


@dataclass(frozen=True, slots=True)
class VariantSpec:
    kind: VariantKind
    title: str
    shortened_pauses: bool
    subtitles: bool
    hook: bool


VARIANT_SPECS: tuple[VariantSpec, ...] = (
    VariantSpec(VariantKind.ORIGINAL, "Оригинал", False, False, False),
    VariantSpec(VariantKind.ORIGINAL_SUBTITLES, "Оригинал + субтитры", False, True, False),
    VariantSpec(VariantKind.ORIGINAL_SUBTITLES_HOOK, "Оригинал + субтитры + хук", False, True, True),
    VariantSpec(VariantKind.SHORTENED, "Сокращённые паузы", True, False, False),
    VariantSpec(VariantKind.SHORTENED_SUBTITLES, "Сокращённые паузы + субтитры", True, True, False),
    VariantSpec(VariantKind.SHORTENED_SUBTITLES_HOOK, "Сокращённые паузы + субтитры + хук", True, True, True),
)
SPEC_BY_KIND = {spec.kind: spec for spec in VARIANT_SPECS}


@dataclass(frozen=True, slots=True)
class VariantRevision:
    """Снимок конкретной версии варианта; старые снимки не редактируются."""

    id: str
    segment_id: str
    kind: VariantKind
    revision: int
    created_at: str
    hook_text: str | None = None
    subtitle_block_ids: tuple[str, ...] = ()
    edit_settings: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.id or not self.segment_id:
            raise ValueError("У версии должен быть ID фрагмента и самой версии.")
        if self.revision < 1:
            raise ValueError("Номер версии должен быть положительным.")
        spec = SPEC_BY_KIND[self.kind]
        if spec.hook and not spec.subtitles:
            raise ValueError("Хук разрешён только в вариантах с субтитрами.")
        if spec.subtitles and not self.subtitle_block_ids:
            raise ValueError("Вариант с субтитрами должен содержать хотя бы один блок.")
        if spec.hook and not (self.hook_text or "").strip():
            raise ValueError("Для варианта с хуком необходимо ввести его текст.")
        if not spec.hook and self.hook_text is not None:
            raise ValueError("Текст хука нельзя добавлять в вариант без хука.")
        if not spec.subtitles and self.subtitle_block_ids:
            raise ValueError("Вариант без субтитров не может ссылаться на блоки субтитров.")
        object.__setattr__(self, "edit_settings", _freeze(dict(self.edit_settings)))

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "segment_id": self.segment_id,
            "kind": self.kind.value,
            "revision": self.revision,
            "created_at": self.created_at,
            "hook_text": self.hook_text,
            "subtitle_block_ids": list(self.subtitle_block_ids),
            "edit_settings": _thaw(self.edit_settings),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "VariantRevision":
        return cls(
            id=str(data["id"]),
            segment_id=str(data["segment_id"]),
            kind=VariantKind(data["kind"]),
            revision=int(data["revision"]),
            created_at=str(data["created_at"]),
            hook_text=data.get("hook_text"),
            subtitle_block_ids=tuple(data.get("subtitle_block_ids", ())),
            edit_settings=dict(data.get("edit_settings", {})),
        )


@dataclass(slots=True)
class SegmentVariants:
    """История версий шести типов и явный список на экспорт."""

    segment_id: str
    revisions: list[VariantRevision] = field(default_factory=list)
    selected_revision_ids: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not self.segment_id.strip():
            raise ValueError("ID фрагмента не может быть пустым.")
        self._validate_history()

    def _validate_history(self) -> None:
        ids: set[str] = set()
        counters: dict[VariantKind, int] = {}
        for revision in self.revisions:
            if revision.segment_id != self.segment_id:
                raise ValueError("Версия относится к другому фрагменту.")
            if revision.id in ids:
                raise ValueError("ID версии должен быть уникальным.")
            ids.add(revision.id)
            expected = counters.get(revision.kind, 0) + 1
            if revision.revision != expected:
                raise ValueError("Номера версий одного типа должны идти подряд.")
            counters[revision.kind] = expected
        if len(counters) > len(VARIANT_SPECS):
            raise ValueError("Для фрагмента допускается не более шести типов вариантов.")
        if len(set(self.selected_revision_ids)) != len(self.selected_revision_ids):
            raise ValueError("Выбранные версии не должны повторяться.")
        if not set(self.selected_revision_ids).issubset(ids):
            raise ValueError("Для экспорта выбрана неизвестная версия.")

    def add_revision(
        self,
        kind: VariantKind,
        created_at: str,
        *,
        hook_text: str | None = None,
        subtitle_block_ids: tuple[str, ...] = (),
        edit_settings: dict[str, Any] | None = None,
    ) -> VariantRevision:
        previous = [
            item.revision for item in self.revisions if item.kind is kind
        ]
        revision = VariantRevision(
            id=str(uuid4()),
            segment_id=self.segment_id,
            kind=kind,
            revision=max(previous, default=0) + 1,
            created_at=created_at,
            hook_text=hook_text,
            subtitle_block_ids=tuple(subtitle_block_ids),
            edit_settings=dict(edit_settings or {}),
        )
        self.revisions.append(revision)
        return revision

    def select_for_export(self, revision_ids: list[str]) -> None:
        known = {item.id for item in self.revisions}
        if len(set(revision_ids)) != len(revision_ids):
            raise ValueError("Нельзя дважды выбрать одну версию.")
        if not set(revision_ids).issubset(known):
            raise ValueError("Для экспорта выбрана неизвестная версия.")
        self.selected_revision_ids = list(revision_ids)

    def selected_for_export(self) -> list[VariantRevision]:
        selected = set(self.selected_revision_ids)
        return [item for item in self.revisions if item.id in selected]

    def latest_by_kind(self) -> dict[VariantKind, VariantRevision]:
        latest: dict[VariantKind, VariantRevision] = {}
        for item in self.revisions:
            latest[item.kind] = item
        return latest

    def to_dict(self) -> dict[str, Any]:
        return {
            "segment_id": self.segment_id,
            "revisions": [item.to_dict() for item in self.revisions],
            "selected_revision_ids": list(self.selected_revision_ids),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SegmentVariants":
        return cls(
            segment_id=str(data["segment_id"]),
            revisions=[
                VariantRevision.from_dict(item) for item in data.get("revisions", [])
            ],
            selected_revision_ids=list(data.get("selected_revision_ids", [])),
        )
