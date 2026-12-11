from pathlib import Path

from ai_reels_factory.project_paths import resolve_projects_root


def test_prefers_approved_d_drive_folder_when_writable(tmp_path) -> None:
    preferred = tmp_path / "D" / "AI Reels Factory Projects"
    fallback = tmp_path / "UserProfile" / "AI Reels Factory Projects"

    resolved, used_fallback = resolve_projects_root(fallback, preferred)

    assert resolved == preferred
    assert used_fallback is False
    assert resolved.is_dir()


def test_falls_back_to_local_profile_when_preferred_drive_is_unavailable(tmp_path, monkeypatch) -> None:
    preferred = tmp_path / "unavailable" / "projects"
    fallback = tmp_path / "Documents" / "AI Reels Factory Projects"
    original_mkdir = Path.mkdir

    def controlled_mkdir(path, *args, **kwargs):
        if path == preferred:
            raise OSError("drive unavailable")
        return original_mkdir(path, *args, **kwargs)

    monkeypatch.setattr(Path, "mkdir", controlled_mkdir)

    resolved, used_fallback = resolve_projects_root(fallback, preferred)

    assert resolved == fallback
    assert used_fallback is True
    assert resolved.is_dir()


def test_main_window_module_imports() -> None:
    from ai_reels_factory.app import MainWindow

    assert MainWindow.__name__ == "MainWindow"
