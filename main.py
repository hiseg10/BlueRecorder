import os
import sys
from PyQt6.QtWidgets import (QApplication, QMainWindow, QPushButton, QVBoxLayout, 
                             QWidget, QComboBox, QLabel, QHBoxLayout, QCheckBox, QRubberBand, QFileDialog,
                             QSystemTrayIcon, QMenu)
from PyQt6.QtCore import Qt, QSize, QPoint, QRect
from PyQt6.QtGui import QGuiApplication, QAction, QIcon
from audio_manager import AudioManager
from recorder import RecorderThread
import styles
import settings_manager
import autostart
from PyQt6.QtWidgets import QDialog, QSpinBox, QFormLayout, QDialogButtonBox, QLineEdit


def load_app_icon():
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    for name in ("icon.ico", "icon.png"):
        path = os.path.join(base, "assets", name)
        if os.path.exists(path):
            return QIcon(path)
    return QIcon()

class AreaSelector(QWidget):
    """Janela transparente para selecionar região da tela"""
    def __init__(self, callback):
        super().__init__()
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setWindowOpacity(0.3)
        self.setStyleSheet("background-color: black;")
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.showFullScreen()
        
        self.callback = callback
        self.start_pos = None
        self.rubber_band = QRubberBand(QRubberBand.Shape.Rectangle, self)

    def mousePressEvent(self, event):
        self.start_pos = event.pos()
        self.rubber_band.setGeometry(QRect(self.start_pos, QSize()))
        self.rubber_band.show()

    def mouseMoveEvent(self, event):
        self.rubber_band.setGeometry(QRect(self.start_pos, event.pos()).normalized())

    def mouseReleaseEvent(self, event):
        rect = self.rubber_band.geometry().normalized()
        self.callback((rect.x(), rect.y(), rect.width(), rect.height()))
        self.close()

class SettingsDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Configurações Avançadas")
        self.setFixedWidth(300)
        self.setStyleSheet(styles.MAIN_STYLE)
        self.settings = settings_manager.load_settings()
        self.init_ui()

    def init_ui(self):
        layout = QFormLayout(self)
        
        self.spin_fps = QSpinBox()
        self.spin_fps.setRange(1, 60)
        self.spin_fps.setValue(self.settings.get("fps", 30))
        layout.addRow("FPS:", self.spin_fps)
        
        self.combo_bitrate = QComboBox()
        self.combo_bitrate.addItems(["128k", "192k", "256k", "320k"])
        self.combo_bitrate.setCurrentText(self.settings.get("audio_bitrate", "192k"))
        layout.addRow("Bitrate Áudio:", self.combo_bitrate)
        
        self.combo_preset = QComboBox()
        self.combo_preset.addItems(["ultrafast", "superfast", "veryfast", "faster", "fast", "medium"])
        self.combo_preset.setCurrentText(self.settings.get("video_preset", "ultrafast"))
        layout.addRow("Preset Vídeo:", self.combo_preset)

        self.chk_autostart = QCheckBox("Iniciar com o Windows (bandeja)")
        self.chk_autostart.setChecked(autostart.is_enabled())
        layout.addRow(self.chk_autostart)
        
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Save).setText("Salvar")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def save(self):
        new_settings = {
            "fps": self.spin_fps.value(),
            "audio_bitrate": self.combo_bitrate.currentText(),
            "video_preset": self.combo_preset.currentText(),
            "audio_samplerate": 48000 # Mantido fixo por segurança por enquanto
        }
        settings_manager.save_settings(new_settings)
        autostart.set_enabled(self.chk_autostart.isChecked())
        if getattr(self.parent(), "sync_autostart_action", None):
            self.parent().sync_autostart_action()
        self.accept()

