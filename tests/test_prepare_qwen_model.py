import hashlib
import sys
from types import SimpleNamespace

from tools import prepare_qwen_model


def test_prepare_model_downloads_and_verifies_exact_gguf(tmp_path, monkeypatch) -> None:
    payload = b"verified-local-qwen-model"
    expected = hashlib.sha256(payload).hexdigest()
    destination = tmp_path / "models" / prepare_qwen_model.DIRECTORY_NAME
    destination.mkdir(parents=True)
    model_path = destination / prepare_qwen_model.FILENAME

    def fake_download(*, repo_id, filename, local_dir):
        assert repo_id == prepare_qwen_model.REPOSITORY
        path = destination / filename
        if filename == prepare_qwen_model.FILENAME:
            path.write_bytes(payload)
        elif filename == "LICENSE":
            path.write_text("test model license", encoding="utf-8")
        else:
            raise AssertionError(f"Unexpected model asset: {filename}")
        return str(path)

    monkeypatch.setitem(
        sys.modules, "huggingface_hub",
        SimpleNamespace(hf_hub_download=fake_download),
    )
    monkeypatch.setattr(prepare_qwen_model, "MINIMUM_SIZE_BYTES", 1)
    monkeypatch.setattr(prepare_qwen_model, "EXPECTED_SHA256", expected)

    result = prepare_qwen_model.prepare_model(tmp_path)

    assert result == model_path
    assert result.read_bytes() == payload
    assert (destination / "LICENSE").read_text(encoding="utf-8") == "test model license"


def test_prepare_model_rejects_hash_mismatch(tmp_path, monkeypatch) -> None:
    payload = b"not-the-approved-model"
    destination = tmp_path / "models" / prepare_qwen_model.DIRECTORY_NAME
    destination.mkdir(parents=True)

    def fake_download(*, repo_id, filename, local_dir):
        path = destination / filename
        if filename == prepare_qwen_model.FILENAME:
            path.write_bytes(payload)
        elif filename == "LICENSE":
            path.write_text("test model license", encoding="utf-8")
        else:
            raise AssertionError(f"Unexpected model asset: {filename}")
        return str(path)

    monkeypatch.setitem(
        sys.modules, "huggingface_hub",
        SimpleNamespace(hf_hub_download=fake_download),
    )
    monkeypatch.setattr(prepare_qwen_model, "MINIMUM_SIZE_BYTES", 1)
    monkeypatch.setattr(prepare_qwen_model, "EXPECTED_SHA256", "0" * 64)

    try:
        prepare_qwen_model.prepare_model(tmp_path)
    except RuntimeError as exc:
        assert "SHA256 mismatch" in str(exc)
    else:
        raise AssertionError("A model with the wrong SHA256 must be rejected")
