import json
import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication
import ai_clip_factory.app as app_module


def test_main_window_constructs_without_manual_setup(tmp_path, monkeypatch):
    monkeypatch.setattr(app_module, "DEFAULT_ROOT", tmp_path)
    (tmp_path / "app_settings.json").write_text(json.dumps({"first_run_completed": True}), encoding="utf-8")
    application = QApplication.instance() or QApplication([])
    window = app_module.MainWindow()
    assert window.windowTitle() == "AI Clip Factory"
    assert window.project_list.count() == 0
    window.close()
    application.processEvents()



def test_analysis_progress_shows_percentage_and_eta(tmp_path, monkeypatch):
    monkeypatch.setattr(app_module, "DEFAULT_ROOT", tmp_path)
    (tmp_path / "app_settings.json").write_text(json.dumps({"first_run_completed": True}), encoding="utf-8")
    application = QApplication.instance() or QApplication([])
    window = app_module.MainWindow()
    window._task_kind = "analysis"
    window._task_total_duration = 100.0
    window._task_started_at = time.monotonic() - 10
    window._handle_progress("Распознано до 50 сек.")
    assert window.progress.value() == 35
    assert "осталось около" in window.status.text()
    window.close()
    application.processEvents()
