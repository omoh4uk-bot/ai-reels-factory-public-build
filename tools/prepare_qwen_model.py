"""Prepare the default offline Qwen GGUF model in a connected build environment."""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

REPOSITORY = "Qwen/Qwen2.5-1.5B-Instruct-GGUF"
FILENAME = "qwen2.5-1.5b-instruct-q4_k_m.gguf"
DIRECTORY_NAME = "qwen2.5-1.5b-instruct"
EXPECTED_SHA256 = "6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e"
MINIMUM_SIZE_BYTES = 1_000_000_000


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def prepare_model(output_root: Path) -> Path:
    try:
        from huggingface_hub import hf_hub_download
    except ImportError as exc:
        raise RuntimeError(
            "huggingface_hub is required only in the connected build environment"
        ) from exc

    destination = output_root / "models" / DIRECTORY_NAME
    destination.mkdir(parents=True, exist_ok=True)
    downloaded = Path(
        hf_hub_download(
            repo_id=REPOSITORY,
            filename=FILENAME,
            local_dir=str(destination),
        )
    )
    license_download = Path(
        hf_hub_download(
            repo_id=REPOSITORY,
            filename="LICENSE",
            local_dir=str(destination),
        )
    )
    license_path = destination / "LICENSE"
    if license_download.is_file() and license_download != license_path:
        license_path.write_bytes(license_download.read_bytes())
    if not license_path.is_file():
        raise RuntimeError("The Qwen model LICENSE file was not downloaded")
    model_path = destination / FILENAME
    if downloaded != model_path and downloaded.is_file() and not model_path.exists():
        model_path.write_bytes(downloaded.read_bytes())
    if not model_path.is_file():
        raise RuntimeError(f"Qwen model download did not produce {model_path}")
    size = model_path.stat().st_size
    if size < MINIMUM_SIZE_BYTES:
        raise RuntimeError(f"Qwen GGUF file is unexpectedly small: {size} bytes")
    actual_sha256 = sha256_file(model_path)
    if actual_sha256.lower() != EXPECTED_SHA256:
        raise RuntimeError(
            "Qwen GGUF SHA256 mismatch: "
            f"expected {EXPECTED_SHA256}, got {actual_sha256}"
        )
    print(f"Prepared Qwen 1.5B Q4_K_M: {model_path} ({size:,} bytes)")
    return model_path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output", type=Path, default=Path("build/resources"),
        help="Resource root; the model is stored below resources/models.",
    )
    args = parser.parse_args()
    prepare_model(args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
