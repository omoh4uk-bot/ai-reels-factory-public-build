from PySide6.QtWidgets import QApplication

from ai_reels_factory import app as desktop_app


def test_main_window_initializes_with_semantic_controls(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setattr(
        desktop_app,
        "resolve_projects_root",
        lambda _fallback: (tmp_path, True),
    )
    monkeypatch.setattr(
        desktop_app.QMessageBox,
        "warning",
        lambda *args, **kwargs: desktop_app.QMessageBox.StandardButton.Ok,
    )
    monkeypatch.setattr(
        desktop_app.QFileDialog,
        "getExistingDirectory",
        lambda *args, **kwargs: str(tmp_path),
    )
    monkeypatch.setattr(desktop_app, "has_low_disk_space", lambda _path: False)
    application = QApplication.instance() or QApplication([])
    window = desktop_app.MainWindow()

    try:
        assert window.windowTitle() == "AI Reels Factory"
        assert window.semantic_model_combo.count() == 2
        assert window.semantic_model_combo.currentData() == "qwen2.5-1.5b"
        assert window.analyze_button.text() == "Найти фрагменты"
        assert not window.analyze_button.isEnabled()
        assert window.segment_table.rowCount() == 0
        assert window.subtitle_style_combo.count() == 3
        assert window.subtitle_style_combo.currentData() == "soft_yellow_outline"
        assert window.variant_editor.table.rowCount() == 0
        assert not window.variant_editor.create_button.isEnabled()
    finally:
        window.close()
        application.processEvents()

def test_export_button_tracks_explicit_revision_selection(tmp_path, monkeypatch) -> None:
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QListWidgetItem

    from ai_reels_factory.variants import SegmentVariants, VariantKind

    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setattr(
        desktop_app, "resolve_projects_root", lambda _fallback: (tmp_path, True)
    )
    monkeypatch.setattr(desktop_app, "has_low_disk_space", lambda _path: False)
    monkeypatch.setattr(
        desktop_app.QMessageBox,
        "warning",
        lambda *args, **kwargs: desktop_app.QMessageBox.StandardButton.Ok,
    )
    application = QApplication.instance() or QApplication([])
    window = desktop_app.MainWindow()
    try:
        project_item = QListWidgetItem("Project")
        project_item.setData(Qt.ItemDataRole.UserRole, "project-1")
        window.projects_list.addItem(project_item)
        window.projects_list.setCurrentItem(project_item)
        window.current_video_path = str(tmp_path / "source.mp4")
        monkeypatch.setattr(window.store, "save_segment_variants", lambda *_args: None)

        variants = SegmentVariants(segment_id="segment-1")
        revision = variants.add_revision(
            VariantKind.ORIGINAL, "2026-12-11T12:00:00+00:00"
        )
        window._on_variants_changed(variants.to_dict())
        assert not window.export_variants_button.isEnabled()

        variants.select_for_export([revision.id])
        window._on_variants_changed(variants.to_dict())
        assert not window.export_variants_button.isEnabled()

        from ai_reels_factory.segments import SegmentCandidate, SegmentCollection

        segment = SegmentCandidate(
            id="segment-1",
            source_duration_seconds=30,
            suggested_start_seconds=2,
            suggested_end_seconds=9,
            title="Test",
        )
        collection = SegmentCollection(source_duration_seconds=30, segments=[segment])
        window.segment_table.set_segments(collection)
        window.segment_table.setCurrentCell(0, 0)
        window._on_variants_changed(variants.to_dict())
        assert window.export_variants_button.isEnabled()

        mismatched = SegmentVariants(segment_id="another-segment")
        mismatched_revision = mismatched.add_revision(
            VariantKind.ORIGINAL, "2026-12-11T12:05:00+00:00"
        )
        mismatched.select_for_export([mismatched_revision.id])
        window._on_variants_changed(mismatched.to_dict())
        assert not window.export_variants_button.isEnabled()

        variants.select_for_export([])
        window._on_variants_changed(variants.to_dict())
        assert not window.export_variants_button.isEnabled()
    finally:
        window.close()
        application.processEvents()



def test_switching_projects_restores_each_segments_variant_history_and_subtitle_style(
    tmp_path, monkeypatch
) -> None:
    from PySide6.QtCore import Qt
    from ai_reels_factory.segments import SegmentCandidate, SegmentCollection
    from ai_reels_factory.subtitles import SubtitleSettings, SubtitleStyle
    from ai_reels_factory.variants import SegmentVariants, VariantKind

    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setattr(
        desktop_app, "resolve_projects_root", lambda _fallback: (tmp_path, True)
    )
    monkeypatch.setattr(desktop_app, "has_low_disk_space", lambda _path: False)
    monkeypatch.setattr(
        desktop_app.QMessageBox,
        "warning",
        lambda *args, **kwargs: desktop_app.QMessageBox.StandardButton.Ok,
    )
    application = QApplication.instance() or QApplication([])
    window = desktop_app.MainWindow()
    try:
        first = window.store.create_project("Первый", tmp_path / "first.mp4")
        second = window.store.create_project("Второй", tmp_path / "second.mp4")

        first_segment = SegmentCandidate(
            id="first-segment",
            source_duration_seconds=40,
            suggested_start_seconds=2,
            suggested_end_seconds=12,
            title="Первый фрагмент",
        )
        second_segment = SegmentCandidate(
            id="second-segment",
            source_duration_seconds=50,
            suggested_start_seconds=5,
            suggested_end_seconds=18,
            title="Второй фрагмент",
        )
        window.store.save_segments(
            first["id"],
            SegmentCollection(source_duration_seconds=40, segments=[first_segment]),
        )
        window.store.save_segments(
            second["id"],
            SegmentCollection(source_duration_seconds=50, segments=[second_segment]),
        )

        first_variants = SegmentVariants(segment_id=first_segment.id)
        first_revision = first_variants.add_revision(
            VariantKind.ORIGINAL, "2026-12-11T12:00:00+00:00"
        )
        first_variants.select_for_export([first_revision.id])
        window.store.save_segment_variants(first["id"], first_variants)

        second_variants = SegmentVariants(segment_id=second_segment.id)
        second_revision = second_variants.add_revision(
            VariantKind.SHORTENED, "2026-12-11T12:01:00+00:00"
        )
        second_variants.select_for_export([second_revision.id])
        window.store.save_segment_variants(second["id"], second_variants)

        first_state = window.store.get_project(first["id"])["state"]
        first_state["subtitle_settings"] = SubtitleSettings(
            style=SubtitleStyle.WHITE_SHADOW
        ).to_dict()
        window.store.save_state(first["id"], first_state)
        second_state = window.store.get_project(second["id"])["state"]
        second_state["subtitle_settings"] = SubtitleSettings(
            style=SubtitleStyle.WHITE_OUTLINE
        ).to_dict()
        window.store.save_state(second["id"], second_state)

        window._refresh_projects(first["id"])
        assert window.variant_editor.variants().segment_id == first_segment.id
        assert window.variant_editor.variants().selected_revision_ids == [
            first_revision.id
        ]
        assert window.variant_editor.table.item(0, 0).text() == "Оригинал"
        assert window.subtitle_style_combo.currentData() == SubtitleStyle.WHITE_SHADOW.value

        window._refresh_projects(second["id"])
        assert window.variant_editor.variants().segment_id == second_segment.id
        assert window.variant_editor.variants().selected_revision_ids == [
            second_revision.id
        ]
        assert window.variant_editor.table.item(0, 0).text() == "Сокращённые паузы"
        assert window.subtitle_style_combo.currentData() == SubtitleStyle.WHITE_OUTLINE.value

        window._refresh_projects(first["id"])
        assert window.variant_editor.variants().selected_revision_ids == [
            first_revision.id
        ]
        assert window.subtitle_style_combo.currentData() == SubtitleStyle.WHITE_SHADOW.value
    finally:
        window.close()
        application.processEvents()
