"""Prepare offline Whisper model folders for the Windows installer.

Run only in the connected build environment. The installed application uses
these files locally and never downloads model assets during transcription.
"""

from __future__ import annotations

import argparse
from pathlib import Path

MODELS = {
    "tiny": ("Systran/faster-whisper-tiny", "whisper-tiny"),
    "base": ("Systran/faster-whisper-base", "whisper-base"),
    "small": ("Systran/faster-whisper-small", "whisper-small"),
}
SUPPORTED_MODELS = tuple(MODELS)
ALLOW_PATTERNS = [
    "config.json",
    "model.bin",
    "tokenizer.json",
    "vocabulary.txt",
    "preprocessor_config.json",
]
REQUIRED_FILES = ("model.bin", "config.json", "tokenizer.json", "vocabulary.txt")


def prepare_models(names: list[str], output_root: Path) -> list[Path]:
    # Validate the full request before importing/downloading anything.
    unsupported = [name for name in names if name not in MODELS]
    if unsupported:
        raise ValueError(f"Unsupported model: {', '.join(unsupported)}")

    try:
        from huggingface_hub import snapshot_download
    except ImportError as exc:
        raise RuntimeError(
            "huggingface_hub is required only in the connected build environment"
        ) from exc

    output_root.mkdir(parents=True, exist_ok=True)
    prepared: list[Path] = []
    for name in names:
        repository, directory_name = MODELS[name]
        destination = output_root / "models" / directory_name
        destination.mkdir(parents=True, exist_ok=True)
        snapshot_download(
            repo_id=repository,
            local_dir=str(destination),
            allow_patterns=ALLOW_PATTERNS,
        )
        missing = [item for item in REQUIRED_FILES if not (destination / item).is_file()]
        if missing:
            raise RuntimeError(
                f"Model {name} is incomplete; missing: {', '.join(missing)}"
            )
        prepared.append(destination)
        print(f"Prepared {name}: {destination}")
    return prepared


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--models", nargs="+", choices=SUPPORTED_MODELS, default=["tiny", "base"],
        help="Multilingual Whisper models to include in the offline installer.",
    )
    parser.add_argument(
        "--output", type=Path, default=Path("build/resources"),
        help="Resource root; model folders are created under resources/models.",
    )
    args = parser.parse_args()
    prepare_models(args.models, args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
