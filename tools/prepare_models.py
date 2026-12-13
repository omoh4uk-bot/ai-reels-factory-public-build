"""Download pinned offline model assets and record their immutable source revisions.

Run only on a build machine with internet access. The installed application itself
uses the resulting local files and does not download models.
"""
from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

from huggingface_hub import hf_hub_download, model_info, snapshot_download


WHISPER_MODELS = {
    "tiny": "Systran/faster-whisper-tiny",
    "base": "Systran/faster-whisper-base",
    "small": "Systran/faster-whisper-small",
}
QWEN_MODELS = {
    "Qwen/Qwen2.5-1.5B-Instruct-GGUF": (
        "qwen2.5-1.5b-instruct-q4_k_m.gguf",
        "qwen2.5-1.5b-instruct.gguf",
    ),
    "Qwen/Qwen2.5-3B-Instruct-GGUF": (
        "qwen2.5-3b-instruct-q4_k_m.gguf",
        "qwen2.5-3b-instruct.gguf",
    ),
}


def _revision(repo_id: str) -> str:
    revision = model_info(repo_id).sha
    if not revision:
        raise RuntimeError(f"Не удалось определить неизменяемую ревизию модели: {repo_id}")
    return revision


def _remove_download_metadata(root: Path) -> None:
    """Remove Hugging Face local_dir bookkeeping; model payloads remain untouched."""
    cache_dirs = sorted(root.rglob(".cache"), key=lambda path: len(path.parts), reverse=True)
    for cache_dir in cache_dirs:
        shutil.rmtree(cache_dir)


def prepare_models(destination: Path) -> None:
    destination = Path(destination)
    whisper_root = destination / "whisper"
    qwen_root = destination / "qwen"
    whisper_root.mkdir(parents=True, exist_ok=True)
    qwen_root.mkdir(parents=True, exist_ok=True)
    manifest: dict[str, dict[str, str]] = {"whisper": {}, "qwen": {}}

    for name, repo_id in WHISPER_MODELS.items():
        target = whisper_root / name
        revision = _revision(repo_id)
        snapshot_download(
            repo_id=repo_id,
            revision=revision,
            local_dir=str(target),
            allow_patterns=[
                "config.json", "model.bin", "tokenizer.json", "vocabulary.txt",
                "README.md", "LICENSE*", "COPYING*", "NOTICE*",
            ],
        )
        manifest["whisper"][name] = {"repository": repo_id, "revision": revision}

    for repo_id, (source_name, target_name) in QWEN_MODELS.items():
        revision = _revision(repo_id)
        downloaded = Path(hf_hub_download(
            repo_id=repo_id,
            revision=revision,
            filename=source_name,
            local_dir=str(qwen_root),
        ))
        target = qwen_root / target_name
        if downloaded.resolve() != target.resolve():
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists():
                target.unlink()
            shutil.move(str(downloaded), str(target))
        license_file = hf_hub_download(
            repo_id=repo_id, revision=revision, filename="LICENSE", local_dir=str(qwen_root)
        )
        license_target = qwen_root / f"{target_name}.LICENSE"
        if Path(license_file).resolve() != license_target.resolve():
            shutil.copy2(license_file, license_target)
        manifest["qwen"][target_name] = {"repository": repo_id, "revision": revision}

    # Local-dir downloads create hidden bookkeeping files that are not runtime assets.
    _remove_download_metadata(destination)

    manifest_path = destination / "MODEL_SOURCES.json"
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--destination", type=Path, default=Path("resources/models"))
    args = parser.parse_args()
    prepare_models(args.destination)
