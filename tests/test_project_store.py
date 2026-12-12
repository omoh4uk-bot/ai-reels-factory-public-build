from ai_clip_factory.project_store import ProjectStore


def test_project_roundtrip(tmp_path):
    store = ProjectStore(tmp_path)
    project = store.create("Тестовый проект")
    loaded = store.load(project.folder)
    assert loaded.name == "Тестовый проект"
    assert (project.folder / "Source").is_dir()
    assert (project.folder / "Clips").is_dir()
