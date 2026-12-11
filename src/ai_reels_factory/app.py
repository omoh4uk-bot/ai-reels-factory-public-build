"""Точка входа и главное окно AI Reels Factory."""

import sys
from pathlib import Path

from PySide6.QtCore import QSignalBlocker, Qt, QThreadPool, QUrl
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QComboBox,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from ai_reels_factory.media_worker import MediaInspectionTask
from ai_reels_factory.speech_worker import SpeechRecognitionTask
from ai_reels_factory.semantic_worker import SemanticAnalysisTask
from ai_reels_factory.engines.model_catalog import SPEECH_MODELS, model_directory, validate_model_directory
from ai_reels_factory.engines.speech import Transcript
from ai_reels_factory.engines.semantic_model_catalog import (
    SEMANTIC_MODELS,
    semantic_model_path,
    validate_semantic_model,
)
from ai_reels_factory.resource_paths import application_resource_root
from ai_reels_factory.project_paths import resolve_projects_root
from ai_reels_factory.project_store import ProjectStore
from ai_reels_factory.segments import SegmentCollection
from ai_reels_factory.segment_table import SegmentTableWidget
from ai_reels_factory.subtitle_table import SubtitleTableWidget
from ai_reels_factory.subtitles import SubtitleBlock, SubtitleStyle
from ai_reels_factory.variant_editor import VariantEditorWidget
from ai_reels_factory.variant_export_worker import VariantExportTask
from ai_reels_factory.engines.variant_export import (
    transcript_words_for_export,
    variants_require_speech_timing,
)
from ai_reels_factory.subtitles import SubtitleSettings, TranscriptWord
from ai_reels_factory.variants import SegmentVariants
from ai_reels_factory.theme import DARK_STYLESHEET
from ai_reels_factory.storage import has_low_disk_space, free_space_bytes


