"""Russian-language desktop shell."""
from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
    QHBoxLayout, QLabel, QLineEdit, QListWidget, QMainWindow, QMessageBox,
    QPushButton, QVBoxLayout, QWidget,
)

from ai_clip_factory.media import MediaError, probe_video, validate_source
from ai_clip_factory.project_store import ProjectStore

DEFAULT_ROOT = Path(r"D:\AI Clip Factory Projects")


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
        self.resize(1280, 820)
        self.store = ProjectStore(self._project_root())
        self.current_project = None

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
        self.cut_button = QPushButton("Нарезать выбранные")
        self.cut_button.setEnabled(False)

        left = QVBoxLayout()
        left.addWidget(QLabel("ПРОЕКТЫ"))
        left.addWidget(self.project_list, 1)
        left.addWidget(create_button)
        left.addWidget(import_button)

        workspace = QVBoxLayout()
        workspace.addWidget(QLabel("РАБОЧАЯ ОБЛАСТЬ"))
        workspace.addWidget(self.source_label)
        player_placeholder = QLabel("Предпросмотр видео появится здесь")
        player_placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
        player_placeholder.setMinimumSize(360, 520)
        player_placeholder.setStyleSheet("background:#202020;color:#aaaaaa;border:1px solid #444;border-radius:8px;")
        workspace.addWidget(player_placeholder, 1)
        actions = QHBoxLayout()
        actions.addWidget(self.analyze_button)
        actions.addWidget(self.cut_button)
        workspace.addLayout(actions)
        workspace.addWidget(self.status)

        root = QHBoxLayout()
        root.addLayout(left, 1)
        root.addLayout(workspace, 3)
        container = QWidget()
        container.setLayout(root)
        self.setCentralWidget(container)
        self.setStyleSheet("""
            QMainWindow,QWidget { background:#292929;color:#eeeeee;font-size:14px; }
            QPushButton { background:#e6b800;color:#171717;padding:9px 14px;border:0;border-radius:5px;font-weight:600; }
            QPushButton:disabled { background:#555555;color:#999999; }
            QListWidget,QLineEdit { background:#1d1d1d;border:1px solid #555;padding:7px; }
        """)
        self._refresh_projects()

    def _project_root(self) -> Path:
        root = DEFAULT_ROOT
        try:
            root.mkdir(parents=True, exist_ok=True)
            return root
        except OSError:
            fallback = Path.home() / "AI Clip Factory Projects"
            fallback.mkdir(parents=True, exist_ok=True)
            QMessageBox.warning(self, "Папка проектов", f"Диск D: недоступен. Выбрана папка:\n{fallback}")
            return fallback

    def _refresh_projects(self):
        self.project_list.clear()
        for project in self.store.list_projects():
            self.project_list.addItem(project.name)
        if self.project_list.count():
            self.project_list.setCurrentRow(0)

    def _select_project(self, row: int):
        projects = self.store.list_projects()
        self.current_project = projects[row] if 0 <= row < len(projects) else None
        self._update_workspace()

    def _update_workspace(self):
        project = self.current_project
        self.source_label.setText(
            str(project.source_video) if project and project.source_video else "Исходное видео не выбрано"
        )
        self.analyze_button.setEnabled(bool(project and project.source_video))
        self.cut_button.setEnabled(False)
        self.status.setText(f"Проект: {project.name}" if project else "Создайте проект или выберите существующий.")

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

def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("AI Clip Factory")
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
