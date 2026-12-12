import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication
import ai_clip_factory.app as app_module


def test_main_window_constructs_without_manual_setup(tmp_path, monkeypatch):
    monkeypatch.setattr(app_module, "DEFAULT_ROOT", tmp_path)
    application = QApplication.instance() or QApplication([])
    window = app_module.MainWindow()
    assert window.windowTitle() == "AI Clip Factory"
    assert window.project_list.count() == 0
    window.close()
    application.processEvents()
