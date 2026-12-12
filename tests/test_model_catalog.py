from ai_clip_factory.model_catalog import ModelCatalog


def test_custom_model_add_and_remove(tmp_path):
    bundled = tmp_path / "bundle"
    user = tmp_path / "user"
    source = tmp_path / "external.gguf"
    source.write_bytes(b"test-model")
    catalog = ModelCatalog(bundled, user)
    added = catalog.add_qwen_model(source)
    assert not added.built_in
    assert added.path.read_bytes() == b"test-model"
    catalog.remove_custom_model(added)
    assert not added.path.exists()


def test_builtin_models_are_protected(tmp_path):
    bundled = tmp_path / "bundle"
    qwen = bundled / "qwen"
    qwen.mkdir(parents=True)
    (qwen / "qwen2.5-1.5b-instruct.gguf").write_bytes(b"builtin")
    catalog = ModelCatalog(bundled, tmp_path / "user")
    entry = catalog.qwen_models()[0]
    assert entry.built_in
    try:
        catalog.remove_custom_model(entry)
    except ValueError:
        pass
    else:
        raise AssertionError("Built-in model removal must be rejected")