class MainWindow(QMainWindow):
    """Главное окно с локальным списком проектов."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("AI Reels Factory")
        self.resize(1280, 800)
        self.setMinimumSize(960, 640)

        fallback_root = Path.home() / "AI Reels Factory Projects"
        try:
            self.project_root, used_fallback = resolve_projects_root(fallback_root)
        except OSError as exc:
            QMessageBox.critical(
                self,
                "Папка проектов недоступна",
                f"Не удалось подготовить место для сохранения проектов: {exc}",
            )
            raise

        needs_folder_choice = used_fallback or has_low_disk_space(self.project_root)
        if needs_folder_choice:
            reason = (
                "Диск D: недоступен или недоступен для записи."
                if used_fallback
                else "На диске с папкой проектов осталось меньше 10 ГБ."
            )
            QMessageBox.warning(
                self,
                "Выберите папку для проектов",
                f"{reason}\n\nПо требованиям проекта нельзя незаметно менять "
                "место хранения. Выберите папку, где достаточно свободного места.",
            )
            while True:
                selected_root = QFileDialog.getExistingDirectory(
                    self,
                    "Папка проектов AI Reels Factory",
                    str(fallback_root),
                    QFileDialog.Option.ShowDirsOnly,
                )
                if not selected_root:
                    raise SystemExit(0)
                self.project_root = Path(selected_root)
                try:
                    self.project_root.mkdir(parents=True, exist_ok=True)
                    low_space = has_low_disk_space(self.project_root)
                except OSError as exc:
                    QMessageBox.warning(
                        self,
                        "Папка недоступна",
                        f"Не удалось использовать выбранную папку: {exc}",
                    )
                    continue
                if low_space:
                    QMessageBox.warning(
                        self,
                        "Недостаточно места",
                        "В выбранной папке менее 10 ГБ свободного места. "
                        "Выберите другую папку или освободите диск.",
                    )
                    continue
                break
            used_fallback = False

        self.store = ProjectStore(self.project_root / "ai_reels_factory.sqlite3")
        self._media_task: MediaInspectionTask | None = None
        self._speech_task: SpeechRecognitionTask | None = None
        self._speech_project_id: str | None = None
        self._semantic_task: SemanticAnalysisTask | None = None
        self._semantic_project_id: str | None = None
        self._variant_export_task: VariantExportTask | None = None
        self.current_video_path: str | None = None
        self._build_ui()
        self._setup_player()
        self._refresh_projects()
        if used_fallback:
            self.statusBar().showMessage(
                "Диск D: недоступен — проекты сохраняются в локальной папке пользователя: "
                f"{self.project_root}",
                15000,
            )
        else:
            self.statusBar().showMessage(
                f"Папка проектов: {self.project_root}", 10000
            )

    def _build_ui(self) -> None:
        root = QWidget()
        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(290)
        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(16, 20, 16, 16)
        sidebar_layout.setSpacing(12)

        title = QLabel("AI Reels Factory")
        title.setObjectName("appTitle")
        sidebar_layout.addWidget(title)
        sidebar_layout.addWidget(QLabel("Мои проекты"))

        self.projects_list = QListWidget()
        self.projects_list.setAccessibleName("Список проектов")
        self.projects_list.currentItemChanged.connect(self._show_project)
        sidebar_layout.addWidget(self.projects_list, 1)

        self.new_project_button = QPushButton("＋  Новый проект")
        self.new_project_button.setObjectName("primaryButton")
        self.new_project_button.clicked.connect(self._create_project)
        sidebar_layout.addWidget(self.new_project_button)

        workspace = QFrame()
        workspace.setObjectName("workspace")
        workspace_layout = QVBoxLayout(workspace)
        workspace_layout.setContentsMargins(36, 30, 36, 30)
        workspace_layout.setSpacing(16)

        heading = QLabel("Рабочая область")
        heading.setObjectName("sectionTitle")
        workspace_layout.addWidget(heading)

        self.project_title = QLabel("Добро пожаловать в AI Reels Factory")
        self.project_title.setStyleSheet("font-size: 20pt; font-weight: 600;")
        self.project_title.setWordWrap(True)
        workspace_layout.addWidget(self.project_title)

        self.project_details = QLabel(
            "Создайте проект, чтобы начать работу с исходным видео. "
            "Список проектов и состояние сохраняются локально на этом компьютере."
        )
        self.project_details.setObjectName("muted")
        self.project_details.setWordWrap(True)
        self.project_details.setMaximumWidth(760)
        workspace_layout.addWidget(self.project_details)

        self.video_widget = QVideoWidget()
        self.video_widget.setMinimumSize(480, 270)
        self.video_widget.setMaximumWidth(760)
        self.video_widget.setAspectRatioMode(Qt.AspectRatioMode.KeepAspectRatio)
        self.video_widget.setStyleSheet(
            "background: #11151C; border: 1px solid #303744;"
        )
        workspace_layout.addWidget(self.video_widget)

        self.preview_slider = QSlider(Qt.Orientation.Horizontal)
        self.preview_slider.setRange(0, 0)
        self.preview_slider.setEnabled(False)
        self.preview_slider.setMaximumWidth(760)
        self.preview_slider.sliderMoved.connect(self._seek_video)
        workspace_layout.addWidget(self.preview_slider)

        controls = QHBoxLayout()
        self.play_button = QPushButton("▶  Воспроизвести")
        self.play_button.setEnabled(False)
        self.play_button.clicked.connect(self._toggle_playback)
        controls.addWidget(self.play_button)
        self.video_time = QLabel("00:00 / 00:00")
        self.video_time.setObjectName("muted")
        controls.addWidget(self.video_time)
        controls.addStretch(1)
        workspace_layout.addLayout(controls)

        segments_heading = QLabel("Найденные фрагменты")
        segments_heading.setObjectName("sectionTitle")
        workspace_layout.addWidget(segments_heading)
        segments_hint = QLabel(
            "Проверяйте название, рекомендацию и объяснение, правьте границы и отмечайте фрагменты для дальнейшей обработки."
        )
        segments_hint.setObjectName("muted")
        segments_hint.setWordWrap(True)
        workspace_layout.addWidget(segments_hint)
        self.segment_table = SegmentTableWidget()
        self.segment_table.currentCellChanged.connect(
            lambda *_args: self._refresh_variant_editor()
        )
        self.segment_table.setMinimumHeight(130)
        self.segment_table.setMaximumHeight(220)
        self.segment_table.segmentsChanged.connect(self._on_segments_changed)
        workspace_layout.addWidget(self.segment_table)
        self.seek_segment_button = QPushButton("Перейти к выбранному фрагменту")
        self.seek_segment_button.setEnabled(False)
        self.seek_segment_button.clicked.connect(self._seek_selected_segment)
        workspace_layout.addWidget(self.seek_segment_button)

        speech_heading = QLabel("Распознавание речи")
        speech_heading.setObjectName("sectionTitle")
        workspace_layout.addWidget(speech_heading)
        speech_controls = QHBoxLayout()
        self.speech_model_combo = QComboBox()
        for key, spec in SPEECH_MODELS.items():
            self.speech_model_combo.addItem(spec.label, key)
        self.speech_model_combo.setCurrentIndex(
            max(0, self.speech_model_combo.findData("base"))
        )
        speech_controls.addWidget(self.speech_model_combo)
        self.transcribe_button = QPushButton("Распознать видео")
        self.transcribe_button.setObjectName("primaryButton")
        self.transcribe_button.setEnabled(False)
        self.transcribe_button.clicked.connect(self._start_transcription)
        speech_controls.addWidget(self.transcribe_button)
        workspace_layout.addLayout(speech_controls)
        self.speech_progress_label = QLabel(
            "Выберите видео и убедитесь, что локальная модель Whisper включена в комплект."
        )
        self.speech_progress_label.setObjectName("muted")
        self.speech_progress_label.setWordWrap(True)
        workspace_layout.addWidget(self.speech_progress_label)

        semantic_heading = QLabel("Поиск содержательных фрагментов")
        semantic_heading.setObjectName("sectionTitle")
        workspace_layout.addWidget(semantic_heading)
        semantic_controls = QHBoxLayout()
        self.semantic_model_combo = QComboBox()
        for key, spec in SEMANTIC_MODELS.items():
            label = spec.label
            if spec.non_commercial_only:
                label += " (только некоммерческое использование)"
            self.semantic_model_combo.addItem(label, key)
        self.semantic_model_combo.setCurrentIndex(
            max(0, self.semantic_model_combo.findData("qwen2.5-1.5b"))
        )
        semantic_controls.addWidget(self.semantic_model_combo)
        self.analyze_button = QPushButton("Найти фрагменты")
        self.analyze_button.setObjectName("primaryButton")
        self.analyze_button.setEnabled(False)
        self.analyze_button.clicked.connect(self._start_semantic_analysis)
        semantic_controls.addWidget(self.analyze_button)
        workspace_layout.addLayout(semantic_controls)
        self.semantic_progress_label = QLabel(
            "Сначала выполните распознавание речи. Анализ выполняется локальной моделью Qwen."
        )
        self.semantic_progress_label.setObjectName("muted")
        self.semantic_progress_label.setWordWrap(True)
        workspace_layout.addWidget(self.semantic_progress_label)

        subtitle_heading = QLabel("Редактор субтитров")
        subtitle_heading.setObjectName("sectionTitle")
        workspace_layout.addWidget(subtitle_heading)
        subtitle_hint = QLabel(
            "Правьте текст в последнем столбце. Исходные слова и таймкоды сохраняются отдельно."
        )
        subtitle_hint.setObjectName("muted")
        subtitle_hint.setWordWrap(True)
        workspace_layout.addWidget(subtitle_hint)
        subtitle_style_row = QHBoxLayout()
        subtitle_style_row.addWidget(QLabel("Стиль субтитров"))
        self.subtitle_style_combo = QComboBox()
        self.subtitle_style_combo.addItem("Жёлтый с контуром", SubtitleStyle.SOFT_YELLOW_OUTLINE.value)
        self.subtitle_style_combo.addItem("Белый с контуром", SubtitleStyle.WHITE_OUTLINE.value)
        self.subtitle_style_combo.addItem("Белый с тенью", SubtitleStyle.WHITE_SHADOW.value)
        self.subtitle_style_combo.currentIndexChanged.connect(self._on_subtitle_style_changed)
        subtitle_style_row.addWidget(self.subtitle_style_combo, 1)
        workspace_layout.addLayout(subtitle_style_row)
        self.subtitle_table = SubtitleTableWidget()
        self.subtitle_table.setMinimumHeight(150)
        self.subtitle_table.setMaximumHeight(250)
        self.subtitle_table.blocksChanged.connect(self._on_subtitles_changed)
        workspace_layout.addWidget(self.subtitle_table)

        variants_heading = QLabel("Варианты Reels")
        variants_heading.setObjectName("sectionTitle")
        workspace_layout.addWidget(variants_heading)
        variants_hint = QLabel(
            "Создавайте отдельные редакции, вводите хуки и отмечайте только нужные варианты для экспорта."
        )
        variants_hint.setObjectName("muted")
        variants_hint.setWordWrap(True)
        workspace_layout.addWidget(variants_hint)
        self.variant_editor = VariantEditorWidget()
        self.variant_editor.variantsChanged.connect(self._on_variants_changed)
        self.variant_editor.validationError.connect(
            lambda message: self.statusBar().showMessage(message, 7000)
        )
        workspace_layout.addWidget(self.variant_editor)
        self.export_variants_button = QPushButton("Экспортировать отмеченные MP4")
        self.export_variants_button.setObjectName("primaryButton")
        self.export_variants_button.setEnabled(False)
        self.export_variants_button.clicked.connect(self._start_variant_export)
        workspace_layout.addWidget(self.export_variants_button)

        workspace_layout.addStretch(1)
        stage = QLabel("ЛОКАЛЬНЫЕ ПРОЕКТЫ · СОХРАНЕНИЕ И ВОССТАНОВЛЕНИЕ")
        stage.setStyleSheet("color: #E3B341; font-weight: 700; letter-spacing: 1px;")
        stage.setAlignment(Qt.AlignmentFlag.AlignCenter)
        workspace_layout.addWidget(stage)

        note = QLabel(
            "Исходные видео не копируются и не изменяются при создании проекта. "
            "Видеоплеер работает локально; исходный файл не изменяется."
        )
        note.setObjectName("muted")
        note.setAlignment(Qt.AlignmentFlag.AlignCenter)
        note.setWordWrap(True)
        workspace_layout.addWidget(note)

        root_layout.addWidget(sidebar)
        workspace_scroll = QScrollArea()
        workspace_scroll.setWidgetResizable(True)
        workspace_scroll.setFrameShape(QFrame.Shape.NoFrame)
        workspace_scroll.setWidget(workspace)
        root_layout.addWidget(workspace_scroll, 1)
        self.setCentralWidget(root)
        self.statusBar().showMessage("Готово · Данные хранятся локально")

    def _refresh_projects(self, select_id: str | None = None) -> None:
        self.projects_list.blockSignals(True)
        self.projects_list.clear()
        selected_item = None
        for project in self.store.list_projects():
            item = QListWidgetItem(project["name"])
            item.setData(Qt.ItemDataRole.UserRole, project["id"])
            item.setToolTip(project.get("source_video_path") or "Исходное видео не выбрано")
            self.projects_list.addItem(item)
            if project["id"] == select_id:
                selected_item = item
        self.projects_list.blockSignals(False)

        if selected_item is not None:
            self.projects_list.setCurrentItem(selected_item)
        elif self.projects_list.count():
            self.projects_list.setCurrentRow(0)
        else:
            self.project_title.setText("Добро пожаловать в AI Reels Factory")
            self.project_details.setText(
                "Создайте первый проект. Он появится в списке слева."
            )

    def _create_project(self) -> None:
        name, accepted = QInputDialog.getText(
            self, "Новый проект", "Название проекта:"
        )
        if not accepted:
            return
        if not name.strip():
            QMessageBox.warning(self, "Пустое название", "Введите название проекта.")
            return

        try:
            available_bytes = free_space_bytes(self.project_root)
            if has_low_disk_space(self.project_root):
                available_gib = available_bytes / (1024**3)
                answer = QMessageBox.warning(
                    self,
                    "Мало свободного места",
                    f"На диске с папкой проектов осталось {available_gib:.1f} ГБ. "
                    "Для обработки видео рекомендуется не менее 10 ГБ свободного места. "
                    "Приложение не будет удалять ваши файлы. Продолжить создание проекта?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                )
                if answer != QMessageBox.StandardButton.Yes:
                    return
        except OSError as exc:
            self.statusBar().showMessage(
                f"Не удалось проверить свободное место: {exc}", 10000
            )

        source_path, _ = QFileDialog.getOpenFileName(
            self,
            "Выберите исходное видео (необязательно)",
            "",
            "Видеофайлы (*.mp4 *.mov *.m4v *.avi *.mkv);;Все файлы (*.*)",
        )
        if source_path:
            self.new_project_button.setEnabled(False)
            self.statusBar().showMessage("Проверка исходного видео…")
            task = MediaInspectionTask(name.strip(), source_path)
            self._media_task = task
            task.signals.succeeded.connect(self._on_video_inspected)
            task.signals.failed.connect(self._on_video_inspection_failed)
            task.signals.finished.connect(self._on_video_inspection_finished)
            QThreadPool.globalInstance().start(task)
            return

        self._save_project(name.strip())


    def _save_project(self, name: str, source_path: str | None = None, media_info=None) -> None:
        try:
            project = self.store.create_project(name, source_path)
            if media_info is not None:
                self.store.save_state(project["id"], {"media_info": media_info.to_dict()})
        except (OSError, ValueError) as exc:
            QMessageBox.critical(self, "Не удалось создать проект", str(exc))
            return

        self._refresh_projects(project["id"])
        self.statusBar().showMessage(f"Проект «{project['name']}» сохранён", 5000)

    def _on_video_inspected(self, name: str, source_path: str, media_info) -> None:
        self._save_project(name, source_path, media_info)

    def _on_video_inspection_failed(self, message: str) -> None:
        QMessageBox.warning(self, "Видео не подходит", message)

    def _on_video_inspection_finished(self) -> None:
        self.new_project_button.setEnabled(True)
        self._media_task = None

    def _setup_player(self) -> None:
        """Подключить локальный видеоплеер Qt Multimedia."""
        self.audio_output = QAudioOutput(self)
        self.player = QMediaPlayer(self)
        self.player.setAudioOutput(self.audio_output)
        self.player.setVideoOutput(self.video_widget)
        self.player.positionChanged.connect(self._on_player_position)
        self.player.durationChanged.connect(self._on_player_duration)
        self.player.playbackStateChanged.connect(self._on_playback_state)
        self.player.errorOccurred.connect(self._on_player_error)

    @staticmethod
    def _format_time(milliseconds: int) -> str:
        seconds = max(0, milliseconds // 1000)
        hours, remainder = divmod(seconds, 3600)
        minutes, seconds = divmod(remainder, 60)
        if hours:
            return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
        return f"{minutes:02d}:{seconds:02d}"

    def _seek_video(self, seconds: int) -> None:
        self.player.setPosition(seconds * 1000)

    def _toggle_playback(self) -> None:
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
        else:
            self.player.play()

    def _on_player_position(self, milliseconds: int) -> None:
        seconds = milliseconds // 1000
        if not self.preview_slider.isSliderDown():
            self.preview_slider.setValue(seconds)
        self.video_time.setText(
            f"{self._format_time(milliseconds)} / "
            f"{self._format_time(self.player.duration())}"
        )

    def _on_player_duration(self, milliseconds: int) -> None:
        self.preview_slider.setRange(0, max(0, milliseconds // 1000))
        self.video_time.setText(
            f"{self._format_time(self.player.position())} / "
            f"{self._format_time(milliseconds)}"
        )

    def _on_playback_state(self, state: QMediaPlayer.PlaybackState) -> None:
        if state == QMediaPlayer.PlaybackState.PlayingState:
            self.play_button.setText("Ⅱ  Пауза")
        else:
            self.play_button.setText("▶  Воспроизвести")

    def _on_player_error(
        self, _error: QMediaPlayer.Error, error_string: str
    ) -> None:
        if error_string:
            self.statusBar().showMessage(
                f"Не удалось воспроизвести видео: {error_string}", 10000
            )

    def _on_segments_changed(self, serialized_segments: dict) -> None:
        current = self.projects_list.currentItem()
        if current is None:
            return
        project_id = current.data(Qt.ItemDataRole.UserRole)
        try:
            collection = SegmentCollection.from_dict(serialized_segments)
            self.store.save_segments(project_id, collection)
        except (KeyError, OSError, TypeError, ValueError) as exc:
            self.statusBar().showMessage(
                f"Не удалось сохранить фрагменты: {exc}", 10000
            )
            return
        self.seek_segment_button.setEnabled(bool(collection.segments))
        self._refresh_variant_editor()
        self.statusBar().showMessage("Изменения фрагментов сохранены", 2500)

    def _refresh_variant_editor(self) -> None:
        current = self.projects_list.currentItem()
        collection = self.segment_table.collection()
        row = self.segment_table.currentRow()
        segment = None
        if collection is not None and row >= 0:
            item = self.segment_table.item(row, 0)
            if item is not None:
                try:
                    segment = collection.get(str(item.data(Qt.ItemDataRole.UserRole)))
                except KeyError:
                    segment = None
        if current is None or segment is None:
            self.variant_editor.set_context(None, [])
            self.export_variants_button.setEnabled(False)
            return
        project_id = str(current.data(Qt.ItemDataRole.UserRole))
        try:
            variants = self.store.get_segment_variants(project_id, segment.id)
            self.variant_editor.set_context(
                segment, self.subtitle_table.blocks(), variants
            )
            self.export_variants_button.setEnabled(
                bool(self.current_video_path)
                and bool(variants.selected_revision_ids)
                and self._variant_export_task is None
            )
        except (KeyError, OSError, TypeError, ValueError) as exc:
            self.variant_editor.set_context(segment, self.subtitle_table.blocks())
            self.statusBar().showMessage(
                f"Не удалось восстановить историю вариантов: {exc}", 10000
            )

    def _start_variant_export(self) -> None:
        current = self.projects_list.currentItem()
        collection = self.segment_table.collection()
        row = self.segment_table.currentRow()
        if current is None or collection is None or row < 0 or not self.current_video_path:
            QMessageBox.information(self, "Нет данных", "Выберите проект с видео и фрагмент.")
            return
        id_item = self.segment_table.item(row, 0)
        if id_item is None:
            return
        segment = collection.get(str(id_item.data(Qt.ItemDataRole.UserRole)))
        project_id = str(current.data(Qt.ItemDataRole.UserRole))
        try:
            variants = self.store.get_segment_variants(project_id, segment.id)
            if not variants.selected_revision_ids:
                raise ValueError("Отметьте хотя бы одну редакцию в таблице вариантов.")
            project = self.store.get_project(project_id)
            needs_speech_timing = variants_require_speech_timing(variants)
            words = []
            if needs_speech_timing:
                transcript = self.store.get_transcript(project_id)
                if transcript is None:
                    raise ValueError(
                        "Для вариантов с сокращением пауз сначала выполните распознавание речи."
                    )
                words = transcript_words_for_export(transcript)
                if not words:
                    raise ValueError(
                        "В транскрипте нет таймкодов слов для сокращения пауз."
                    )
            has_audio = bool(project.get("state", {}).get("media_info", {}).get("has_audio", True))
            output_directory = self.project_root / "Exports" / project_id
            task = VariantExportTask(
                source_path=self.current_video_path,
                output_directory=str(output_directory),
                segment_id=segment.id,
                segment_start=float(segment.start_seconds),
                segment_end=float(segment.end_seconds),
                variants=variants,
                words=words,
                subtitle_blocks=self.subtitle_table.blocks(),
                has_audio=has_audio,
                subtitle_settings=SubtitleSettings.from_dict(
                    project.get("state", {}).get("subtitle_settings", {})
                ),
            )
        except (KeyError, OSError, TypeError, ValueError) as exc:
            QMessageBox.warning(self, "Невозможно начать экспорт", str(exc))
            return
        self._variant_export_task = task
        self.export_variants_button.setEnabled(False)
        self.projects_list.setEnabled(False)
        self.statusBar().showMessage("Экспорт MP4 выполняется локально через FFmpeg…")
        task.signals.succeeded.connect(self._on_variant_export_succeeded)
        task.signals.failed.connect(self._on_variant_export_failed)
        task.signals.finished.connect(self._on_variant_export_finished)
        QThreadPool.globalInstance().start(task)

    def _on_variant_export_succeeded(self, paths: list) -> None:
        self.statusBar().showMessage(
            f"Экспорт завершён: создано {len(paths)} MP4 в {Path(paths[0]).parent if paths else ''}",
            12000,
        )
        QMessageBox.information(
            self, "Экспорт завершён",
            "Созданы файлы:\n" + "\n".join(str(path) for path in paths),
        )

    def _on_variant_export_failed(self, message: str) -> None:
        QMessageBox.warning(self, "Ошибка экспорта MP4", message)

    def _on_variant_export_finished(self) -> None:
        self._variant_export_task = None
        self.projects_list.setEnabled(True)
        self._refresh_variant_editor()
        self.statusBar().showMessage("Экспорт завершён или остановлен с ошибкой.", 5000)

    def _on_variants_changed(self, serialized_variants: dict) -> None:
        current = self.projects_list.currentItem()
        if current is None:
            return
        project_id = str(current.data(Qt.ItemDataRole.UserRole))
        try:
            variants = SegmentVariants.from_dict(serialized_variants)
            self.store.save_segment_variants(project_id, variants)
        except (KeyError, OSError, TypeError, ValueError) as exc:
            self.statusBar().showMessage(
                f"Не удалось сохранить варианты: {exc}", 10000
            )
            return
        collection = self.segment_table.collection()
        row = self.segment_table.currentRow()
        active_segment_id = None
        if collection is not None and row >= 0:
            item = self.segment_table.item(row, 0)
            if item is not None:
                active_segment_id = str(item.data(Qt.ItemDataRole.UserRole))
        self.export_variants_button.setEnabled(
            bool(self.current_video_path)
            and active_segment_id == variants.segment_id
            and bool(variants.selected_revision_ids)
            and self._variant_export_task is None
        )
        self.statusBar().showMessage(
            "История вариантов и выбор для экспорта сохранены", 3000
        )

    def _seek_selected_segment(self) -> None:
        start_seconds = self.segment_table.selected_segment_start()
        if start_seconds is None or not self.current_video_path:
            return
        self.player.pause()
        self.player.setPosition(round(start_seconds * 1000))
        self.statusBar().showMessage(
            f"Переход к отметке {self._format_time(round(start_seconds * 1000))}",
            3000,
        )

    def _confirm_disk_space_for_heavy_task(self, task_name: str) -> bool:
        try:
            available_bytes = free_space_bytes(self.project_root)
        except OSError as exc:
            QMessageBox.warning(
                self,
                "Не удалось проверить диск",
                f"Перед этапом «{task_name}» не удалось проверить свободное место: {exc}",
            )
            return False
        if available_bytes < 10 * 1024**3:
            available_gib = available_bytes / (1024**3)
            QMessageBox.warning(
                self,
                "Недостаточно свободного места",
                f"Перед этапом «{task_name}» обнаружено {available_gib:.1f} ГБ. "
                "Рекомендуется не менее 10 ГБ. Освободите место или измените папку "
                "проектов в настройках. Программа не будет удалять ваши файлы.",
            )
            return False
        return True

    def _start_transcription(self) -> None:
        if not self._confirm_disk_space_for_heavy_task("распознавание речи"):
            return
        current = self.projects_list.currentItem()
        if current is None or not self.current_video_path:
            QMessageBox.information(self, "Нет видео", "Сначала выберите проект с исходным видео.")
            return
        project_id = str(current.data(Qt.ItemDataRole.UserRole))
        try:
            previous_transcript = self.store.get_transcript(project_id)
        except (KeyError, TypeError, ValueError) as exc:
            QMessageBox.warning(self, "Транскрипт недоступен", str(exc))
            return
        if previous_transcript is not None:
            answer = QMessageBox.question(
                self,
                "Повторное распознавание",
                "В проекте уже есть транскрипт. Новая версия будет сохранена в истории, "
                "но текущая таблица субтитров будет заменена результатом нового распознавания. Продолжить?",
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        model_key = str(self.speech_model_combo.currentData())
        model_path = model_directory(application_resource_root(), model_key)
        if not validate_model_directory(model_path):
            QMessageBox.warning(
                self,
                "Модель Whisper не найдена",
                "Выбранная модель не включена в текущую сборку приложения. "
                "Распознавание не будет скачивать файлы из интернета. "
                f"Ожидаемая папка: {model_path}",
            )
            self.speech_progress_label.setText(
                "Модель отсутствует в комплекте. Офлайн-распознавание пока недоступно."
            )
            return
        self._speech_project_id = project_id
        self.transcribe_button.setEnabled(False)
        self.speech_model_combo.setEnabled(False)
        self.projects_list.setEnabled(False)
        self.speech_progress_label.setText("Подготовка локального распознавания…")
        task = SpeechRecognitionTask(
            self.current_video_path,
            model_path,
            language="ru",
            cpu_threads=4,
        )
        self._speech_task = task
        task.signals.progress.connect(self._on_speech_progress)
        task.signals.succeeded.connect(self._on_speech_succeeded)
        task.signals.failed.connect(self._on_speech_failed)
        task.signals.finished.connect(self._on_speech_finished)
        QThreadPool.globalInstance().start(task)

    def _start_semantic_analysis(self) -> None:
        if not self._confirm_disk_space_for_heavy_task("смысловой анализ"):
            return
        current = self.projects_list.currentItem()
        if current is None:
            QMessageBox.information(self, "Нет проекта", "Сначала выберите проект.")
            return
        project_id = str(current.data(Qt.ItemDataRole.UserRole))
        try:
            transcript = self.store.get_transcript(project_id)
            project = self.store.get_project(project_id)
        except (KeyError, OSError, TypeError, ValueError) as exc:
            QMessageBox.warning(self, "Данные проекта недоступны", str(exc))
            return
        if transcript is None or not transcript.segments:
            QMessageBox.information(
                self, "Нет транскрипта",
                "Сначала распознайте речь в исходном видео. Qwen анализирует сохранённый транскрипт."
            )
            return

        state = project.get("state", {})
        media = state.get("media_info") or {}
        try:
            source_duration = float(media["duration_seconds"])
        except (KeyError, TypeError, ValueError):
            QMessageBox.warning(
                self, "Нет длительности видео",
                "В проекте не сохранена длительность исходного видео. Повторно создайте проект с выбранным видео."
            )
            return

        model_key = str(self.semantic_model_combo.currentData())
        model_path = semantic_model_path(application_resource_root(), model_key)
        if not validate_semantic_model(model_path):
            QMessageBox.warning(
                self, "Модель Qwen не найдена",
                "Выбранная GGUF-модель не включена в текущую сборку. "
                "Приложение не будет скачивать модель из интернета. "
                f"Ожидаемый файл: {model_path}"
            )
            self.semantic_progress_label.setText(
                "Локальная модель Qwen отсутствует в комплекте. Смысловой анализ пока недоступен."
            )
            return

        resource_root = application_resource_root()
        server_candidates = (
            resource_root / "llama" / "llama-server.exe",
            resource_root / "llama-server.exe",
            resource_root / "llama" / "bin" / "Release" / "llama-server.exe",
        )
        server_path = next((path for path in server_candidates if path.is_file()), None)
        if server_path is None:
            QMessageBox.warning(
                self, "Локальный движок Qwen не найден",
                "В сборке отсутствует llama-server для CPU с AVX. "
                "Смысловой анализ не будет обращаться к сети. "
                "Ожидаемое расположение: папка llama рядом с приложением."
            )
            self.semantic_progress_label.setText(
                "CPU-движок llama-server ещё не включён в эту сборку."
            )
            return

        self._semantic_project_id = project_id
        self.analyze_button.setEnabled(False)
        self.semantic_model_combo.setEnabled(False)
        self.transcribe_button.setEnabled(False)
        self.speech_model_combo.setEnabled(False)
        self.projects_list.setEnabled(False)
        self.semantic_progress_label.setText("Загрузка локальной Qwen и анализ транскрипта…")
        task = SemanticAnalysisTask(
            transcript,
            executable=server_path,
            model_path=model_path,
            source_duration_seconds=source_duration,
            threads=4,
            context_size=8192,
        )
        self._semantic_task = task
        task.signals.progress.connect(self._on_semantic_progress)
        task.signals.succeeded.connect(self._on_semantic_succeeded)
        task.signals.failed.connect(self._on_semantic_failed)
        task.signals.finished.connect(self._on_semantic_finished)
        QThreadPool.globalInstance().start(task)

    def _on_semantic_progress(self, completed: int, total: int) -> None:
        self.semantic_progress_label.setText(
            f"Анализ транскрипта: часть {completed} из {total}. "
            "Модель работает локально на процессоре."
        )

    def _on_semantic_succeeded(self, serialized_segments: dict) -> None:
        project_id = self._semantic_project_id
        if not project_id:
            return
        try:
            collection = SegmentCollection.from_dict(serialized_segments)
            self.store.save_segments(project_id, collection)
            current = self.projects_list.currentItem()
            if current and current.data(Qt.ItemDataRole.UserRole) == project_id:
                self.segment_table.set_segments(collection)
                self.seek_segment_button.setEnabled(bool(collection.segments))
                if collection.segments:
                    self.segment_table.setCurrentCell(0, 0)
                self._refresh_variant_editor()
            self.semantic_progress_label.setText(
                f"Готово: найдено {len(collection.segments)} кандидатов. "
                "Список сохранён; проверьте границы и рекомендации."
            )
            self.statusBar().showMessage(
                f"Смысловой анализ завершён: {len(collection.segments)} фрагментов", 5000
            )
        except (KeyError, OSError, TypeError, ValueError) as exc:
            self._on_semantic_failed(f"Не удалось сохранить найденные фрагменты: {exc}")

    def _on_semantic_failed(self, message: str) -> None:
        self.semantic_progress_label.setText("Смысловой анализ не завершён.")
        QMessageBox.warning(self, "Ошибка смыслового анализа", message)

    def _on_semantic_finished(self) -> None:
        self.analyze_button.setEnabled(bool(self.projects_list.currentItem()))
        self.semantic_model_combo.setEnabled(True)
        self.transcribe_button.setEnabled(bool(self.current_video_path))
        self.speech_model_combo.setEnabled(True)
        self.projects_list.setEnabled(True)
        self._semantic_task = None
        self._semantic_project_id = None

    def _on_speech_progress(self, seconds: int, text: str) -> None:
        self.speech_progress_label.setText(
            f"Распознавание: {self._format_time(seconds * 1000)} · {text[:100]}"
        )

    def _on_speech_succeeded(self, serialized_transcript: dict) -> None:
        project_id = self._speech_project_id
        if not project_id:
            return
        try:
            transcript = Transcript.from_dict(serialized_transcript)
            self.store.save_transcript(project_id, transcript)
            blocks: list[SubtitleBlock] = []
            for index, segment in enumerate(transcript.segments, start=1):
                words = list(segment.words)
                if not words and segment.text.strip():
                    # Preserve a usable editable fallback if a backend omits word timings.
                    from ai_reels_factory.subtitles import TranscriptWord
                    words = [
                        TranscriptWord(
                            text=segment.text.strip(),
                            start=segment.start,
                            end=segment.end,
                        )
                    ]
                if words:
                    blocks.append(
                        SubtitleBlock(
                            id=f"whisper-{index:06d}",
                            words=words,
                            start=segment.start,
                            end=segment.end,
                        )
                    )
            project = self.store.get_project(project_id)
            state = project.get("state", {})
            state["subtitle_blocks"] = [block.to_dict() for block in blocks]
            self.store.save_state(project_id, state)
            current = self.projects_list.currentItem()
            if current and current.data(Qt.ItemDataRole.UserRole) == project_id:
                self.subtitle_table.set_blocks(blocks)
                self._refresh_variant_editor()
            self.analyze_button.setEnabled(bool(transcript.segments))
            self.semantic_progress_label.setText(
                "Транскрипт готов. Теперь можно запустить локальный смысловой анализ."
            )
            self.speech_progress_label.setText(
                f"Готово: {len(transcript.segments)} фраз, "
                f"{sum(len(block.words) for block in blocks)} редактируемых слов/элементов. "
                "Транскрипт сохранён локально."
            )
            self.statusBar().showMessage("Распознавание завершено, транскрипт сохранён", 5000)
        except (KeyError, OSError, TypeError, ValueError) as exc:
            self._on_speech_failed(f"Не удалось сохранить результат распознавания: {exc}")

    def _on_speech_failed(self, message: str) -> None:
        self.speech_progress_label.setText("Распознавание не завершено.")
        QMessageBox.warning(self, "Ошибка распознавания", message)

    def _on_speech_finished(self) -> None:
        self.transcribe_button.setEnabled(bool(self.current_video_path))
        self.speech_model_combo.setEnabled(True)
        self.projects_list.setEnabled(True)
        self._speech_task = None
        self._speech_project_id = None

    def _on_subtitle_style_changed(self, _index: int = -1) -> None:
        current = self.projects_list.currentItem()
        if current is None:
            return
        project_id = current.data(Qt.ItemDataRole.UserRole)
        try:
            project = self.store.get_project(project_id)
            state = project.get("state", {})
            settings = SubtitleSettings.from_dict(state.get("subtitle_settings", {}))
            settings.style = SubtitleStyle(self.subtitle_style_combo.currentData())
            state["subtitle_settings"] = settings.to_dict()
            self.store.save_state(project_id, state)
        except (KeyError, OSError, TypeError, ValueError) as exc:
            self.statusBar().showMessage(
                f"Не удалось сохранить стиль субтитров: {exc}", 10000
            )

    def _on_subtitles_changed(self, serialized_blocks: list) -> None:
        current = self.projects_list.currentItem()
        if current is None:
            return
        project_id = current.data(Qt.ItemDataRole.UserRole)
        try:
            project = self.store.get_project(project_id)
            state = project.get("state", {})
            state["subtitle_blocks"] = serialized_blocks
            self.store.save_state(project_id, state)
            self._refresh_variant_editor()
        except (KeyError, OSError, ValueError) as exc:
            self.statusBar().showMessage(
                f"Не удалось сохранить правки субтитров: {exc}", 10000
            )
            return
        self.statusBar().showMessage("Правки субтитров сохранены", 2500)

    def _show_project(
        self, current: QListWidgetItem | None, _previous: QListWidgetItem | None
    ) -> None:
        if current is None:
            return
        project_id = current.data(Qt.ItemDataRole.UserRole)
        try:
            project = self.store.get_project(project_id)
        except (KeyError, OSError) as exc:
            QMessageBox.warning(self, "Проект недоступен", str(exc))
            return

        self.project_title.setText(project["name"])
        source = project.get("source_video_path")
        source_text = source if source else "Исходное видео пока не выбрано."
        self.current_video_path = source
        self.transcribe_button.setEnabled(
            bool(source) and self._speech_task is None and self._semantic_task is None
        )
        project_state = project.get("state", {})
        try:
            saved_subtitle_settings = SubtitleSettings.from_dict(
                project_state.get("subtitle_settings", {})
            )
        except (TypeError, ValueError) as exc:
            saved_subtitle_settings = SubtitleSettings()
            self.statusBar().showMessage(
                f"Некорректные настройки субтитров заменены стандартными: {exc}", 8000
            )
        style_blocker = QSignalBlocker(self.subtitle_style_combo)
        self.subtitle_style_combo.setCurrentIndex(
            max(0, self.subtitle_style_combo.findData(saved_subtitle_settings.style.value))
        )
        del style_blocker
        media = project_state.get("media_info")
        try:
            subtitle_blocks = [
                SubtitleBlock.from_dict(item)
                for item in project_state.get("subtitle_blocks", [])
            ]
        except (KeyError, TypeError, ValueError) as exc:
            subtitle_blocks = []
            self.statusBar().showMessage(
                f"Не удалось восстановить субтитры проекта: {exc}", 10000
            )
        self.subtitle_table.set_blocks(subtitle_blocks)
        try:
            saved_transcript = self.store.get_transcript(project_id)
            transcript_versions = self.store.get_transcript_versions(project_id)
        except (KeyError, TypeError, ValueError) as exc:
            saved_transcript = None
            transcript_versions = []
            self.statusBar().showMessage(
                f"Не удалось восстановить транскрипт: {exc}", 10000
            )
        self.analyze_button.setEnabled(
            saved_transcript is not None and self._semantic_task is None
        )
        if saved_transcript is not None:
            self.semantic_progress_label.setText(
                "Транскрипт готов. Можно запустить локальный смысловой анализ; "
                "потребуется включённая в комплект модель Qwen и CPU-движок."
            )
            self.speech_progress_label.setText(
                f"Сохранён транскрипт: {len(saved_transcript.segments)} фраз, "
                f"версий распознавания: {len(transcript_versions)}. "
                "Можно запустить повторное распознавание — история останется."
            )
        else:
            self.semantic_progress_label.setText(
                "Сначала выполните распознавание речи, затем можно будет искать фрагменты."
            )
            self.speech_progress_label.setText(
                "Транскрипт ещё не создан. Выберите локальную модель и нажмите «Распознать видео»."
            )
        try:
            segments = self.store.get_segments(project_id)
        except (KeyError, TypeError, ValueError) as exc:
            segments = None
            self.statusBar().showMessage(
                f"Не удалось восстановить список фрагментов: {exc}", 10000
            )
        self.segment_table.set_segments(segments)
        if segments and segments.segments:
            self.segment_table.setCurrentCell(0, 0)
        self._refresh_variant_editor()
        self.seek_segment_button.setEnabled(
            bool(segments and segments.segments and source)
        )
        self.player.stop()
        if source:
            self.player.setSource(QUrl.fromLocalFile(source))
            self.preview_slider.setEnabled(True)
            self.play_button.setEnabled(True)
            self.video_time.setText("00:00 / 00:00")
        else:
            self.player.setSource(QUrl())
            self.preview_slider.setRange(0, 0)
            self.preview_slider.setEnabled(False)
            self.play_button.setEnabled(False)
            self.video_time.setText("00:00 / 00:00")
        media_text = ""
        if media:
            media_text = (
                f"\nВидео: {media.get('width')}×{media.get('height')}, "
                f"{media.get('frame_rate') or '—'} FPS, "
                f"{media.get('video_codec') or '—'}"
            )
        self.project_details.setText(
            f"Проект сохранён локально.\nИсходный файл: {source_text}"
            f"{media_text}\nСоздан: {project['created_at']}"
        )


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("AI Reels Factory")
    app.setOrganizationName("AI Reels Factory")
    app.setStyle("Fusion")
    app.setStyleSheet(DARK_STYLESHEET)

    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
