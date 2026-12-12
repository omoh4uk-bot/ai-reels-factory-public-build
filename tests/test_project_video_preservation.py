from pathlib import Path

import pytest

from ai_clip_factory.project_store import ProjectStore


def _project(tmp_path):
    store = ProjectStore(tmp_path / "Projects")
    project = store.create("Demo")
    source = tmp_path / "input.mp4"
    source.write_bytes(b"source-video")
    project.source_video = source
    clips = project.folder / "Clips"
    (clips / "clip.mp4").write_bytes(b"finished-clip")
    return store, project, source


def test_save_videos_copies_source_and_clips_before_deletion(tmp_path):
    store, project, source = _project(tmp_path)
    target = project.folder.parent / "Saved videos"

    result = store.save_videos(project, target)

    assert result == target
    assert (target / "Source" / source.name).read_bytes() == b"source-video"
    assert (target / "Clips" / "clip.mp4").read_bytes() == b"finished-clip"
    assert project.folder.exists()
    assert source.exists()


def test_save_videos_failure_keeps_originals_and_cleans_staging(tmp_path, monkeypatch):
    store, project, source = _project(tmp_path)
    target = project.folder.parent / "Saved videos"

    def fail_copy(*args, **kwargs):
        raise OSError("simulated disk failure")

    monkeypatch.setattr("ai_clip_factory.project_store.shutil.copy2", fail_copy)

    with pytest.raises(OSError, match="simulated disk failure"):
        store.save_videos(project, target)

    assert project.folder.exists()
    assert source.read_bytes() == b"source-video"
    assert not target.exists()
    assert not list(target.parent.glob(".Saved videos.*.partial"))
