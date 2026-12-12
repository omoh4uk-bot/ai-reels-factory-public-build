from ai_clip_factory.project_store import ProjectStore


def test_project_roundtrip(tmp_path):
    store = ProjectStore(tmp_path)
    project = store.create("Тестовый проект")
    loaded = store.load(project.folder)
    assert loaded.name == "Тестовый проект"
    assert (project.folder / "Source").is_dir()
    assert (project.folder / "Clips").is_dir()



def test_projects_sort_by_last_opened(tmp_path):
    store = ProjectStore(tmp_path)
    older = store.create("Старый")
    newer = store.create("Новый")
    older.last_opened_at = "2025-01-01T10:00:00+00:00"
    newer.last_opened_at = "2025-02-01T10:00:00+00:00"
    store.save(older)
    store.save(newer)
    assert store.list_projects()[0].id == newer.id
