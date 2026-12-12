"""Durable per-clip export plan and completion checkpoint."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from ai_clip_factory.media import MediaError, probe_video
from ai_clip_factory.persistence import atomic_write_text


def export_fingerprint(source: Path, quality: str, candidates: list[dict]) -> str:
    source = Path(source)
    stat = source.stat()
    payload = {
        "version": 2,
        "source": [str(source.resolve()), stat.st_size, stat.st_mtime_ns],
        "quality": quality,
        "candidates": candidates,
    }
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def load_or_create_checkpoint(
    path: Path,
    fingerprint: str,
    candidates: list[dict],
    clips_folder: Path,
) -> dict:
    path = Path(path)
    expected_ids = [x["id"] for x in candidates]
    expected_specs = {x["id"]: {"start": x["start"], "end": x["end"]} for x in candidates}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        items = data.get("items", {})
        valid_items = (
            isinstance(items, dict)
            and set(items) == set(expected_ids)
            and all(
                isinstance(item, dict)
                and isinstance(item.get("filename"), str)
                and Path(item["filename"]).name == item["filename"]
                and item["filename"].lower().endswith(".mp4")
                and isinstance(item.get("completed"), bool)
                for item in items.values()
            )
        )
        if (
            data.get("version") == 2
            and data.get("fingerprint") == fingerprint
            and data.get("candidate_ids") == expected_ids
            and data.get("candidate_specs") == expected_specs
            and valid_items
        ):
            return data
    except (OSError, ValueError, TypeError, KeyError):
        pass

    clips_folder = Path(clips_folder)
    clips_folder.mkdir(parents=True, exist_ok=True)
    items = {}
    reserved = set()
    for candidate in candidates:
        title = "".join(
            ch if ch not in '<>:"/\\|?*' else "_"
            for ch in (candidate["title"].strip() or "Фрагмент")
        )
        stem = title[:70].strip(" .") or "Фрагмент"
        filename = f"{stem}.mp4"
        suffix = 1
        while filename in reserved or (clips_folder / filename).exists():
            filename = f"{stem}_{suffix:02d}.mp4"
            suffix += 1
        reserved.add(filename)
        items[candidate["id"]] = {"filename": filename, "completed": False}

    data = {
        "version": 2,
        "fingerprint": fingerprint,
        "candidate_ids": expected_ids,
        "candidate_specs": expected_specs,
        "items": items,
    }
    atomic_write_text(path, json.dumps(data, ensure_ascii=False, indent=2))
    return data


def mark_export_completed(path: Path, checkpoint: dict, candidate_id: str) -> None:
    checkpoint["items"][candidate_id]["completed"] = True
    atomic_write_text(Path(path), json.dumps(checkpoint, ensure_ascii=False, indent=2))


def export_output_is_ready(
    checkpoint_path: Path, checkpoint: dict, candidate_id: str, clips_folder: Path
) -> bool:
    """Recognize a completed atomic output even if the process died before checkpoint update."""
    entry = checkpoint["items"][candidate_id]
    output = Path(clips_folder) / entry["filename"]
    if not output.is_file() or output.stat().st_size <= 0:
        return False
    try:
        info = probe_video(output)
    except (MediaError, OSError, ValueError):
        return False
    spec = checkpoint["candidate_specs"][candidate_id]
    expected_duration = float(spec["end"]) - float(spec["start"])
    if info.video_codec != "h264" or info.duration <= 0:
        return False
    if abs(info.duration - expected_duration) > max(2.0, expected_duration * 0.05):
        return False
    if not entry["completed"]:
        mark_export_completed(checkpoint_path, checkpoint, candidate_id)
    return True
