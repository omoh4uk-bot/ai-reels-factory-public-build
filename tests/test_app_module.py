def test_main_window_module_imports_with_semantic_controls() -> None:
    from ai_reels_factory.app import MainWindow

    assert callable(MainWindow)
