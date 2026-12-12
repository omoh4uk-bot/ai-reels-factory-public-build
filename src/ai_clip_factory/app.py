"""Russian-language desktop UI for AI Clip Factory v1.2."""
from __future__ import annotations
import json, os, re, shutil, sys, threading, time
from pathlib import Path
from uuid import uuid4

from PySide6.QtCore import Qt, QThread, Signal, QUrl, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
    QHBoxLayout, QLabel, QLineEdit, QListWidget, QMainWindow, QMessageBox,
    QPushButton, QVBoxLayout, QWidget, QTableWidget, QTableWidgetItem,
    QHeaderView, QSlider, QSpinBox, QTextEdit, QProgressBar, QCheckBox, QListWidgetItem,
)
from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput
from PySide6.QtMultimediaWidgets import QVideoWidget

from ai_clip_factory.media import MediaError, probe_video, validate_source
from ai_clip_factory.project_store import ProjectStore
from ai_clip_factory.speech import WhisperEngine, SpeechError
from ai_clip_factory.semantic import QwenSemanticEngine, AnalysisSettings, SemanticError
from ai_clip_factory.render import export_clip, RenderError
from ai_clip_factory.domain import ClipCandidate
from ai_clip_factory.model_catalog import ModelCatalog, ModelEntry
from ai_clip_factory.runtime import resource_path
from ai_clip_factory.persistence import atomic_write_text
from ai_clip_factory.export_checkpoint import export_fingerprint, load_or_create_checkpoint, export_output_is_ready

DEFAULT_ROOT = Path(r"D:\AI Clip Factory Projects")
MIN_FREE_GB = 10

class NewProjectDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent); self.setWindowTitle("Новый проект")
        self.name_edit=QLineEdit(); self.name_edit.setPlaceholderText("Название проекта")
        layout=QFormLayout(self); layout.addRow("Название:",self.name_edit)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept); buttons.rejected.connect(self.reject); layout.addRow(buttons)
    @property
    def project_name(self): return self.name_edit.text().strip()

class ModelManagerDialog(QDialog):
    def __init__(self, catalog: ModelCatalog, active_path: Path | None, parent=None):
        super().__init__(parent)
        self.catalog=catalog; self.selected_path=active_path
        self.setWindowTitle("Установленные модели Qwen")
        self.resize(620,420)
        self.model_list=QListWidget()
        self.add_button=QPushButton("Добавить модель с диска")
        self.remove_button=QPushButton("Удалить добавленную")
        self.use_button=QPushButton("Использовать выбранную")
        self.cancel_button=QPushButton("Закрыть")
        self.add_button.clicked.connect(self._add)
        self.remove_button.clicked.connect(self._remove)
        self.use_button.clicked.connect(self._use)
        self.cancel_button.clicked.connect(self.reject)
        row=QHBoxLayout(); row.addWidget(self.add_button); row.addWidget(self.remove_button)
        row.addWidget(self.use_button); row.addWidget(self.cancel_button)
        layout=QVBoxLayout(self); layout.addWidget(self.model_list); layout.addLayout(row)
        self._refresh()

    def _refresh(self):
        self.model_list.clear()
        for entry in self.catalog.qwen_models():
            marker="Встроенная" if entry.built_in else "Добавлена пользователем"
            item=QListWidgetItem(f"{entry.name} — {marker}")
            item.setData(Qt.ItemDataRole.UserRole,str(entry.path))
            item.setData(Qt.ItemDataRole.UserRole+1,entry.built_in)
            self.model_list.addItem(item)
            if self.selected_path and Path(self.selected_path)==entry.path:
                self.model_list.setCurrentItem(item)

    def _selected_entry(self):
        item=self.model_list.currentItem()
        if not item:return None
        path=Path(item.data(Qt.ItemDataRole.UserRole))
        return next((entry for entry in self.catalog.qwen_models() if entry.path==path),None)

    def _add(self):
        path,_=QFileDialog.getOpenFileName(self,"Добавить локальную модель Qwen","","Модель GGUF (*.gguf)")
        if not path:return
        try:
            entry=self.catalog.add_qwen_model(Path(path))
            self._refresh()
            for i in range(self.model_list.count()):
                item=self.model_list.item(i)
                if Path(item.data(Qt.ItemDataRole.UserRole))==entry.path:
                    self.model_list.setCurrentItem(item); break
        except (OSError,ValueError) as exc:
            QMessageBox.warning(self,"Модель не добавлена",str(exc))

    def _remove(self):
        entry=self._selected_entry()
        if not entry:return
        if entry.built_in:
            QMessageBox.information(self,"Встроенная модель","Встроенные модели защищены от удаления.")
            return
        if self.selected_path and Path(self.selected_path).resolve()==entry.path.resolve():
            QMessageBox.information(self,"Модель используется","Сначала выберите другую модель, затем удалите эту.")
            return
        answer=QMessageBox.question(self,"Удалить модель",f"Удалить добавленную модель «{entry.name}»?",
            QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)
        if answer==QMessageBox.StandardButton.Yes:
            try:self.catalog.remove_custom_model(entry); self._refresh()
            except (OSError,ValueError) as exc:QMessageBox.warning(self,"Не удалось удалить модель",str(exc))

    def _use(self):
        entry=self._selected_entry()
        if not entry:
            QMessageBox.information(self,"Модель не выбрана","Добавьте или выберите установленную модель.")
            return
        self.selected_path=entry.path
        self.accept()


