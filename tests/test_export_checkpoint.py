from ai_clip_factory.export_checkpoint import (
    export_fingerprint,
    load_or_create_checkpoint,
    mark_export_completed,
    export_output_is_ready,
)


def _candidates():
    return [
        {"id": "clip-1", "title": "Первый фрагмент", "start": 1.0, "end": 20.0},
        {"id": "clip-2", "title": "Второй фрагмент", "start": 30.0, "end": 50.0},
    ]


def test_export_checkpoint_resumes_and_keeps_output_plan(tmp_path):
    source = tmp_path / "source.mp4"
    source.write_bytes(b"source")
    clips = tmp_path / "Clips"
    checkpoint_path = tmp_path / "Settings" / "export_checkpoint.json"
    candidates = _candidates()
    fingerprint = export_fingerprint(source, "Высокое", candidates)

    checkpoint = load_or_create_checkpoint(checkpoint_path, fingerprint, candidates, clips)
    first_output = clips / checkpoint["items"]["clip-1"]["filename"]
    first_output.write_bytes(b"complete clip")
    mark_export_completed(checkpoint_path, checkpoint, "clip-1")

    resumed = load_or_create_checkpoint(checkpoint_path, fingerprint, candidates, clips)

    assert resumed["items"]["clip-1"]["completed"] is True
    assert resumed["items"]["clip-1"]["filename"] == first_output.name
    assert resumed["items"]["clip-2"]["completed"] is False


def test_export_checkpoint_invalidates_when_selection_or_quality_changes(tmp_path):
    source = tmp_path / "source.mp4"
    source.write_bytes(b"source")
    clips = tmp_path / "Clips"
    checkpoint_path = tmp_path / "Settings" / "export_checkpoint.json"
    candidates = _candidates()
    first_fingerprint = export_fingerprint(source, "Высокое", candidates)
    first = load_or_create_checkpoint(checkpoint_path, first_fingerprint, candidates, clips)
    mark_export_completed(checkpoint_path, first, "clip-1")

    changed = [candidates[1]]
    changed_fingerprint = export_fingerprint(source, "Максимальное", changed)
    resumed = load_or_create_checkpoint(checkpoint_path, changed_fingerprint, changed, clips)

    assert resumed["candidate_ids"] == ["clip-2"]
    assert resumed["items"]["clip-2"]["completed"] is False


def test_export_checkpoint_uses_distinct_names_for_duplicate_titles(tmp_path):
    source = tmp_path / "source.mp4"
    source.write_bytes(b"source")
    clips = tmp_path / "Clips"
    checkpoint_path = tmp_path / "Settings" / "export_checkpoint.json"
    candidates = [
        {"id": "one", "title": "Одинаково", "start": 0, "end": 10},
        {"id": "two", "title": "Одинаково", "start": 10, "end": 20},
    ]
    fingerprint = export_fingerprint(source, "Высокое", candidates)
    checkpoint = load_or_create_checkpoint(checkpoint_path, fingerprint, candidates, clips)

    names = [item["filename"] for item in checkpoint["items"].values()]
    assert len(set(names)) == 2


def test_export_reconciles_atomic_output_created_before_checkpoint_update(tmp_path, monkeypatch):
    source = tmp_path / "source.mp4"
    source.write_bytes(b"source")
    clips = tmp_path / "Clips"
    checkpoint_path = tmp_path / "Settings" / "export_checkpoint.json"
    candidates = _candidates()
    fingerprint = export_fingerprint(source, "Высокое", candidates)
    checkpoint = load_or_create_checkpoint(checkpoint_path, fingerprint, candidates, clips)

    # Simulate process termination after FFmpeg atomically renamed the completed file.
    from ai_clip_factory import export_checkpoint
    from ai_clip_factory.media import VideoInfo
    monkeypatch.setattr(export_checkpoint, "probe_video", lambda path: VideoInfo(1080, 1920, 30, 19, "h264", "aac"))
    output = clips / checkpoint["items"]["clip-1"]["filename"]
    output.write_bytes(b"finished mp4")

    assert export_output_is_ready(checkpoint_path, checkpoint, "clip-1", clips)
    restored = load_or_create_checkpoint(checkpoint_path, fingerprint, candidates, clips)
    assert restored["items"]["clip-1"]["completed"] is True


def test_export_does_not_mark_non_mp4_as_completed(tmp_path, monkeypatch):
    from ai_clip_factory import export_checkpoint
    from ai_clip_factory.media import MediaError

    source = tmp_path / "source.mp4"
    source.write_bytes(b"source")
    clips = tmp_path / "Clips"
    checkpoint_path = tmp_path / "Settings" / "export_checkpoint.json"
    candidates = _candidates()
    fingerprint = export_fingerprint(source, "Высокое", candidates)
    checkpoint = load_or_create_checkpoint(checkpoint_path, fingerprint, candidates, clips)
    output = clips / checkpoint["items"]["clip-1"]["filename"]
    output.write_bytes(b"not an mp4")
    monkeypatch.setattr(export_checkpoint, "probe_video", lambda path: (_ for _ in ()).throw(MediaError("bad mp4")))

    assert not export_output_is_ready(checkpoint_path, checkpoint, "clip-1", clips)
    assert checkpoint["items"]["clip-1"]["completed"] is False
