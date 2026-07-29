# try:
#     cnt = 0
#     fails = 0
#     succcess = 0
#     while True:
#         print(f"Pass {cnt}\tFails {fails}\tSuccess {succcess}\n\n")
#         ser.write(b'\x04\x02\x00\x00\x55')
#         time.sleep(0.2)
#         data = ser.read_all()
#         print("data ", data)
#         if CheckResp(data) == True:
#             succcess += 1
#         else:
#             fails += 1
#         cnt += 1
#         time.sleep(0.2)

# except KeyboardInterrupt:
#     pass
# finally:
#     print("Close..")
#     ser.close()

from PySide6.QtWidgets import QApplication, QMainWindow, QVBoxLayout, QWidget, QPushButton, QTextEdit, QComboBox, QSpinBox
import sys
from SerialHandler import SerialHandler

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.serial_handler = SerialHandler(timeout_ms=50)
        self.setup_ui()
        self.connect_signals()
        
    def setup_ui(self):
        self.setWindowTitle("Serial Port with Command Protocol")
        self.setGeometry(100, 100, 800, 600)
        
        central_widget = QWidget()
        layout = QVBoxLayout()
        
        # Выбор порта
        self.port_combo = QComboBox()
        self.refresh_ports()
        layout.addWidget(self.port_combo)
        
        # Кнопки управления
        self.connect_btn = QPushButton("Подключить")
        self.disconnect_btn = QPushButton("Отключить")
        self.test_btn = QPushButton("Отправить тестовую команду")
        
        layout.addWidget(self.connect_btn)
        layout.addWidget(self.disconnect_btn)
        layout.addWidget(self.test_btn)
        
        # Текстовое поле для логов
        self.log_text = QTextEdit()
        layout.addWidget(self.log_text)
        
        central_widget.setLayout(layout)
        self.setCentralWidget(central_widget)
        
    def connect_signals(self):
        self.connect_btn.clicked.connect(self.connect_port)
        self.disconnect_btn.clicked.connect(self.disconnect_port)
        self.test_btn.clicked.connect(self.send_test_command)
        
        # Сигналы от serial handler
        self.serial_handler.command_received.connect(self.on_command_received)
        self.serial_handler.crc_error.connect(self.on_crc_error)
        self.serial_handler.port_error.connect(self.on_port_error)
        self.serial_handler.raw_data_received.connect(self.on_raw_data)
        self.serial_handler.response_timeout.connect(lambda: print("Таймаут ответа!"))
    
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
        else:
            self.log_text.append("Ошибка подключения")
    
    def disconnect_port(self):
        """Отключение от порта"""
        self.serial_handler.close_port()
        self.log_text.append("Отключено")
    
    def send_test_command(self):
        """Отправка тестовой команды"""
        # Команда 0x01 с аргументами 0xAA, 0xBB, 0xCC
        if self.serial_handler.send_command(0x04, b'\x02\x00\x00\x55'):
        # self.serial_handler.send_raw_data(b'\x04\x02\x00\x00\x55')
            self.log_text.append("Тестовая команда отправлена")
    
    def on_command_received(self, command: bytes, arguments: bytes):
        """Обработка полученной команды"""
        cmd_byte = command[0]
        self.log_text.append(
            f"Получена команда: 0x{cmd_byte:02X}, "
            f"аргументы: {arguments.hex()}"
        )
    
    def on_crc_error(self, data: bytes):
        """Обработка ошибки CRC"""
        self.log_text.append(f"Ошибка CRC в данных: {data.hex()}")
    
    def on_port_error(self, error_msg: str):
        """Обработка ошибки порта"""
        self.log_text.append(f"Ошибка порта: {error_msg}")
    
    def on_raw_data(self, data: bytes):
        """Обработка сырых данных (для отладки)"""
        # Для отладки можно включить вывод сырых данных
        # self.log_text.append(f"RAW: {data.hex()}")

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())