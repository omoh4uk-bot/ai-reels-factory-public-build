from pathlib import Path

import pytest

from ai_reels_factory.project_store import ProjectStore
from ai_reels_factory.engines.speech import Transcript, TranscriptSegment
from ai_reels_factory.subtitles import SubtitleSettings, SubtitleStyle


def test_create_project_and_reopen_store(tmp_path: Path) -> None:
    database = tmp_path / "data" / "projects.sqlite3"
    store = ProjectStore(database)
    project = store.create_project("  Первый ролик  ", "D:/Videos/source.mov")

    reopened = ProjectStore(database)
    loaded = reopened.get_project(project["id"])

    assert loaded["name"] == "Первый ролик"
    assert loaded["source_video_path"] == "D:/Videos/source.mov"
    assert loaded["state"] == {}
    assert loaded["created_at"] == project["created_at"]


def test_autosave_state_survives_reopen(tmp_path: Path) -> None:
    database = tmp_path / "projects.sqlite3"
    store = ProjectStore(database)
    project = store.create_project("Монтаж")

    store.save_state(
        project["id"],
        {"playhead_ms": 12500, "selected_variant": "short", "subtitles": [{"text": "Привет"}]},
    )
    loaded = ProjectStore(database).get_project(project["id"])

    assert loaded["state"]["playhead_ms"] == 12500
    assert loaded["state"]["selected_variant"] == "short"
    assert loaded["state"]["subtitles"] == [{"text": "Привет"}]


def test_projects_are_listed_most_recent_first(tmp_path: Path) -> None:
    store = ProjectStore(tmp_path / "projects.sqlite3")
    first = store.create_project("Старый")
    second = store.create_project("Новый")
    store.rename_project(first["id"], "Обновлённый")

    projects = store.list_projects()
    assert {item["id"] for item in projects} == {first["id"], second["id"]}
    assert projects[0]["id"] == first["id"]


def test_rejects_blank_name_and_unknown_project(tmp_path: Path) -> None:
    store = ProjectStore(tmp_path / "projects.sqlite3")
    with pytest.raises(ValueError):
        store.create_project("   ")
    with pytest.raises(KeyError):
        store.get_project("missing")


def test_rejects_non_json_autosave_state(tmp_path: Path) -> None:
    store = ProjectStore(tmp_path / "projects.sqlite3")
    project = store.create_project("Тест")
    with pytest.raises(ValueError):
        store.save_state(project["id"], {"not_serializable": object()})



def test_transcript_is_saved_and_restored_with_project(tmp_path: Path) -> None:
    database = tmp_path / "projects.sqlite3"
    store = ProjectStore(database)
    project = store.create_project("Транскрипт")
    transcript = Transcript(
        language="ru",
        language_probability=0.97,
        segments=(
            TranscriptSegment(0.0, 1.25, "Первое слово."),
            TranscriptSegment(1.3, 2.8, "Второе предложение."),
        ),
    )

    store.save_transcript(project["id"], transcript)
    restored = ProjectStore(database).get_transcript(project["id"])

    assert restored == transcript
    assert restored.text == "Первое слово. Второе предложение."


def test_missing_transcript_returns_none(tmp_path: Path) -> None:
    store = ProjectStore(tmp_path / "projects.sqlite3")
    project = store.create_project("Пустой транскрипт")

    assert store.get_transcript(project["id"]) is None



def test_re_recognition_keeps_previous_transcript_versions(tmp_path: Path) -> None:
    store = ProjectStore(tmp_path / "projects.sqlite3")
    project = store.create_project("История распознавания")
    first = Transcript(
        language="ru",
        language_probability=0.8,
        segments=(TranscriptSegment(0.0, 1.0, "Первая версия"),),
    )
    second = Transcript(
        language="ru",
        language_probability=0.95,
        segments=(TranscriptSegment(0.0, 1.1, "Исправленная версия"),),
    )

    store.save_transcript(project["id"], first)
    store.save_transcript(project["id"], second)

    versions = store.get_transcript_versions(project["id"])
    assert [item["revision"] for item in versions] == [1, 2]
    assert Transcript.from_dict(versions[0]["transcript"]) == first
    assert store.get_transcript(project["id"]) == second


def test_subtitle_style_settings_survive_project_reopen(tmp_path: Path) -> None:
    database = tmp_path / "projects.sqlite3"
    store = ProjectStore(database)
    project = store.create_project("Стиль субтитров")
    settings = SubtitleSettings(style=SubtitleStyle.WHITE_SHADOW)
    store.save_state(project["id"], {"subtitle_settings": settings.to_dict()})

    reopened = ProjectStore(database)
    state = reopened.get_project(project["id"])["state"]
    restored = SubtitleSettings.from_dict(state["subtitle_settings"])

    assert restored == settings