class FirstRunDialog(QDialog):
    def __init__(self, project_root: Path, whisper_root: Path, qwen_path: Path | None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Первый запуск AI Clip Factory")
        self.setMinimumWidth(560)
        layout=QVBoxLayout(self)
        layout.addWidget(QLabel("Проверка компонентов и папок. Отсутствующие модели можно добавить позже."))
        checks=QFormLayout()
        def add_check(label,ok,detail):
            state="Готово" if ok else "Не найдено"
            checks.addRow(label,QLabel(f"{state} — {detail}"))
        try:
            free=shutil.disk_usage(project_root).free
            disk_ok=free>=MIN_FREE_GB*1024**3
            disk_detail=f"{free/1024**3:.1f} ГБ свободно"
        except OSError:
            disk_ok=False; disk_detail="не удалось проверить диск"
        add_check("Папка проектов",project_root.exists() and os.access(project_root,os.W_OK),str(project_root))
        add_check("Свободное место",disk_ok,disk_detail)
        ffmpeg=Path(resource_path("ffmpeg/bin/ffmpeg.exe")).is_file() or bool(shutil.which("ffmpeg"))
        ffprobe=Path(resource_path("ffmpeg/bin/ffprobe.exe")).is_file() or bool(shutil.which("ffprobe"))
        add_check("FFmpeg",ffmpeg,"встроенный или доступный в PATH")
        add_check("FFprobe",ffprobe,"встроенный или доступный в PATH")
        add_check("Whisper Tiny",(whisper_root/"tiny"/"model.bin").is_file(),str(whisper_root/"tiny"))
        add_check("Whisper Base",(whisper_root/"base"/"model.bin").is_file(),str(whisper_root/"base"))
        add_check("Whisper Small",(whisper_root/"small"/"model.bin").is_file(),str(whisper_root/"small"))
        add_check("Qwen",bool(qwen_path and qwen_path.is_file()),str(qwen_path) if qwen_path else "модель не выбрана")
        layout.addLayout(checks)
        note=QLabel("Приложение работает локально. Если модель или FFmpeg отсутствуют, анализ и экспорт будут недоступны до их установки.")
        note.setWordWrap(True); layout.addWidget(note)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Продолжить")
        buttons.accepted.connect(self.accept); layout.addWidget(buttons)


class TaskWorker(QThread):
    progress=Signal(str); completed=Signal(object); failed=Signal(str)
    def __init__(self, task, parent=None):
        super().__init__(parent); self.task=task; self.cancel_event=threading.Event()
    def stop(self): self.cancel_event.set()
    def run(self):
        try: self.completed.emit(self.task(self.cancel_event, lambda s:self.progress.emit(s)))
        except Exception as exc: self.failed.emit(str(exc))

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("AI Clip Factory"); self.resize(1450,900)
        self.root=self._choose_root(); self.store=ProjectStore(self.root)
        self.current_project=None; self.worker=None; self._updating=False
        self._task_started_at=0.0; self._task_total_duration=0.0; self._task_kind="analysis"
        self.model_settings_path=self.root/"app_settings.json"
        self.app_settings=self._load_app_settings()
        self.user_models_root=Path.home()/"AppData"/"Local"/"AI Clip Factory"/"Models"
        self.model_catalog=ModelCatalog(resource_path("models"),self.user_models_root)
        self.qwen_path=Path(self.app_settings["qwen_path"]) if self.app_settings.get("qwen_path") else None
        if not self.qwen_path or not self.qwen_path.is_file():
            bundled=self.model_catalog.qwen_models()
            self.qwen_path=bundled[0].path if bundled else None
        self.whisper_root=Path(self.app_settings.get("whisper_root",str(resource_path("models/whisper"))))
        self.project_list=QListWidget(); self.project_list.currentRowChanged.connect(self._select_project)
        self.source_label=QLabel("Исходное видео не выбрано"); self.source_label.setWordWrap(True)
        self.status=QLabel("Создайте проект или выберите существующий.")
        self.progress=QProgressBar(); self.progress.setVisible(False)
        self.table=QTableWidget(0,7); self.table.setHorizontalHeaderLabels(["Выбрать","Название","Начало, сек","Конец, сек","Длительность","Оценка AI","Рекомендация"])
        self.table.horizontalHeader().setSectionResizeMode(1,QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(5,QHeaderView.ResizeMode.Stretch)
        self.table.itemChanged.connect(self._candidate_changed)
        self.table.currentCellChanged.connect(self._preview_candidate)
        self.video=QVideoWidget(); self.video.setMinimumSize(300,480)
        self.player=QMediaPlayer(self); self.audio=QAudioOutput(self); self.player.setAudioOutput(self.audio); self.player.setVideoOutput(self.video)
        self.timeline_zoom=1
        self.player.positionChanged.connect(self._position_changed); self.player.durationChanged.connect(self._duration_changed)
        self.timeline=QSlider(Qt.Orientation.Horizontal); self.timeline.setRange(0,0); self.timeline.sliderMoved.connect(self.player.setPosition)
        self.time_label=QLabel("00:00 / 00:00")
        self.play_button=QPushButton("▶ Воспроизвести"); self.play_button.clicked.connect(self._toggle_play)
        self.back_button=QPushButton("− 1 кадр"); self.back_button.clicked.connect(lambda:self._step_frame(-1))
        self.forward_button=QPushButton("+ 1 кадр"); self.forward_button.clicked.connect(lambda:self._step_frame(1))
        self.zoom_out_button=QPushButton("−"); self.zoom_out_button.clicked.connect(lambda:self._set_timeline_zoom(self.timeline_zoom-1))
        self.zoom_in_button=QPushButton("+"); self.zoom_in_button.clicked.connect(lambda:self._set_timeline_zoom(self.timeline_zoom+1))
        QShortcut(QKeySequence(Qt.Key.Key_Space),self,activated=self._toggle_play)
        QShortcut(QKeySequence(Qt.Key.Key_Left),self,activated=lambda:self._step_frame(-1))
        QShortcut(QKeySequence(Qt.Key.Key_Right),self,activated=lambda:self._step_frame(1))
        self.create_button=QPushButton("Создать проект"); self.create_button.clicked.connect(self._create_project)
        self.import_button=QPushButton("Добавить видео"); self.import_button.clicked.connect(self._import_video)
        self.rename_button=QPushButton("Переименовать"); self.rename_button.clicked.connect(self._rename_project)
        self.open_folder_button=QPushButton("Открыть папку проекта"); self.open_folder_button.clicked.connect(self._open_project_folder)
        self.open_clips_button=QPushButton("Открыть готовые видео"); self.open_clips_button.clicked.connect(self._open_clips_folder)
        self.delete_button=QPushButton("Удалить проект"); self.delete_button.clicked.connect(self._delete_project)
        self.analyze_button=QPushButton("Запустить анализ"); self.analyze_button.clicked.connect(self._start_analysis); self.analyze_button.setEnabled(False)
        self.stop_button=QPushButton("Стоп"); self.stop_button.clicked.connect(self._stop_task); self.stop_button.setEnabled(False)
        self.cut_button=QPushButton("Нарезать выбранные"); self.cut_button.clicked.connect(self._start_export); self.cut_button.setEnabled(False)
        self.select_all_button=QPushButton("Выбрать все"); self.select_all_button.clicked.connect(lambda:self._select_all(True))
        self.clear_selection_button=QPushButton("Снять выделение"); self.clear_selection_button.clicked.connect(lambda:self._select_all(False))
        self.qwen_button=QPushButton("Модели Qwen…"); self.qwen_button.clicked.connect(self._choose_qwen)
        self.whisper_folder_button=QPushButton("Папка моделей Whisper"); self.whisper_folder_button.clicked.connect(self._choose_whisper_folder)
        if self.qwen_path: self.qwen_button.setText(self.qwen_path.name)
        self.whisper_combo=QComboBox(); self.whisper_combo.addItems(["tiny","base","small"]); self.whisper_combo.setCurrentText("base")
        self.quality_combo=QComboBox(); self.quality_combo.addItems(["Высокое","Максимальное","Баланс размера и качества"])
        self.strict_combo=QComboBox(); self.strict_combo.addItems(["Мягкая","Сбалансированная","Строгая"]); self.strict_combo.setCurrentIndex(1)
        self.min_spin=QSpinBox(); self.min_spin.setRange(1,600); self.min_spin.setValue(15)
        self.max_spin=QSpinBox(); self.max_spin.setRange(1,1800); self.max_spin.setValue(90)
        self.profanity_combo=QComboBox(); self.profanity_combo.addItems(["Разрешать","Не рекомендовать"])
        self.instruction=QTextEdit(); self.instruction.setPlaceholderText("Дополнительная инструкция для AI (необязательно)"); self.instruction.setMaximumHeight(80)
        self.sound_notifications=QCheckBox("Звуковые уведомления")
        self.sound_notifications.setChecked(bool(self.app_settings.get("sound_notifications",True)))
        self.sound_notifications.toggled.connect(self._save_app_settings)
        self.settings_timer=QTimer(self); self.settings_timer.setSingleShot(True); self.settings_timer.setInterval(500)
        self.settings_timer.timeout.connect(self._save_project_settings)
        self.whisper_combo.currentTextChanged.connect(self._schedule_settings_save)
        self.strict_combo.currentTextChanged.connect(self._schedule_settings_save)
        self.min_spin.valueChanged.connect(self._schedule_settings_save)
        self.max_spin.valueChanged.connect(self._schedule_settings_save)
        self.profanity_combo.currentIndexChanged.connect(self._schedule_settings_save)
        self.quality_combo.currentTextChanged.connect(self._schedule_settings_save)
        self.instruction.textChanged.connect(self._schedule_settings_save)
        self._build_layout(); self._refresh_projects(); self._set_enabled(False)
        self._check_disk_space()
        if not self.app_settings.get("first_run_completed",False):
            FirstRunDialog(self.root,self.whisper_root,self.qwen_path,self).exec()
            self.first_run_completed=True
            self._save_app_settings()

    def _choose_root(self):
        default=DEFAULT_ROOT
        try:
            if not default.exists():
                QMessageBox.warning(
                    self, "Папка проектов недоступна",
                    f"Папка по умолчанию {default} недоступна. "
                    "Выберите папку вручную. Приложение не будет менять путь автоматически."
                )
                path=QFileDialog.getExistingDirectory(self,"Выберите папку проектов",str(Path.home()))
                if not path:
                    QMessageBox.critical(self,"Нельзя продолжить","Вы не выбрали папку для проектов. Приложение будет закрыто.")
                    raise SystemExit(1)
                return Path(path)
            default.mkdir(parents=True,exist_ok=True)
            return default
        except OSError as exc:
            QMessageBox.warning(
                self, "Папка проектов недоступна",
                f"Не удалось использовать {default}: {exc}. Выберите другую папку вручную."
            )
            path=QFileDialog.getExistingDirectory(self,"Выберите папку проектов",str(Path.home()))
            if not path:
                raise SystemExit(1)
            return Path(path)

    def _load_app_settings(self):
        try: return json.loads(self.model_settings_path.read_text(encoding="utf-8"))
        except (OSError,ValueError,AttributeError): return {}
    def _save_app_settings(self):
        self.root.mkdir(parents=True,exist_ok=True)
        atomic_write_text(self.model_settings_path, json.dumps({"qwen_path":str(self.qwen_path) if self.qwen_path else "",
            "whisper_root":str(self.whisper_root),
            "sound_notifications":self.sound_notifications.isChecked(),
            "first_run_completed":bool(getattr(self,"first_run_completed",self.app_settings.get("first_run_completed",False)))},ensure_ascii=False,indent=2))

    def _build_layout(self):
        left=QVBoxLayout(); left.addWidget(QLabel("ПРОЕКТЫ")); left.addWidget(self.project_list,1)
        left.addWidget(self.create_button); left.addWidget(self.import_button); left.addWidget(self.rename_button); left.addWidget(self.open_folder_button); left.addWidget(self.open_clips_button); left.addWidget(self.delete_button)
        settings=QFormLayout(); settings.addRow("Whisper:",self.whisper_combo); settings.addRow("Модели Whisper:",self.whisper_folder_button); settings.addRow("Qwen:",self.qwen_button)
        settings.addRow("Строгость:",self.strict_combo); settings.addRow("Мин. длительность:",self.min_spin); settings.addRow("Макс. длительность:",self.max_spin); settings.addRow("Ненормативная лексика:",self.profanity_combo); settings.addRow("Уведомления:",self.sound_notifications)
        left.addLayout(settings); left.addWidget(self.instruction)
        center=QVBoxLayout(); center.addWidget(QLabel("РАБОЧАЯ ОБЛАСТЬ")); center.addWidget(self.source_label); center.addWidget(QLabel("КАНДИДАТЫ")); center.addWidget(self.table,2)
        row=QHBoxLayout(); row.addWidget(self.select_all_button); row.addWidget(self.clear_selection_button); row.addWidget(self.quality_combo); center.addLayout(row)
        row=QHBoxLayout(); row.addWidget(self.analyze_button); row.addWidget(self.stop_button); row.addWidget(self.cut_button); center.addLayout(row)
        center.addWidget(self.progress); center.addWidget(self.status)
        preview=QVBoxLayout(); preview.addWidget(QLabel("ПРЕДПРОСМОТР")); preview.addWidget(self.video,1)
        row=QHBoxLayout(); row.addWidget(self.back_button); row.addWidget(self.play_button); row.addWidget(self.forward_button); row.addWidget(self.zoom_out_button); row.addWidget(self.zoom_in_button); preview.addLayout(row)
        preview.addWidget(self.timeline); preview.addWidget(self.time_label)
        main=QHBoxLayout(); main.addLayout(left,1); main.addLayout(center,3); main.addLayout(preview,2)
        container=QWidget(); container.setLayout(main); self.setCentralWidget(container)
        self.setStyleSheet("""
        QMainWindow,QWidget{background:#292929;color:#eee;font-size:13px}
        QPushButton{background:#e6b800;color:#171717;padding:8px;border:0;border-radius:4px;font-weight:600}
        QPushButton:disabled{background:#555;color:#999}
        QListWidget,QLineEdit,QTextEdit,QTableWidget,QComboBox,QSpinBox{background:#1d1d1d;color:#eee;border:1px solid #555;padding:5px}
        QHeaderView::section{background:#3a3a3a;color:#eee;padding:5px}
        QProgressBar{border:1px solid #555;text-align:center} QProgressBar::chunk{background:#d9ad00}
        """)

    def _check_disk_space(self):
        try:
            free=shutil.disk_usage(self.root).free
            if free < MIN_FREE_GB*1024**3:
                QMessageBox.warning(self,"Мало места на диске",f"Свободно менее {MIN_FREE_GB} ГБ: {free/1024**3:.1f} ГБ. Выберите другую папку проектов или освободите место.")
        except OSError: pass

    def _refresh_projects(self):
        from datetime import datetime
        self.project_list.blockSignals(True); self.project_list.clear()
        projects=self.store.list_projects()
        for p in projects:
            source_count=1 if p.source_video and Path(p.source_video).is_file() else 0
            clips_dir=p.folder/"Clips"
            clip_count=len(list(clips_dir.glob("*.mp4"))) if clips_dir.exists() else 0
            try:
                opened=datetime.fromisoformat(p.last_opened_at).astimezone().strftime("%d.%m.%Y %H:%M") if p.last_opened_at else datetime.fromtimestamp(p.folder.stat().st_mtime).strftime("%d.%m.%Y %H:%M")
            except ValueError:
                opened=datetime.fromtimestamp(p.folder.stat().st_mtime).strftime("%d.%m.%Y %H:%M")
            self.project_list.addItem(
                f"{p.name}  ·  {opened}  ·  исходников: {source_count}  ·  готовых: {clip_count}  ·  {p.last_operation}"
            )
        self.project_list.blockSignals(False)
        if projects: self.project_list.setCurrentRow(0)
        else: self.current_project=None; self._update_workspace()

    def _select_project(self,row):
        from datetime import datetime
        projects=self.store.list_projects(); self.current_project=projects[row] if 0<=row<len(projects) else None
        if self.current_project:
            self.current_project.last_opened_at=datetime.now().astimezone().isoformat(timespec="seconds")
            self.store.save(self.current_project)
        self._update_workspace()

    def _set_enabled(self,enabled):
        self.analyze_button.setEnabled(enabled and bool(self.current_project and self.current_project.source_video))
        self.import_button.setEnabled(not self._busy()); self.cut_button.setEnabled(enabled and bool(self.current_project and self.current_project.candidates))
    def _busy(self): return self.worker is not None and self.worker.isRunning()

    def _update_workspace(self):
        p=self.current_project
        self._updating=True
        if p:
            self.whisper_combo.setCurrentText(p.whisper_model)
            self.strict_combo.setCurrentText({"soft":"Мягкая","balanced":"Сбалансированная","strict":"Строгая"}.get(p.strictness,"Сбалансированная"))
            self.min_spin.setValue(p.min_duration); self.max_spin.setValue(p.max_duration)
            self.profanity_combo.setCurrentIndex(0 if p.profanity_mode=="allow" else 1)
            self.quality_combo.setCurrentText(p.quality)
            self.instruction.setPlainText(p.user_instruction)
        self.whisper_combo.setEnabled(bool(p) and not (p.folder/"Settings"/"transcript.json").is_file())
        self._updating=False
        self.source_label.setText(str(p.source_video) if p and p.source_video else "Исходное видео не выбрано")
        self._set_enabled(not self._busy())
        self._load_candidates()
        self.status.setText(f"Проект: {p.name}" if p else "Создайте проект или выберите существующий.")
        if p and p.source_video and Path(p.source_video).exists(): self.player.setSource(QUrl.fromLocalFile(str(p.source_video)))

    def _schedule_settings_save(self, *_):
        if self.current_project and not self._updating:
            self.settings_timer.start()

    def _save_project_settings(self):
        p=self.current_project
        if not p or self._updating:return
        p.whisper_model=self.whisper_combo.currentText()
        p.strictness={"Мягкая":"soft","Сбалансированная":"balanced","Строгая":"strict"}[self.strict_combo.currentText()]
        p.min_duration=self.min_spin.value(); p.max_duration=self.max_spin.value()
        p.profanity_mode="allow" if self.profanity_combo.currentIndex()==0 else "discourage"
        p.quality=self.quality_combo.currentText()
        p.user_instruction=self.instruction.toPlainText()
        self.store.save(p)

    def _create_project(self):
        d=NewProjectDialog(self)
        if d.exec()!=QDialog.DialogCode.Accepted:return
        try: self.store.create(d.project_name)
        except (OSError,ValueError) as e: QMessageBox.critical(self,"Ошибка",str(e)); return
        self._refresh_projects()

    def _import_video(self):
        if not self.current_project:
            QMessageBox.information(self,"Создайте проект","Сначала создайте или выберите проект."); return
        path,_=QFileDialog.getOpenFileName(self,"Выберите вертикальное видео","","Видео (*.mp4 *.mov *.m4v *.mkv)")
        if not path:return
        try:
            info=probe_video(Path(path)); validate_source(info)
            old_source=self.current_project.source_video
            new_source=self.store.import_source(self.current_project,Path(path))
            if old_source and Path(old_source)!=new_source:
                transcript_file=self.current_project.folder/"Settings"/"transcript.json"
                transcript_file.unlink(missing_ok=True)
                self.current_project.candidates=[]
                self.current_project.last_operation="Исходное видео заменено"
            self.current_project.source_video=new_source
            self.store.save(self.current_project); self._update_workspace()
            self.status.setText(f"Видео добавлено: {info.width}×{info.height}, {info.fps:.2f} FPS, {info.duration/60:.1f} мин.")
        except (MediaError,OSError) as e: QMessageBox.warning(self,"Видео не добавлено",str(e))

    def _choose_whisper_folder(self):
        path=QFileDialog.getExistingDirectory(self,"Выберите папку с моделями Whisper",str(self.whisper_root))
        if path:
            self.whisper_root=Path(path)
            self._save_app_settings()
            self.status.setText(f"Папка Whisper: {self.whisper_root}")

    def _choose_qwen(self):
        dialog=ModelManagerDialog(self.model_catalog,self.qwen_path,self)
        if dialog.exec()==QDialog.DialogCode.Accepted and dialog.selected_path:
            self.qwen_path=dialog.selected_path
            self._save_app_settings()
            self.qwen_button.setText(self.qwen_path.name)

    def _start_analysis(self):
        p=self.current_project
        if not p or not p.source_video:return
        if not self.qwen_path or not self.qwen_path.is_file():
            QMessageBox.warning(self,"Не выбрана модель Qwen","Выберите локальный файл модели Qwen в формате GGUF."); return
        try:
            if shutil.disk_usage(p.folder).free < MIN_FREE_GB*1024**3:
                QMessageBox.warning(self,"Недостаточно места","Для анализа необходимо освободить место на диске."); return
        except OSError: pass
        model=self.whisper_combo.currentText()
        settings=AnalysisSettings(strictness={"Мягкая":"soft","Сбалансированная":"balanced","Строгая":"strict"}[self.strict_combo.currentText()],
            min_duration=self.min_spin.value(),max_duration=self.max_spin.value(),
            profanity_mode="allow" if self.profanity_combo.currentIndex()==0 else "discourage",
            user_instruction=self.instruction.toPlainText())
        source=Path(p.source_video); whisper_dir=self.whisper_root; qwen=Path(self.qwen_path)
        self._task_kind="analysis"
        try: self._task_total_duration=probe_video(source).duration
        except MediaError: self._task_total_duration=0.0
        def task(cancel,progress):
            from ai_clip_factory.speech import TranscriptSegment
            transcript_file=p.folder/"Settings"/"transcript.json"
            transcript=[]
            if transcript_file.is_file():
                try:
                    cached=json.loads(transcript_file.read_text(encoding="utf-8"))
                    transcript=[TranscriptSegment(**item) for item in cached]
                    progress("Использую сохранённую расшифровку…")
                except (OSError,ValueError,TypeError,KeyError):
                    transcript=[]
            if not transcript:
                progress("Загрузка Whisper…")
                engine=WhisperEngine(whisper_dir,model)
                transcript=engine.transcribe(source,cancel,progress)
                if cancel.is_set(): raise RuntimeError("Операция остановлена.")
                if not transcript: raise RuntimeError("Whisper не распознал речь или операция остановлена.")
                transcript_file.parent.mkdir(parents=True,exist_ok=True)
                atomic_write_text(
                    transcript_file,
                    json.dumps([{"start":x.start,"end":x.end,"text":x.text,"words":x.words} for x in transcript],
                               ensure_ascii=False,indent=2)
                )
            if cancel.is_set(): raise RuntimeError("Операция остановлена.")
            progress("Загрузка Qwen и смысловой анализ…")
            checkpoint_file=p.folder/"Settings"/"analysis_checkpoint.json"
            candidates=QwenSemanticEngine(qwen).analyze(transcript,settings,cancel,progress,checkpoint_file)
            if cancel.is_set(): raise RuntimeError("Операция остановлена.")
            return {"transcript":[{"start":x.start,"end":x.end,"text":x.text,"words":x.words} for x in transcript],"candidates":candidates}
        self._run_task(task,self._analysis_done)

    def _analysis_done(self,result):
        p=self.current_project
        if not p:return
        p.candidates=result["candidates"]; p.last_operation=f"Анализ завершён · {len(p.candidates)} кандидатов"
        atomic_write_text(p.folder/"Settings"/"transcript.json",json.dumps(result["transcript"],ensure_ascii=False,indent=2))
        self.store.save(p)
        (p.folder/"Settings"/"analysis_checkpoint.json").unlink(missing_ok=True)
        self._log_event(p.last_operation); self._load_candidates(); self.status.setText(p.last_operation); self._refresh_projects()

    def _start_export(self):
        p=self.current_project
        if not p:return
        selected=[c for c in p.candidates if c.selected]
        if not selected:
            QMessageBox.information(self,"Нет выбранных фрагментов","Отметьте фрагменты для нарезки."); return
        try:
            if shutil.disk_usage(p.folder).free < MIN_FREE_GB*1024**3:
                QMessageBox.warning(self,"Недостаточно места",f"На диске менее {MIN_FREE_GB} ГБ свободного места."); return
        except OSError: pass
        source=Path(p.source_video); quality=self.quality_combo.currentText(); folder=p.folder/"Clips"
        self._task_kind="export"; self._task_total_duration=float(len(selected))
        checkpoint_file=p.folder/"Settings"/"export_checkpoint.json"
        candidate_data=[
            {"id":c.id,"title":c.title,"start":c.start,"end":c.end}
            for c in selected
        ]
        try:
            fingerprint=export_fingerprint(source,quality,candidate_data)
            checkpoint=load_or_create_checkpoint(checkpoint_file,fingerprint,candidate_data,folder)
        except (OSError,ValueError,TypeError) as exc:
            QMessageBox.warning(self,"Не удалось подготовить экспорт",str(exc)); return
        def task(cancel,progress):
            done=[]
            for i,candidate in enumerate(selected,1):
                if cancel.is_set(): break
                entry=checkpoint["items"][candidate.id]
                destination=folder/entry["filename"]
                if export_output_is_ready(checkpoint_file,checkpoint,candidate.id,folder):
                    done.append(str(destination))
                    progress(f"Пропущен готовый фрагмент {i} из {len(selected)}")
                    continue
                progress(f"Создание фрагмента {i} из {len(selected)}…")
                try:
                    out=export_clip(source,destination,candidate.start,candidate.end,quality,cancel=cancel)
                except RenderError:
                    if cancel.is_set():
                        break
                    raise
                mark_export_completed(checkpoint_file,checkpoint,candidate.id)
                done.append(str(out))
                progress(f"Создан фрагмент {i} из {len(selected)}")
            return {"files":done,"stopped":cancel.is_set(),"total":len(selected)}
        self._run_task(task,self._export_done)

    def _export_done(self,result):
        p=self.current_project
        files=result["files"]
        if p:
            if result["stopped"]:
                p.last_operation=f"Экспорт остановлен · готово {len(files)} из {result['total']}"
            else:
                p.last_operation=f"Экспорт завершён · готово {len(files)} файлов"
                (p.folder/"Settings"/"export_checkpoint.json").unlink(missing_ok=True)
            self.store.save(p); self._log_event(p.last_operation)
        if result["stopped"]:
            self.status.setText(f"Остановлено. Готовых MP4: {len(files)} из {result['total']}. Повторный запуск продолжит экспорт.")
        else:
            self.status.setText(f"Готово. Создано MP4: {len(files)}")
        self._refresh_projects()

    def _run_task(self,task,done):
        if self._busy():return
        self.worker=TaskWorker(task,self); self.worker.progress.connect(self._handle_progress)
        self._task_started_at=time.monotonic()
        self.worker.completed.connect(lambda value:(done(value),self._notify(),self._task_finished()))
        self.worker.failed.connect(lambda error:(self._notify(),QMessageBox.critical(self,"Ошибка операции",error),self._task_finished()))
        self.progress.setVisible(True); self.progress.setRange(0,100); self.progress.setValue(0); self.stop_button.setEnabled(True)
        self.analyze_button.setEnabled(False); self.cut_button.setEnabled(False); self.import_button.setEnabled(False)
        self.project_list.setEnabled(False)
        self.create_button.setEnabled(False); self.rename_button.setEnabled(False); self.delete_button.setEnabled(False)
        self.worker.start()

    def _handle_progress(self,message):
        percent=0
        if self._task_kind=="analysis":
            match=re.search(r"Распознано до (\d+(?:\.\d+)?) сек",message)
            if match and self._task_total_duration>0:
                percent=min(70,int(float(match.group(1))/self._task_total_duration*70))
            match=re.search(r"часть (\d+) из (\d+)",message)
            if match:
                current,total=map(int,match.groups())
                percent=70+int(current/max(1,total)*30)
            if message.startswith("Использую сохранённую расшифровку") or message.startswith("Загрузка Qwen"):
                percent=max(percent,70)
        elif self._task_kind=="export":
            match=re.search(r"Создан фрагмент (\d+) из (\d+)",message)
            if match:
                current,total=map(int,match.groups())
                percent=int(current/max(1,total)*100)
            else:
                match=re.search(r"Создание фрагмента (\d+) из (\d+)",message)
                if match:
                    current,total=map(int,match.groups())
                    percent=int((current-1)/max(1,total)*100)
        elapsed=max(0,int(time.monotonic()-self._task_started_at))
        detail=f"{message} · {percent}% · прошло {elapsed//60} мин {elapsed%60} сек"
        if percent>0 and percent<100:
            remaining=max(0,int(elapsed*(100-percent)/percent))
            detail+=f" · осталось около {remaining//60} мин {remaining%60} сек"
        self.progress.setValue(percent)
        self.status.setText(detail)

    def _notify(self):
        if self.sound_notifications.isChecked():
            QApplication.beep()

    def _task_finished(self):
        self.progress.setVisible(False); self.stop_button.setEnabled(False)
        if self.worker: self.worker.wait(); self.worker.deleteLater(); self.worker=None
        self.project_list.setEnabled(True)
        self.create_button.setEnabled(True); self.rename_button.setEnabled(bool(self.current_project)); self.delete_button.setEnabled(bool(self.current_project))
        self._set_enabled(True)

    def _stop_task(self):
        if self.worker:self.worker.stop(); self.status.setText("Остановка…")

    def _load_candidates(self):
        self._updating=True; self.table.setRowCount(0)
        p=self.current_project
        if p:
            for c in p.candidates:
                row=self.table.rowCount(); self.table.insertRow(row)
                check=QTableWidgetItem(); check.setFlags(Qt.ItemFlag.ItemIsEnabled|Qt.ItemFlag.ItemIsUserCheckable); check.setCheckState(Qt.CheckState.Checked if c.selected else Qt.CheckState.Unchecked); check.setData(Qt.ItemDataRole.UserRole,c.id)
                self.table.setItem(row,0,check)
                self.table.setItem(row,1,QTableWidgetItem(c.title))
                self.table.setItem(row,2,QTableWidgetItem(f"{c.start:.2f}"))
                self.table.setItem(row,3,QTableWidgetItem(f"{c.end:.2f}"))
                self.table.setItem(row,4,QTableWidgetItem(f"{c.duration:.1f}"))
                self.table.setItem(row,5,QTableWidgetItem(c.explanation))
                self.table.setItem(row,6,QTableWidgetItem("Рекомендуется" if c.recommended else ""))
        self._updating=False
        self.cut_button.setEnabled(bool(p and any(c.selected for c in p.candidates)) and not self._busy())

    def _preview_candidate(self,row,column,previous_row=-1,previous_column=-1):
        if not self.current_project or row<0 or row>=len(self.current_project.candidates):
            return
        candidate=self.current_project.candidates[row]
        self.player.setPosition(int(candidate.start*1000))

    def _snap_boundary(self,value,is_start):
        if not self.current_project:return value
        transcript_file=self.current_project.folder/"Settings"/"transcript.json"
        try:
            payload=json.loads(transcript_file.read_text(encoding="utf-8"))
        except (OSError,ValueError):
            return value
        words=[w for segment in payload for w in segment.get("words",[]) if w.get("start") is not None and w.get("end") is not None]
        if words:
            key="start" if is_start else "end"
            nearest=min(words,key=lambda w:abs(float(w[key])-value))
            snapped=float(nearest[key])
            return snapped if abs(snapped-value)<=2.0 else value
        edges=[float(s["start"] if is_start else s["end"]) for s in payload if s.get("start") is not None and s.get("end") is not None]
        if not edges:return value
        snapped=min(edges,key=lambda edge:abs(edge-value))
        return snapped if abs(snapped-value)<=2.0 else value

    def _candidate_changed(self,item):
        if self._updating or not self.current_project:return
        row=item.row(); p=self.current_project
        if row>=len(p.candidates):return
        c=p.candidates[row]
        old_start,old_end=c.start,c.end
        try:
            if item.column()==0:c.selected=item.checkState()==Qt.CheckState.Checked
            elif item.column()==1:c.title=item.text().strip() or "Фрагмент"
            elif item.column()==2:c.start=max(0,self._snap_boundary(float(item.text()),True))
            elif item.column()==3:c.end=max(c.start+0.1,self._snap_boundary(float(item.text()),False))
            if c.end<=c.start:
                c.start,c.end=old_start,old_end
                raise ValueError("Начало должно быть раньше конца.")
            if c.duration<self.min_spin.value() or c.duration>self.max_spin.value():
                self.status.setText("Предупреждение: длительность фрагмента вне заданного диапазона.")
            self.store.save(p)
        except ValueError:
            QMessageBox.warning(self,"Неверное время","Введите корректные границы в секундах.")
        self._updating=True
        self.table.item(row,2).setText(f"{c.start:.2f}")
        self.table.item(row,3).setText(f"{c.end:.2f}")
        self.table.item(row,4).setText(f"{c.duration:.1f}")
        self._updating=False
        self.cut_button.setEnabled(any(x.selected for x in p.candidates))

    def _select_all(self,value):
        if not self.current_project:return
        for c in self.current_project.candidates:c.selected=value
        self.store.save(self.current_project); self._load_candidates()

    def _duration_changed(self,duration):
        self._update_timeline_window(self.player.position(),force=True)

    def _set_timeline_zoom(self,value):
        self.timeline_zoom=max(1,min(8,value))
        self._update_timeline_window(self.player.position(),force=True)

    def _update_timeline_window(self,position,force=False):
        duration=max(1,self.player.duration())
        if self.timeline.isSliderDown():return
        if force or position<self.timeline.minimum() or position>self.timeline.maximum():
            span=duration if self.timeline_zoom==1 else max(15000,duration//self.timeline_zoom)
            start=0 if self.timeline_zoom==1 else max(0,position-span//2)
            end=min(duration,start+span)
            start=max(0,end-span)
            self.timeline.setRange(int(start),max(int(start)+1,int(end)))
        self.timeline.setValue(max(self.timeline.minimum(),min(self.timeline.maximum(),position)))

    def _position_changed(self,pos):
        self._update_timeline_window(pos)
        self.time_label.setText(f"{self._fmt(pos)} / {self._fmt(self.player.duration())}")
    @staticmethod
    def _fmt(ms):return f"{ms//60000:02d}:{(ms//1000)%60:02d}"
    def _toggle_play(self):
        if self.player.playbackState()==QMediaPlayer.PlaybackState.PlayingState:self.player.pause(); self.play_button.setText("▶ Воспроизвести")
        else:self.player.play(); self.play_button.setText("Ⅱ Пауза")
    def _step_frame(self,direction):
        p=self.current_project
        fps=30.0
        if p and p.source_video:
            try:fps=probe_video(Path(p.source_video)).fps or fps
            except MediaError:pass
        self.player.pause(); self.player.setPosition(max(0,self.player.position()+int(direction*1000/fps)))

    def _log_event(self, message):
        if not self.current_project:
            return
        from datetime import datetime
        log_path = self.current_project.folder / "Logs" / "events.log"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with log_path.open("a", encoding="utf-8") as stream:
            stream.write(f"{datetime.now().astimezone().isoformat(timespec='seconds')}  {message}\n")

    def _open_clips_folder(self):
        if self.current_project:
            import os
            folder = self.current_project.folder / "Clips"
            folder.mkdir(parents=True, exist_ok=True)
            os.startfile(str(folder))

    def _delete_project(self):
        if not self.current_project:
            return
        project = self.current_project
        box = QMessageBox(self)
        box.setWindowTitle("Удаление проекта")
        box.setText(f"Выберите действие для проекта «{project.name}».")
        keep = box.addButton("Удалить данные, сохранить видео", QMessageBox.ButtonRole.AcceptRole)
        erase = box.addButton("Удалить всё", QMessageBox.ButtonRole.DestructiveRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.exec()
        choice = box.clickedButton()
        if choice == keep:
            target = project.folder.parent / f"{project.name}_Сохранённые_видео"
            suffix = 2
            while target.exists():
                target = project.folder.parent / f"{project.name}_Сохранённые_видео_{suffix}"
                suffix += 1
            source = Path(project.source_video) if project.source_video else None
            saved = []
            if source and source.is_file():
                saved.append(f"Исходник: {source.name}")
            clips = project.folder / "Clips"
            if clips.exists():
                saved.extend(f"Фрагмент: {p.name}" for p in clips.glob("*.mp4"))
            summary = "\n".join(saved) if saved else "Видеофайлы не найдены."
            answer = QMessageBox.question(self, "Подтвердите сохранение видео",
                f"Видео будут перенесены в:\n{target}\n\n{summary}\n\nПродолжить?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
            if answer != QMessageBox.StandardButton.Yes:
                return
            staging = target.with_name(f".{target.name}.{uuid4().hex}.partial")
            try:
                staging.mkdir(parents=True, exist_ok=False)
                if source and source.is_file():
                    (staging / "Source").mkdir()
                    shutil.copy2(source, staging / "Source" / source.name)
                if clips.exists():
                    shutil.copytree(clips, staging / "Clips", dirs_exist_ok=True)
                staging.replace(target)
            except OSError as exc:
                shutil.rmtree(staging, ignore_errors=True)
                QMessageBox.warning(
                    self, "Не удалось сохранить видео",
                    f"Проект не удалён. Исходные файлы остались на месте.\\n{exc}"
                )
                return
            try:
                shutil.rmtree(project.folder)
            except OSError as exc:
                QMessageBox.warning(
                    self, "Видео сохранены, проект остался",
                    f"Копия видео создана в папке:\\n{target}\\n"
                    f"Исходный проект не удалось удалить; его можно удалить позже.\\n{exc}"
                )
                return
        elif choice == erase:
            answer = QMessageBox.warning(self, "Необратимое удаление",
                f"Будут безвозвратно удалены исходник, все фрагменты и данные проекта:\n{project.folder}\n\nЭто действие нельзя отменить. Удалить всё?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No)
            if answer != QMessageBox.StandardButton.Yes:
                return
            shutil.rmtree(project.folder)
        else:
            return
        self.current_project = None
        self._refresh_projects()
        self.status.setText("Проект удалён.")

    def _rename_project(self):
        if not self.current_project:return
        from PySide6.QtWidgets import QInputDialog
        name,ok=QInputDialog.getText(self,"Переименовать проект","Новое название:",text=self.current_project.name)
        if ok and name.strip():
            self.current_project.name=name.strip(); self.store.save(self.current_project); self._refresh_projects()
    def _open_project_folder(self):
        if self.current_project:
            import os
            os.startfile(str(self.current_project.folder))

def main()->int:
    app=QApplication(sys.argv); app.setApplicationName("AI Clip Factory")
    window=MainWindow(); window.show(); return app.exec()

if __name__=="__main__": raise SystemExit(main())
