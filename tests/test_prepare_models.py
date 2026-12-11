import importlib.util
from pathlib import Path


SCRIPT = Path(__file__).parents[1] / "tools" / "prepare_whisper_models.py"


def load_script():
    spec = importlib.util.spec_from_file_location("prepare_whisper_models", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


def test_only_supported_model_sizes_are_exposed():
    module = load_script()
    assert module.SUPPORTED_MODELS == ("tiny", "base", "small")


def test_prepare_rejects_unsupported_model_before_download(tmp_path):
    module = load_script()
    try:
        module.prepare_models(["large"], tmp_path)
    except ValueError as exc:
        assert "Unsupported model" in str(exc)
    else:
        raise AssertionError("Unsupported model was accepted")
