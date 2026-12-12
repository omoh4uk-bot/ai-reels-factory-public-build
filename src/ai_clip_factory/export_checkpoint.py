"""Durable per-clip export plan and completion checkpoint."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from ai_clip_factory.persistence import atomic_write_text


def export_fingerprint(source: Path, quality: str, candidates: list[dict]) -> str:
    source = Path(source)
    stat = source.stat()
    payload = {
        "version": 1,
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
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("fingerprint") == fingerprint and data.get("candidate_ids") == [x["id"] for x in candidates]:
            if all(isinstance(item.get("filename"), str) for item in data.get("items", {}).values()):
                return data
    except (OSError, ValueError, TypeError, KeyError):
        pass

    clips_folder = Path(clips_folder)
    clips_folder.mkdir(parents=True, exist_ok=True)
    items = {}
    reserved = set()
    for candidate in candidates:
        title = "".join(ch if ch not in '<>:"/\\\\|?*' else "_" for ch in (candidate["title"].strip() or "Фрагмент"))
        stem = title[:70].strip(" .") or "Фрагмент"
        filename = f"{stem}.mp4"
        suffix = 1
        while filename in reserved or (clips_folder / filename).exists():
            filename = f"{stem}_{suffix:02d}.mp4"
            suffix += 1
        reserved.add(filename)
        items[candidate["id"]] = {"filename": filename, "completed": False}

    data = {
        "version": 1,
        "fingerprint": fingerprint,
        "candidate_ids": [x["id"] for x in candidates],
        "items": items,
    }
    atomic_write_text(path, json.dumps(data, ensure_ascii=False, indent=2))
    return data


def mark_export_completed(path: Path, checkpoint: dict, candidate_id: str) -> None:
    checkpoint["items"][candidate_id]["completed"] = True
    atomic_write_text(Path(path), json.dumps(checkpoint, ensure_ascii=False, indent=2))
