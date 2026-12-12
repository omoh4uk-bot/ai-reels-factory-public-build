"""Russian-language desktop shell and analysis workflow."""
from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
    QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget, QMainWindow,
    QMessageBox, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout,
    QWidget, QAbstractItemView,
)

from ai_clip_factory.analysis_worker import AnalysisWorker
from ai_clip_factory.media import MediaError, probe_video, validate_source
from ai_clip_factory.project_store import ProjectStore

DEFAULT_ROOT = Path(r"D:\AI Clip Factory Projects")
MODELS_ROOT = Path.home() / "AppData" / "Local" / "AI Clip Factory" / "Models"


class NewProjectDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Новый проект")
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("Название проекта")
        layout = QFormLayout(self)
        layout.addRow("Название:", self.name_edit)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    @property
    def project_name(self) -> str:
        return self.name_edit.text().strip()


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("AI Clip Factory")
        self.resize(1360, 900)
        self.store = ProjectStore(self._project_root())
        self.current_project = None
        self.analysis_worker = None
        self._loading_table = False

        self.project_list = QListWidget()
        self.project_list.currentRowChanged.connect(self._select_project)
        self.status = QLabel("Создайте проект или выберите существующий.")
        self.source_label = QLabel("Исходное видео не выбрано")
        self.source_label.setWordWrap(True)

        create_button = QPushButton("Создать проект")
        create_button.clicked.connect(self._create_project)
        import_button = QPushButton("Добавить видео")
        import_button.clicked.connect(self._import_video)
        self.analyze_button = QPushButton("Анализировать")
        self.analyze_button.setEnabled(False)
        self.analyze_button.clicked.connect(self._start_analysis)
        self.stop_button = QPushButton("Стоп")
        self.stop_button.setEnabled(False)
        self.stop_button.clicked.connect(self._stop_analysis)
        self.cut_button = QPushButton("Нарезать выбранные")
        self.cut_button.setEnabled(False)

        self.candidate_table = QTableWidget(0, 6)
        self.candidate_table.setHorizontalHeaderLabels(
            ["Выбрать", "Название", "Начало, сек", "Конец, сек", "Длительность", "Рекомендация"]
        )
        self.candidate_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.candidate_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.candidate_table.itemChanged.connect(self._candidate_changed)

        left = QVBoxLayout()
        left.addWidget(QLabel("ПРОЕКТЫ"))
        left.addWidget(self.project_list, 1)
        left.addWidget(create_button)
        left.addWidget(import_button)

        workspace = QVBoxLayout()
        workspace.addWidget(QLabel("РАБОЧАЯ ОБЛАСТЬ"))
        workspace.addWidget(self.source_label)
        player_placeholder = QLabel("Вертикальный предпросмотр видео")
        player_placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
        player_placeholder.setMinimumSize(300, 300)
        player_placeholder.setMaximumHeight(380)
        player_placeholder.setStyleSheet("background:#202020;color:#aaaaaa;border:1px solid #444;border-radius:8px;")
        workspace.addWidget(player_placeholder)
        workspace.addWidget(QLabel("НАЙДЕННЫЕ ФРАГМЕНТЫ"))
        workspace.addWidget(self.candidate_table, 1)
        actions = QHBoxLayout()
        actions.addWidget(self.analyze_button)
        actions.addWidget(self.stop_button)
        actions.addWidget(self.cut_button)
        workspace.addLayout(actions)
        workspace.addWidget(self.status)

        root = QHBoxLayout()
        root.addLayout(left, 1)
        root.addLayout(workspace, 4)
        container = QWidget()
        container.setLayout(root)
        self.setCentralWidget(container)
        self.setStyleSheet("""
            QMainWindow,QWidget { background:#292929;color:#eeeeee;font-size:14px; }
            QPushButton { background:#e6b800;color:#171717;padding:9px 14px;border:0;border-radius:5px;font-weight:600; }
            QPushButton:disabled { background:#555555;color:#999999; }
            QListWidget,QLineEdit,QTableWidget { background:#1d1d1d;border:1px solid #555;padding:5px; }
            QHeaderView::section { background:#383838;padding:6px;border:0; }
        """)
        self._refresh_projects()

    def _project_root(self) -> Path:
        try:
            DEFAULT_ROOT.mkdir(parents=True, exist_ok=True)
            return DEFAULT_ROOT
        except OSError:
            QMessageBox.warning(
                self, "Папка проектов",
                "Папка D:\\AI Clip Factory Projects недоступна. Выберите другую папку."
            )
            chosen = QFileDialog.getExistingDirectory(self, "Папка проектов", str(Path.home()))
            root = Path(chosen) if chosen else Path.home() / "AI Clip Factory Projects"
            root.mkdir(parents=True, exist_ok=True)
            return root

    def _refresh_projects(self):
        self.project_list.blockSignals(True)
        self.project_list.clear()
        projects = self.store.list_projects()
        for project in projects:
            self.project_list.addItem(project.name)
        self.project_list.blockSignals(False)
        if projects:
            self.project_list.setCurrentRow(0)
        else:
            self.current_project = None
            self._update_workspace()

    def _select_project(self, row: int):
        projects = self.store.list_projects()
        self.current_project = projects[row] if 0 <= row < len(projects) else None
        self._update_workspace()

    def _update_workspace(self):
        project = self.current_project
        self.source_label.setText(
            str(project.source_video) if project and project.source_video else "Исходное видео не выбрано"
        )
        self.analyze_button.setEnabled(bool(project and project.source_video) and not self._analysis_running())
        self.cut_button.setEnabled(False)
        self._populate_candidates()
        self.status.setText(f"Проект: {project.name}" if project else "Создайте проект или выберите существующий.")

    def _analysis_running(self) -> bool:
        return self.analysis_worker is not None and self.analysis_worker.isRunning()

    def _create_project(self):
        dialog = NewProjectDialog(self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            project = self.store.create(dialog.project_name)
        except (OSError, ValueError) as exc:
            QMessageBox.critical(self, "Не удалось создать проект", str(exc))
            return
        self._refresh_projects()
        self.status.setText(f"Создан проект «{project.name}».")

    def _import_video(self):
        if not self.current_project:
            QMessageBox.information(self, "Сначала создайте проект", "Выберите или создайте проект.")
            return
        path, _ = QFileDialog.getOpenFileName(
            self, "Выберите вертикальное видео", "",
            "Видео (*.mp4 *.mov *.m4v *.mkv);;Все файлы (*.*)"
        )
        if not path:
            return
        try:
            info = probe_video(Path(path))
            validate_source(info)
            destination = self.store.import_source(self.current_project, Path(path))
        except (MediaError, OSError) as exc:
            QMessageBox.warning(self, "Видео не добавлено", str(exc))
            return
        self.current_project.source_video = destination
        self._update_workspace()
        self.status.setText(f"Видео добавлено: {info.width}×{info.height}, {info.fps:.2f} FPS.")

    def _start_analysis(self):
        if not self.current_project or not self.current_project.source_video:
            return
        if self._analysis_running():
            return
        self.analysis_worker = AnalysisWorker(self.current_project, MODELS_ROOT, self)
        self.analysis_worker.progress.connect(self.status.setText)
        self.analysis_worker.completed.connect(self._analysis_completed)
        self.analysis_worker.failed.connect(self._analysis_failed)
        self.analysis_worker.stopped.connect(self._analysis_stopped)
        self.analysis_worker.finished.connect(self._analysis_finished)
        self.analyze_button.setEnabled(False)
        self.stop_button.setEnabled(True)
        self.status.setText("Подготовка локальных моделей…")
        self.analysis_worker.start()

    def _stop_analysis(self):
        if self._analysis_running():
            self.analysis_worker.stop()
            self.status.setText("Останавливаю операцию…")

    def _analysis_completed(self, candidates):
        self.current_project.candidates = candidates
        self.store.save(self.current_project)
        self._populate_candidates()
        self.status.setText(f"Анализ завершён. Найдено фрагментов: {len(candidates)}.")
        QMessageBox.information(self, "Анализ завершён", f"Найдено фрагментов: {len(candidates)}.")

    def _analysis_failed(self, message: str):
        self.status.setText("Ошибка анализа.")
        QMessageBox.critical(self, "Не удалось выполнить анализ", message)

    def _analysis_stopped(self):
        self.status.setText("Операция остановлена. Сохранённые данные проекта сохранены.")

    def _analysis_finished(self):
        self.stop_button.setEnabled(False)
        self.analyze_button.setEnabled(bool(self.current_project and self.current_project.source_video))
        self.analysis_worker = None

    def _populate_candidates(self):
        self._loading_table = True
        self.candidate_table.setRowCount(0)
        if self.current_project:
            for candidate in self.current_project.candidates:
                row = self.candidate_table.rowCount()
                self.candidate_table.insertRow(row)
                selected = QTableWidgetItem("")
                selected.setFlags(selected.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                selected.setCheckState(Qt.CheckState.Checked if candidate.selected else Qt.CheckState.Unchecked)
                self.candidate_table.setItem(row, 0, selected)
                values = [
                    candidate.title, f"{candidate.start:.2f}", f"{candidate.end:.2f}",
                    f"{candidate.duration:.2f}", "Рекомендуется" if candidate.recommended else "",
                ]
                for column, value in enumerate(values, start=1):
                    item = QTableWidgetItem(value)
                    if column in (4, 5):
                        item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                    self.candidate_table.setItem(row, column, item)
        self._loading_table = False
        self.cut_button.setEnabled(bool(self.current_project and any(c.selected for c in self.current_project.candidates)))

    def _candidate_changed(self, item: QTableWidgetItem):
        if self._loading_table or not self.current_project:
            return
        row = item.row()
        if row >= len(self.current_project.candidates):
            return
        candidate = self.current_project.candidates[row]
        try:
            if item.column() == 0:
                candidate.selected = item.checkState() == Qt.CheckState.Checked
            elif item.column() == 1:
                candidate.title = item.text().strip() or "Фрагмент"
            elif item.column() == 2:
                candidate.start = max(0.0, float(item.text().replace(",", ".")))
            elif item.column() == 3:
                candidate.end = max(candidate.start, float(item.text().replace(",", ".")))
        except ValueError:
            self.status.setText("Проверьте введённые границы фрагмента.")
            self._populate_candidates()
            return
        self.store.save(self.current_project)
        self._populate_candidates()


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("AI Clip Factory")
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