class BlueRecorderPy(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Blue Recorder - Python")
        self.setFixedSize(440, 360) # Aumentado levemente para acomodar o layout de região expandido
        self.setWindowIcon(load_app_icon())
        
        # Detecta resolução da tela primária
        screen = QGuiApplication.primaryScreen()
        self.screen_res = f"{screen.size().width()}x{screen.size().height()}"
        
        self.recorder_thread = None
        self.selected_region = None
        self.area_selector = None
        self.audio_manager = AudioManager()
        self.tray_icon = None
        self._force_quit = False
        self._tray_notice_shown = False
        
        self.save_path = os.path.join(os.path.expanduser("~"), "Videos")
        if not os.path.exists(self.save_path):
            self.save_path = os.getcwd()
            
        self.init_ui()
        self.init_tray()

    def init_ui(self):
        self.setStyleSheet(styles.MAIN_STYLE)
        central_widget = QWidget()
        layout = QVBoxLayout(central_widget)
        layout.setContentsMargins(30, 30, 30, 30)

        # Header
        header_layout = QHBoxLayout()
        title = QLabel("Blue Recorder")
        title.setStyleSheet("font-size: 18px; font-weight: bold; color: #2196F3;")
        
        self.btn_settings = QPushButton("⚙️")
        self.btn_settings.setFixedSize(30, 30)
        self.btn_settings.setStyleSheet(styles.BTN_SECONDARY)
        self.btn_settings.clicked.connect(self.open_settings)
        
        header_layout.addWidget(title, 1)
        header_layout.addWidget(self.btn_settings)
        layout.addLayout(header_layout)

        # Formato
        fmt_layout = QHBoxLayout()
        fmt_layout.addWidget(QLabel("Formato:"))
        self.combo_format = QComboBox()
        self.combo_format.addItems(["MP4", "MKV", "AVI", "WEBM"])
        self.combo_format.setStyleSheet(styles.COMBO_STYLE)
        fmt_layout.addWidget(self.combo_format)
        layout.addLayout(fmt_layout)

        # Áudio
        audio_layout = QHBoxLayout()
        self.check_audio = QCheckBox("Habilitar Áudio")
        self.check_audio.stateChanged.connect(self.update_audio_ui)
        self.combo_audio = QComboBox()
        self.combo_audio.setStyleSheet(styles.COMBO_STYLE)
        self.combo_audio.setEnabled(False) # Começa desativado por padrão até marcar o CheckBox
        
        audio_layout.addWidget(self.check_audio)
        audio_layout.addWidget(self.combo_audio, 1)
        layout.addLayout(audio_layout)

        # Local de Salvamento
        save_layout = QHBoxLayout()
        save_layout.addWidget(QLabel("Salvar em:"))
        self.label_save_path = QLabel(self.save_path)
        self.label_save_path.setStyleSheet("color: #aaa; font-size: 11px;")
        self.btn_browse = QPushButton("...")
        self.btn_browse.setFixedSize(30, 25)
        self.btn_browse.setStyleSheet(styles.BTN_SECONDARY)
        self.btn_browse.clicked.connect(self.select_save_path)
        save_layout.addWidget(self.label_save_path, 1)
        save_layout.addWidget(self.btn_browse)
        layout.addLayout(save_layout)

        # Região de Captura (Layout integrado com botão de Limpeza)
        region_container_layout = QHBoxLayout()
        self.label_region = QLabel(f"Tela Cheia ({self.screen_res})")
        self.label_region.setStyleSheet("color: #8a8a9e; font-size: 11px;")
        
        self.btn_area = QPushButton("Selecionar Área")
        self.btn_area.setStyleSheet(styles.BTN_SECONDARY)
        self.btn_area.clicked.connect(self.start_area_selection)
        
        self.btn_clear_region = QPushButton("X")
        self.btn_clear_region.setFixedSize(22, 22)
        self.btn_clear_region.setStyleSheet("background-color: #3a3a4a; color: #ff5555; font-weight: bold; border-radius: 4px; border: none;")
        self.btn_clear_region.setVisible(False) # Só aparece se houver região personalizada
        self.btn_clear_region.clicked.connect(self.clear_region)
        
        region_container_layout.addWidget(self.label_region, 1)
        region_container_layout.addWidget(self.btn_clear_region)
        region_container_layout.addWidget(self.btn_area)
        layout.addLayout(region_container_layout)

        # Timer (Novo)
        self.label_timer = QLabel("00:00:00")
        self.label_timer.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.label_timer.setStyleSheet("font-size: 24px; font-weight: bold; color: #f44336; margin-top: 5px;")
        self.label_timer.setVisible(False)
        layout.addWidget(self.label_timer)

        # Status
        self.label_status = QLabel("Pronto")
        self.label_status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.label_status.setStyleSheet("color: #8a8a9e; font-style: italic;")
        layout.addWidget(self.label_status)

        # Botão Record
        self.btn_record = QPushButton("Iniciar Gravação")
        self.btn_record.setStyleSheet(styles.BTN_START)
        self.btn_record.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_record.clicked.connect(self.toggle_recording)
        layout.addWidget(self.btn_record)

        self.refresh_audio_devices()
        self.setCentralWidget(central_widget)

    def init_tray(self):
        if not QSystemTrayIcon.isSystemTrayAvailable():
            self.tray_icon = None
            return

        self.tray_icon = QSystemTrayIcon(self)
        self.tray_icon.setIcon(load_app_icon() or self.windowIcon())
        self.tray_icon.setToolTip("Blue Recorder")

        menu = QMenu()

        self.act_show = QAction("Mostrar Janela", self)
        self.act_show.triggered.connect(self.show_window)
        menu.addAction(self.act_show)

        self.act_record = QAction("Iniciar Gravação", self)
        self.act_record.triggered.connect(self.toggle_recording)
        menu.addAction(self.act_record)

        menu.addSeparator()

        self.act_autostart = QAction("Iniciar com o Windows", self)
        self.act_autostart.setCheckable(True)
        self.act_autostart.setChecked(autostart.is_enabled())
        self.act_autostart.toggled.connect(self.toggle_autostart)
        menu.addAction(self.act_autostart)

        menu.addSeparator()

        self.act_quit = QAction("Sair", self)
        self.act_quit.triggered.connect(self.quit_app)
        menu.addAction(self.act_quit)

        self.tray_menu = menu
        self.tray_icon.setContextMenu(menu)
        self.tray_icon.activated.connect(self.on_tray_activated)
        self.tray_icon.show()
        self.refresh_tray_state()

    def sync_autostart_action(self):
        if self.tray_icon is None or not hasattr(self, "act_autostart"):
            return
        self.act_autostart.blockSignals(True)
        self.act_autostart.setChecked(autostart.is_enabled())
        self.act_autostart.blockSignals(False)

    def toggle_autostart(self, checked):
        ok = autostart.set_enabled(checked)
        if not ok:
            self.act_autostart.blockSignals(True)
            self.act_autostart.setChecked(not checked)
            self.act_autostart.blockSignals(False)
            self.update_status("Erro: não foi possível alterar o início automático.")
        else:
            self.update_status("Início com o Windows ativado." if checked else "Início com o Windows desativado.")

    def on_tray_activated(self, reason):
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            if self.isVisible() and not self.isMinimized():
                self.hide()
            else:
                self.show_window()

    def show_window(self):
        self.showNormal()
        self.activateWindow()
        self.raise_()

    def refresh_tray_state(self):
        if self.tray_icon is None:
            return
        running = self.recorder_thread is not None and self.recorder_thread.isRunning()
        if hasattr(self, "act_record"):
            self.act_record.setText("Parar Gravação" if running else "Iniciar Gravação")
        self.tray_icon.setToolTip("Blue Recorder - Gravando..." if running else "Blue Recorder")

    def quit_app(self):
        self._force_quit = True
        if self.recorder_thread is not None and self.recorder_thread.isRunning():
            try:
                self.recorder_thread.stop()
            except Exception:
                pass
        self.close()
        QApplication.instance().quit()

    def closeEvent(self, event):
        if (not self._force_quit and self.tray_icon is not None and self.tray_icon.isVisible()):
            event.ignore()
            self.hide()
            if not self._tray_notice_shown:
                self._tray_notice_shown = True
                self.tray_icon.showMessage(
                    "Blue Recorder",
                    "Minimizado para a bandeja. Clique no ícone para reabrir.",
                    QSystemTrayIcon.MessageIcon.Information,
                    2500,
                )
            return
        if self.recorder_thread is not None and self.recorder_thread.isRunning():
            try:
                self.recorder_thread.stop()
            except Exception:
                pass
        event.accept()

    def open_settings(self):
        dialog = SettingsDialog(self)
        dialog.exec()

    def start_area_selection(self):
        self.area_selector = AreaSelector(self.on_area_selected)

    def refresh_audio_devices(self):
        self.combo_audio.clear()
        
        pronto, msg = self.audio_manager.check_system_dependencies()
        if not pronto:
            self.combo_audio.addItem("Erro de dependência")
            self.label_status.setText(msg)
            return

        config = self.audio_manager.get_best_audio_setup()
        self.combo_audio.addItem("Sem Áudio (Mudo)", userData=None)

        # CORREÇÃO: Tratando dev como dicionário {"name": ..., "id": ...}
        for dev in config["all_inputs"]:
            self.combo_audio.addItem(f"🎤 {dev['name']}", userData=dev['id'])
            
        outputs = self.audio_manager.get_system_outputs()
        for dev in outputs:
            self.combo_audio.addItem(f"💻 {dev['name']} (Som do Sistema)", userData=dev['id'])

        self.check_audio.setEnabled(self.combo_audio.count() > 1)
        
        if config.get("privacy_blocked"):
            self.label_status.setText("⚠️ Acesso ao Microfone bloqueado no Windows")
            self.label_status.setStyleSheet("color: #ff9800; font-weight: bold;")
            self.label_status.setToolTip("Verifique Configurações > Privacidade > Microfone\nAtive 'Permitir que aplicativos de área de trabalho acessem seu microfone'")

    def update_audio_ui(self):
        self.combo_audio.setEnabled(self.check_audio.isChecked())

    def select_save_path(self):
        path = QFileDialog.getExistingDirectory(self, "Selecionar Pasta de Destino", self.save_path)
        if path:
            self.save_path = path
            self.label_save_path.setText(self.save_path)

    def on_area_selected(self, region):
        self.selected_region = region
        if region[2] > 0 and region[3] > 0:
            self.label_region.setText(f"Região: {region[2]}x{region[3]} em {region[0]},{region[1]}")
            self.label_region.setStyleSheet("color: #2196F3; font-weight: bold; font-size: 11px;")
            self.btn_clear_region.setVisible(True)
        else:
            self.clear_region()

    def clear_region(self):
        self.selected_region = None
        self.label_region.setText(f"Tela Cheia ({self.screen_res})")
        self.label_region.setStyleSheet("color: #8a8a9e; font-size: 11px;")
        self.btn_clear_region.setVisible(False)

    def toggle_recording(self):
        if self.recorder_thread is None or not self.recorder_thread.isRunning():
            fmt = self.combo_format.currentText()
            use_audio = self.check_audio.isChecked()
            audio_dev = self.combo_audio.currentData() if use_audio else None
            
            # CORREÇÃO: Validação segura da string do dispositivo
            if use_audio and not audio_dev:
                self.update_status("Erro: Selecione um driver de áudio válido.")
                return
            
            settings = settings_manager.load_settings()
            self.recorder_thread = RecorderThread(
                output_format=fmt, 
                resolution=self.screen_res,
                use_audio=use_audio,
                region=self.selected_region,
                output_dir=self.save_path,
                audio_device=audio_dev,
                fps=settings.get("fps", 30),
                audio_bitrate=settings.get("audio_bitrate", "192k"),
                video_preset=settings.get("video_preset", "ultrafast")
            )
            self.recorder_thread.status_changed.connect(self.update_status)
            self.recorder_thread.timer_updated.connect(self.update_timer_label)
            self.recorder_thread.finished_recording.connect(lambda f: (self.update_status(f"Salvo: {os.path.basename(f)}"), self.refresh_tray_state()))
            
            self.recorder_thread.start()
            self.label_timer.setVisible(True)
            self.label_timer.setText("00:00:00")
            self.btn_record.setText("Parar Gravação")
            self.btn_record.setStyleSheet(styles.BTN_STOP)
            self.refresh_tray_state()
        else:
            self.recorder_thread.stop()
            self.label_timer.setVisible(False)
            self.btn_record.setText("Iniciar Gravação")
            self.btn_record.setStyleSheet(styles.BTN_START)
            self.refresh_tray_state()

    def update_status(self, message):
        self.label_status.setText(message)
        if "Erro" in message:
            self.label_status.setStyleSheet("color: #f44336; font-weight: bold;")
        elif "Gravando" in message or "Gravando..." in message:
            self.label_status.setStyleSheet("color: #f44336; font-weight: bold;")
        elif "Salvo" in message:
            self.label_status.setStyleSheet("color: #4CAF50; font-weight: bold;")
        else:
            self.label_status.setStyleSheet("color: #8a8a9e;")

    def update_timer_label(self, time_str):
        self.label_timer.setText(time_str)

if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setWindowIcon(load_app_icon())

    start_hidden = any(arg in ("--tray", "--minimized", "--hidden") for arg in sys.argv[1:])

    window = BlueRecorderPy()

    if window.tray_icon is not None:
        app.setQuitOnLastWindowClosed(False)

    if start_hidden and window.tray_icon is not None:
        window.hide()
    else:
        window.show()

    sys.exit(app.exec())