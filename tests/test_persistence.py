from pathlib import Path

from ai_clip_factory.persistence import atomic_write_text
from ai_clip_factory.project_store import ProjectStore


def test_atomic_write_replaces_existing_content_and_leaves_no_temp_file(tmp_path):
    target = tmp_path / "Settings" / "state.json"
    target.parent.mkdir()
    target.write_text("old", encoding="utf-8")

    atomic_write_text(target, "новое состояние")

    assert target.read_text(encoding="utf-8") == "новое состояние"
    assert list(target.parent.iterdir()) == [target]


def test_atomic_write_keeps_old_file_if_replace_fails(tmp_path, monkeypatch):
    target = tmp_path / "state.json"
    target.write_text("valid old state", encoding="utf-8")

    def fail_replace(self, destination):
        raise OSError("simulated interrupted replace")

    monkeypatch.setattr(Path, "replace", fail_replace)
    try:
        atomic_write_text(target, "new state")
    except OSError:
        pass
    else:
        raise AssertionError("Expected simulated replace failure")

    assert target.read_text(encoding="utf-8") == "valid old state"
    assert list(tmp_path.iterdir()) == [target]


def test_project_manifest_uses_atomic_writer(tmp_path):
    store = ProjectStore(tmp_path)
    project = store.create("Сохранение")
    assert store.load(project.folder).name == "Сохранение"
