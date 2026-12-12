"""Download licensed offline model assets for release packaging.

Run only on a build machine with internet access. The installed application itself
uses the resulting local files and does not download models.
"""
from __future__ import annotations

import argparse
import shutil
from pathlib import Path

from huggingface_hub import hf_hub_download, snapshot_download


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


def prepare_models(destination: Path) -> None:
    destination = Path(destination)
    whisper_root = destination / "whisper"
    qwen_root = destination / "qwen"
    whisper_root.mkdir(parents=True, exist_ok=True)
    qwen_root.mkdir(parents=True, exist_ok=True)

    for name, repo_id in WHISPER_MODELS.items():
        target = whisper_root / name
        snapshot_download(
            repo_id=repo_id,
            local_dir=str(target),
            allow_patterns=["config.json", "model.bin", "tokenizer.json", "vocabulary.txt", "README.md", "LICENSE*", "COPYING*", "NOTICE*"],
        )

    for repo_id, (source_name, target_name) in QWEN_MODELS.items():
        downloaded = Path(hf_hub_download(
            repo_id=repo_id,
            filename=source_name,
            local_dir=str(qwen_root),
        ))
        target = qwen_root / target_name
        if downloaded.resolve() != target.resolve():
            shutil.copy2(downloaded, target)
        license_file = hf_hub_download(repo_id=repo_id, filename="LICENSE", local_dir=str(qwen_root))
        license_target = qwen_root / f"{target_name}.LICENSE"
        if Path(license_file).resolve() != license_target.resolve():
            shutil.copy2(license_file, license_target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--destination", type=Path, default=Path("resources/models"))
    args = parser.parse_args()
    prepare_models(args.destination)
