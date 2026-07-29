from PySide6.QtWidgets import (QApplication, QMainWindow, QVBoxLayout, QHBoxLayout, 
                               QWidget, QPushButton, QTextEdit, QComboBox, 
                               QCheckBox, QSpinBox, QLabel, QGroupBox, QGridLayout)
from PySide6.QtCore import QTimer, Qt
import sys

# Импортируем наш класс SerialHandler (предполагается, что он в том же файле или импортирован)
from SerialHandlerExtended import SerialHandler  # Замените на ваш фактический импорт

class PWMControlApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.serial_handler = SerialHandler(timeout_ms=100, response_timeout_ms=500)
        self.setup_ui()
        self.connect_signals()
        self.channel_states = [False] * 4  # Состояния 4 каналов
        self.channel_duties = [0] * 4      # Скважность 4 каналов
        
    def setup_ui(self):
        self.setWindowTitle("PWM Channel Control")
        self.setGeometry(100, 100, 800, 600)
        
        central_widget = QWidget()
        main_layout = QVBoxLayout()
        
        # Панель подключения
        connection_group = QGroupBox("Подключение")
        connection_layout = QHBoxLayout()
        
        self.port_combo = QComboBox()
        self.refresh_ports()
        
        self.connect_btn = QPushButton("Подключить")
        self.disconnect_btn = QPushButton("Отключить")
        self.disconnect_btn.setEnabled(False)
        
        connection_layout.addWidget(QLabel("Порт:"))
        connection_layout.addWidget(self.port_combo)
        connection_layout.addWidget(self.connect_btn)
        connection_layout.addWidget(self.disconnect_btn)
        connection_layout.addStretch()
        
        connection_group.setLayout(connection_layout)
        main_layout.addWidget(connection_group)
        
        # Панель управления каналами ШИМ
        pwm_group = QGroupBox("Управление каналами ШИМ")
        pwm_layout = QGridLayout()
        
        # Заголовки таблицы
        pwm_layout.addWidget(QLabel("Канал"), 0, 0, Qt.AlignCenter)
        pwm_layout.addWidget(QLabel("Вкл/Выкл"), 0, 1, Qt.AlignCenter)
        pwm_layout.addWidget(QLabel("Скважность (0-1000)"), 0, 2, Qt.AlignCenter)
        pwm_layout.addWidget(QLabel("Текущее значение"), 0, 3, Qt.AlignCenter)
        pwm_layout.addWidget(QLabel("Действие"), 0, 4, Qt.AlignCenter)
        
        # Создаем элементы управления для 4 каналов
        self.channel_checkboxes = []
        self.channel_spinboxes = []
        self.channel_labels = []
        self.channel_buttons = []
        
        for channel in range(4):
            # Метка канала
            channel_label = QLabel(f"Канал {channel}")
            pwm_layout.addWidget(channel_label, channel + 1, 0, Qt.AlignCenter)
            
            # CheckBox для включения/выключения
            checkbox = QCheckBox()
            checkbox.channel = channel  # Сохраняем номер канала в атрибуте
            self.channel_checkboxes.append(checkbox)
            pwm_layout.addWidget(checkbox, channel + 1, 1, Qt.AlignCenter)
            
            # SpinBox для скважности
            spinbox = QSpinBox()
            spinbox.setRange(0, 1000)
            spinbox.setValue(500)
            spinbox.channel = channel
            self.channel_spinboxes.append(spinbox)
            pwm_layout.addWidget(spinbox, channel + 1, 2, Qt.AlignCenter)
            
            # Метка текущего значения
            value_label = QLabel("Выкл")
            value_label.setAlignment(Qt.AlignCenter)
            self.channel_labels.append(value_label)
            pwm_layout.addWidget(value_label, channel + 1, 3, Qt.AlignCenter)
            
            # Кнопка применения для канала
            apply_btn = QPushButton("Применить")
            apply_btn.channel = channel
            self.channel_buttons.append(apply_btn)
            pwm_layout.addWidget(apply_btn, channel + 1, 4, Qt.AlignCenter)
        
        pwm_group.setLayout(pwm_layout)
        main_layout.addWidget(pwm_group)
        
        # Панель системных команд
        system_group = QGroupBox("Системные команды")
        system_layout = QHBoxLayout()
        
        self.ping_btn = QPushButton("Пинг")
        self.status_btn = QPushButton("Запрос состояния")
        self.reboot_btn = QPushButton("Перезагрузка")
        
        system_layout.addWidget(self.ping_btn)
        system_layout.addWidget(self.status_btn)
        system_layout.addWidget(self.reboot_btn)
        system_layout.addStretch()
        
        system_group.setLayout(system_layout)
        main_layout.addWidget(system_group)
        
        # Лог
        self.log_text = QTextEdit()
        self.log_text.setMaximumHeight(200)
        main_layout.addWidget(QLabel("Лог событий:"))
        main_layout.addWidget(self.log_text)
        
        central_widget.setLayout(main_layout)
        self.setCentralWidget(central_widget)
        
    def connect_signals(self):
        # Подключение порта
        self.connect_btn.clicked.connect(self.connect_port)
        self.disconnect_btn.clicked.connect(self.disconnect_port)
        
        # Каналы ШИМ
        for checkbox in self.channel_checkboxes:
            checkbox.stateChanged.connect(self.on_channel_state_changed)
        
        for spinbox in self.channel_spinboxes:
            spinbox.valueChanged.connect(self.on_duty_changed)
        
        for button in self.channel_buttons:
            button.clicked.connect(self.on_apply_channel)
        
        # Системные команды
        self.ping_btn.clicked.connect(self.send_ping)
        self.status_btn.clicked.connect(self.request_status)
        self.reboot_btn.clicked.connect(self.send_reboot)
        
        # Сигналы от serial handler
        self.serial_handler.command_received.connect(self.on_command_received)
        self.serial_handler.port_error.connect(self.on_port_error)
        self.serial_handler.ack_received.connect(self.on_ack_received)
        self.serial_handler.nack_received.connect(self.on_nack_received)
        self.serial_handler.response_timeout.connect(self.on_response_timeout)
        
    def refresh_ports(self):
        """Обновление списка портов"""
        self.port_combo.clear()
        ports = self.serial_handler.get_available_ports()
        for port in ports:
            self.port_combo.addItem(
                f"{port['name']} - {port['description']}", 
                port['name']
            )
    
    def connect_port(self):
        """Подключение к выбранному порту"""
        port_name = self.port_combo.currentData()
        if port_name and self.serial_handler.open_port(port_name):
            self.log_text.append(f"Подключено к {port_name}")
            self.connect_btn.setEnabled(False)
            self.disconnect_btn.setEnabled(True)
            self.update_ui_connected_state(True)
        else:
            self.log_text.append("Ошибка подключения")
    
    def disconnect_port(self):
        """Отключение от порта"""
        self.serial_handler.close_port()
        self.log_text.append("Отключено")
        self.connect_btn.setEnabled(True)
        self.disconnect_btn.setEnabled(False)
        self.update_ui_connected_state(False)
    
    def update_ui_connected_state(self, connected: bool):
        """Обновление состояния UI в зависимости от подключения"""
        # Блокируем элементы управления если не подключены
        for widget in [*self.channel_checkboxes, *self.channel_spinboxes, 
                      *self.channel_buttons, self.ping_btn, self.status_btn, 
                      self.reboot_btn]:
            widget.setEnabled(connected)
    
    def on_channel_state_changed(self, state):
        """Изменение состояния канала (CheckBox)"""
        checkbox = self.sender()
        channel = checkbox.channel
        enabled = (state == Qt.Checked)
        
        self.channel_states[channel] = enabled
        status_text = f"{self.channel_duties[channel]}" if enabled else "Выкл"
        self.channel_labels[channel].setText(status_text)
        
        # Автоматически отправляем команду при изменении состояния
        if self.serial_handler.is_connected():
            self.serial_handler.set_pwm_channel_state(channel, enabled)
            self.log_text.append(f"Канал {channel}: {'включен' if enabled else 'выключен'}")
    
    def on_duty_changed(self, value):
        """Изменение скважности канала"""
        spinbox = self.sender()
        channel = spinbox.channel
        
        self.channel_duties[channel] = value
        if self.channel_states[channel]:
            self.channel_labels[channel].setText(str(value))
    
    def on_apply_channel(self):
        """Применение настроек канала"""
        button = self.sender()
        channel = button.channel
        
        if self.serial_handler.is_connected():
            # Отправляем команду установки скважности
            self.serial_handler.set_pwm_duty(channel, self.channel_duties[channel])
            self.log_text.append(f"Канал {channel}: скважность установлена {self.channel_duties[channel]}")
    
    def send_ping(self):
        """Отправка ping"""
        if self.serial_handler.is_connected():
            self.serial_handler.send_ping()
            self.log_text.append("Отправлен ping")
    
    def request_status(self):
        """Запрос состояния"""
        if self.serial_handler.is_connected():
            self.serial_handler.request_status()
            self.log_text.append("Запрос состояния")
    
    def send_reboot(self):
        """Перезагрузка"""
        if self.serial_handler.is_connected():
            self.serial_handler.send_reboot()
            self.log_text.append("Отправлена команда перезагрузки")
    
    def on_command_received(self, command: bytes, arguments: bytes):
        """Обработка полученной команды"""
        cmd_byte = command[0]
        self.log_text.append(f"Получена команда: 0x{cmd_byte:02X}, аргументы: {arguments.hex()}")
    
    def on_ack_received(self):
        """Обработка ACK"""
        self.log_text.append("Устройство подтвердило команду (ACK)")
    
    def on_nack_received(self):
        """Обработка NACK"""
        self.log_text.append("Устройство отклонило команду (NACK)")
    
    def on_port_error(self, error_msg: str):
        """Обработка ошибки порта"""
        self.log_text.append(f"Ошибка порта: {error_msg}")
    
    def on_response_timeout(self):
        """Таймаут ожидания ответа"""
        self.log_text.append("Таймаут ожидания ответа от устройства")

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = PWMControlApp()
    window.show()
    sys.exit(app.exec())