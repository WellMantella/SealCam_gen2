import sys
import logging
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QVBoxLayout, QHBoxLayout,
    QWidget, QPushButton, QTextEdit, QComboBox,
    QCheckBox, QSpinBox, QLabel, QGroupBox, QGridLayout,
    QRadioButton
)
from PySide6.QtCore import Qt

# Импортируем ваш обновлённый модуль
from serial_processor import CommandManager, CustomColoredFormatter  # ← убедитесь, что CustomColoredFormatter доступен

class PWMControlApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setup_logging()  # ← настраиваем логирование ДО создания CommandManager
        self.command_manager = CommandManager(response_timeout=1.0)
        self.setup_ui()
        self.connect_signals()

    def setup_logging(self):
        """Настройка цветного консольного логирования"""
        handler = logging.StreamHandler()
        handler.setFormatter(CustomColoredFormatter())
        logging.basicConfig(level=logging.DEBUG, handlers=[handler])

    def on_mode_changed(self):
    # Находим выбранную кнопку
        for radio in self.mode_buttons:
            if radio.isChecked():
                mode = radio.mode_value
                break
        else:
            return  # ничего не выбрано

        def response_callback(payload):
            self.log_text.append(f"Режим успешно установлен: {mode}")

        def timeout_callback():
            self.log_text.append(f"Таймаут при установке режима {mode}")

        self.command_manager.send_command(
            code=0x20,
            payload=bytes([mode]),
            response_callback=response_callback,
            timeout_callback=timeout_callback
        )

    def setup_ui(self):
        self.setWindowTitle("PWM Control with Async Command Manager")
        self.setGeometry(100, 100, 600, 400)
        
        central_widget = QWidget()
        layout = QVBoxLayout()
        
        # Панель подключения
        connection_layout = QHBoxLayout()
        self.port_combo = QComboBox()
        self.refresh_ports()
        self.connect_btn = QPushButton("Connect")
        self.disconnect_btn = QPushButton("Disconnect")
        self.disconnect_btn.setEnabled(False)
        
        connection_layout.addWidget(QLabel("Port:"))
        connection_layout.addWidget(self.port_combo)
        connection_layout.addWidget(self.connect_btn)
        connection_layout.addWidget(self.disconnect_btn)
        layout.addLayout(connection_layout)

        # Режим работы
        mode_group = QGroupBox("Режим работы")
        mode_layout = QHBoxLayout()

        self.mode_buttons = []
        modes = [
            ("Освещение", 0),
            ("Задержки", 1),
            ("Работа", 2),
            ("Пауза", 3),
        ]

        for label, mode_id in modes:
            radio = QRadioButton(label)
            if mode_id == 0:
                radio.setChecked(True)
            radio.mode_value = mode_id
            radio.clicked.connect(self.on_mode_changed)  # ← ВОТ ЭТО ИЗМЕНЕНИЕ
            self.mode_buttons.append(radio)
            mode_layout.addWidget(radio)

        mode_group.setLayout(mode_layout)
        layout.addWidget(mode_group)
        
        # Управление PWM каналами
        pwm_group = QGroupBox("PWM Channel Control")
        pwm_layout = QGridLayout()
        
        # Создаем элементы для 4 каналов
        self.channel_widgets = []
        for i in range(12):
            channel_layout = QHBoxLayout()
            
            checkbox = QCheckBox(f"Channel {i}")
            spinbox = QSpinBox()
            spinbox.setRange(0, 1024)
            spinbox.setValue(512)
            apply_btn = QPushButton("Apply")
            
            # Сохраняем ссылки на виджеты
            channel_widget = {
                'checkbox': checkbox,
                'spinbox': spinbox,
                'button': apply_btn,
                'channel': i
            }
            self.channel_widgets.append(channel_widget)
            
            channel_layout.addWidget(checkbox)
            channel_layout.addWidget(QLabel("Duty:"))
            channel_layout.addWidget(spinbox)
            channel_layout.addWidget(apply_btn)
            
            pwm_layout.addLayout(channel_layout, i, 0)
        
        pwm_group.setLayout(pwm_layout)
        layout.addWidget(pwm_group)
        
        # Системные команды
        system_layout = QHBoxLayout()
        self.ping_btn = QPushButton("Ping")
        self.status_btn = QPushButton("Status")
        system_layout.addWidget(self.ping_btn)
        system_layout.addWidget(self.status_btn)
        system_layout.addStretch()
        layout.addLayout(system_layout)
        
        # Лог
        self.log_text = QTextEdit()
        layout.addWidget(QLabel("Log:"))
        layout.addWidget(self.log_text)
        
        central_widget.setLayout(layout)
        self.setCentralWidget(central_widget)

    def connect_signals(self):
        self.connect_btn.clicked.connect(self.connect_port)
        self.disconnect_btn.clicked.connect(self.disconnect_port)
        self.ping_btn.clicked.connect(self.send_ping)
        self.status_btn.clicked.connect(self.request_status)
        
        # Подключаем обработчики для каналов PWM
        for widget in self.channel_widgets:
            widget['checkbox'].stateChanged.connect(
                lambda state, ch=widget['channel']: self.on_channel_state_changed(state, ch)
            )
            widget['button'].clicked.connect(
                lambda checked=False, ch=widget['channel']: self.on_apply_duty(ch)
            )
        
        # Сигналы от command manager
        self.command_manager.event_received.connect(self.on_event_received)
        self.command_manager.command_response.connect(self.on_command_response)
        self.command_manager.command_timeout.connect(self.on_command_timeout)
        self.command_manager.port_error.connect(self.on_port_error)
    
    def refresh_ports(self):
        """Обновление списка портов"""
        self.port_combo.clear()
        ports = self.command_manager.get_available_ports()
        for port in ports:
            display_name = f"{port['name']} - {port['description']}" if port['description'] else port['name']
            self.port_combo.addItem(display_name, port['name'])
    
    def connect_port(self):
        """Подключение к порту"""
        port_name = self.port_combo.currentData()
        if port_name and self.command_manager.start(port_name):
            self.log_text.append(f"Connected to {port_name}")
            self.connect_btn.setEnabled(False)
            self.disconnect_btn.setEnabled(True)
        else:
            self.log_text.append("Connection failed")
    
    def disconnect_port(self):
        """Отключение от порта"""
        self.command_manager.stop()
        self.log_text.append("Disconnected")
        self.connect_btn.setEnabled(True)
        self.disconnect_btn.setEnabled(False)
    
    def on_channel_state_changed(self, state, channel):
        """Изменение состояния канала PWM"""
        enabled = (state == 2)  # Qt.Checked value
        
        def response_callback(payload):
            self.log_text.append(f"Channel {channel} {'enabled' if enabled else 'disabled'}")
        
        def timeout_callback():
            self.log_text.append(f"Timeout setting channel {channel} state")
        
        self.command_manager.send_command(
            code=0x04,  # Команда включения/выключения канала PWM
            payload=bytes([channel, 1 if enabled else 0]),
            response_callback=response_callback,
            timeout_callback=timeout_callback
        )
    
    def on_apply_duty(self, channel):
        """Применение скважности для канала"""
        spinbox = self.channel_widgets[channel]['spinbox']
        duty = spinbox.value()
        
        duty_low = duty & 0xFF
        duty_high = (duty >> 8) & 0xFF
        
        def response_callback(payload):
            self.log_text.append(f"Channel {channel} duty set to {duty}")
        
        def timeout_callback():
            self.log_text.append(f"Timeout setting channel {channel} duty")
        
        self.command_manager.send_command(
            code=0x03,  # Команда установки скважности PWM
            payload=bytes([channel, duty_low, duty_high]),
            response_callback=response_callback,
            timeout_callback=timeout_callback
        )
    
    def send_ping(self):
        """Отправка ping команды"""
        def response_callback(payload):
            self.log_text.append("Ping response received")
        
        def timeout_callback():
            self.log_text.append("Ping timeout")
        
        self.command_manager.send_command(
            code=0xFF,  # Ping command
            response_callback=response_callback,
            timeout_callback=timeout_callback
        )
    
    def request_status(self):
        """Запрос статуса"""
        def response_callback(payload):
            self.log_text.append(f"Status response: {payload.hex()}")
        
        def timeout_callback():
            self.log_text.append("Status request timeout")
        
        self.command_manager.send_command(
            code=0xFE,  # Status command
            response_callback=response_callback,
            timeout_callback=timeout_callback
        )
    
    def on_event_received(self, command: bytes, payload: bytes):
        """Обработка событий/уведомлений"""
        cmd_code = command[0]
        if cmd_code == 0x10:
            self.log_text.append("Event: Frame ready")
        elif cmd_code == 0x11:
            self.log_text.append("Event: No defect")
        elif cmd_code == 0x12:
            self.log_text.append("Event: Defect detected")
        else:
            self.log_text.append(f"Unknown event: 0x{cmd_code:02X}, data: {payload.hex()}")
    
    def on_command_response(self, cmd_code: int, sent_payload: bytes, response: bytes):
        """Обработка ответов на команды"""
        self.log_text.append(f"Response to 0x{cmd_code:02X}: {response.hex()}")
    
    def on_command_timeout(self, cmd_code: int, sent_payload: bytes):
        """Обработка таймаутов команд"""
        self.log_text.append(f"Timeout for command 0x{cmd_code:02X}")
    
    def on_port_error(self, error_msg: str):
        """Обработка ошибок порта"""
        self.log_text.append(f"Port error: {error_msg}")


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = PWMControlApp()
    window.show()
    sys.exit(app.exec())