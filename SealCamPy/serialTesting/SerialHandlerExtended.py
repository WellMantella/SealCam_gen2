from PySide6.QtSerialPort import QSerialPort, QSerialPortInfo
from PySide6.QtCore import QObject, Signal, QTimer, QByteArray
from typing import Optional, List
import time

class SerialHandler(QObject):
    """
    Класс для работы с последовательным портом с поддержкой протокола команд
    """
    # Сигналы для входящих команд
    command_received = Signal(bytes, bytes)  # Сигнал с командой и аргументами
    crc_error = Signal(bytes)                # Сигнал при ошибке CRC
    port_error = Signal(str)                 # Сигнал при ошибке порта
    raw_data_received = Signal(bytes)        # Сигнал с сырыми данными (для отладки)
    response_timeout = Signal()              # Сигнал таймаута ожидания ответа
    
    # Сигналы для специфичных ответов
    ack_received = Signal()                  # ACK (0x80)
    nack_received = Signal()                 # NACK (0x81) 
    nack_crc_received = Signal()             # NACK+CRC (0x82)
    
    def __init__(self, timeout_ms: int = 500, response_timeout_ms: int = 1000, parent=None):
        super().__init__(parent)
        self.serial = QSerialPort()
        self._buffer = QByteArray()
        self._timeout_ms = timeout_ms
        self._response_timeout_ms = response_timeout_ms
        self._expecting_response = False
        self._setup_serial()
        self._setup_timers()
        
    def _setup_serial(self):
        """Настройка последовательного порта"""
        self.serial.setBaudRate(9600)
        self.serial.setDataBits(QSerialPort.Data8)
        self.serial.setParity(QSerialPort.NoParity)
        self.serial.setStopBits(QSerialPort.OneStop)
        self.serial.setFlowControl(QSerialPort.NoFlowControl)
        
        # Подключаем сигналы
        self.serial.readyRead.connect(self._on_data_received)
        self.serial.errorOccurred.connect(self._on_error)
    
    def _setup_timers(self):
        """Настройка таймеров"""
        # Таймер для обработки буфера по таймауту получения данных
        self._data_timeout_timer = QTimer()
        self._data_timeout_timer.setSingleShot(True)
        self._data_timeout_timer.timeout.connect(self._process_buffer)
        
        # Таймер для ожидания ответа после отправки команды
        self._response_timer = QTimer()
        self._response_timer.setSingleShot(True)
        self._response_timer.timeout.connect(self._on_response_timeout)
    
    def crc8_calc(self, data: bytes) -> bytes:
        """
        Расчет CRC-8 (совместим с вашей C-функцией)
        """
        crc = 0xFF
        for byte in data:
            crc ^= byte
            for _ in range(8):
                if crc & 0x80:
                    crc = ((crc << 1) & 0xFF) ^ 0x31
                else:
                    crc = (crc << 1) & 0xFF
        return bytes([crc])
    
    def open_port(self, port_name: str, baudrate: int = 9600) -> bool:
        """
        Открытие порта
        """
        self.serial.setPortName(port_name)
        self.serial.setBaudRate(baudrate)
        
        if self.serial.open(QSerialPort.ReadWrite):
            self._clear_buffer()
            return True
        else:
            self.port_error.emit(f"Не удалось открыть порт: {self.serial.errorString()}")
            return False
    
    def close_port(self):
        """Закрытие порта"""
        if self.serial.isOpen():
            self._data_timeout_timer.stop()
            self._response_timer.stop()
            self.serial.close()
            self._clear_buffer()
    
    def _send_packet(self, command: int, payload: bytes = b'') -> bool:
        """
        Базовый метод отправки пакета: CMD + LEN + PAYLOAD + CRC8
        """
        if not self.serial.isOpen():
            self.port_error.emit("Порт не открыт")
            return False
        
        # Формируем пакет: команда + длина + payload
        length = len(payload)
        if length > 255:
            raise ValueError("Длина payload не может превышать 255 байт")
        
        packet_data = bytes([command, length]) + payload
        
        # Добавляем CRC
        crc = self.crc8_calc(packet_data)
        full_packet = packet_data + crc
        
        bytes_written = self.serial.write(full_packet)
        success = bytes_written == len(full_packet)
        
        if success:
            print(f"Отправлен пакет: CMD=0x{command:02X}, LEN={length}, PAYLOAD={payload.hex()}, CRC={crc.hex()}")
            
            # Запускаем таймер ожидания ответа
            self._expecting_response = True
            self._response_timer.start(self._response_timeout_ms)
        else:
            self.port_error.emit(f"Ошибка отправки команды: {self.serial.errorString()}")
        
        return success
    
    # =========================================================================
    # МЕТОДЫ ДЛЯ ОТПРАВКИ КОМАНД
    # =========================================================================
    
    # --- Группа НАСТРОЙКИ (0x00-0x0F) ---
    
    def set_blower_permission(self, enabled: bool) -> bool:
        """0x01 - Разрешение работы сдувателя"""
        return self._send_packet(0x01, bytes([1 if enabled else 0]))
    
    def set_camera_exposure(self, exposure: int) -> bool:
        """0x02 - Выдержка камеры (2 байта, little-endian)"""
        exp_low = exposure & 0xFF
        exp_high = (exposure >> 8) & 0xFF
        return self._send_packet(0x02, bytes([exp_low, exp_high]))
    
    def set_pwm_duty(self, channel: int, duty: int) -> bool:
        """0x03 - Заполнение ШИМ (канал, 2 байта заполнения little-endian)"""
        if channel < 0 or channel > 255:
            raise ValueError("Канал должен быть в диапазоне 0-255")
        duty_low = duty & 0xFF
        duty_high = (duty >> 8) & 0xFF
        return self._send_packet(0x03, bytes([channel, duty_low, duty_high]))
    
    def set_pwm_channel_state(self, channel: int, enabled: bool) -> bool:
        """0x04 - Переключение канала ШИМ"""
        if channel < 0 or channel > 255:
            raise ValueError("Канал должен быть в диапазоне 0-255")
        return self._send_packet(0x04, bytes([channel, 1 if enabled else 0]))
    
    def set_blow_delay(self, delay_ms: int) -> bool:
        """0x05 - Задержка перед сдувом (2 байта, little-endian)"""
        delay_low = delay_ms & 0xFF
        delay_high = (delay_ms >> 8) & 0xFF
        return self._send_packet(0x05, bytes([delay_low, delay_high]))
    
    def set_blow_duration(self, duration_ms: int) -> bool:
        """0x06 - Продолжительность сдува (2 байта, little-endian)"""
        duration_low = duration_ms & 0xFF
        duration_high = (duration_ms >> 8) & 0xFF
        return self._send_packet(0x06, bytes([duration_low, duration_high]))
    
    # --- Группа РЕЖИМЫ РАБОТЫ (0x20-0x2F) ---
    
    def set_work_mode(self, mode: int) -> bool:
        """0x20 - Переключить режим работы"""
        if mode not in [0, 1, 2, 3]:
            raise ValueError("Режим должен быть: 0-освещение, 1-задержки, 2-работа, 3-пауза")
        return self._send_packet(0x20, bytes([mode]))
    
    # --- Группа СИСТЕМНЫЕ (0xF0-0xFF) ---
    
    def send_reboot(self) -> bool:
        """0xF0 - Перезагрузка"""
        return self._send_packet(0xF0)
    
    def request_status(self) -> bool:
        """0xFE - Запрос текущего состояния"""
        return self._send_packet(0xFE)
    
    def send_ping(self) -> bool:
        """0xFF - Пинг"""
        return self._send_packet(0xFF)
    
    # =========================================================================
    # ОБРАБОТКА ВХОДЯЩИХ ДАННЫХ
    # =========================================================================
    
    def _on_data_received(self):
        """
        Обработка входящих данных - добавление в буфер и запуск таймера
        """
        if self.serial.bytesAvailable():
            data = self.serial.readAll()
            new_data = data.data()
            
            # print(f"Получены сырые данные: {new_data.hex()}")  # Раскомментировать для отладки
            
            # Добавляем в буфер
            self._buffer.append(new_data)
            self.raw_data_received.emit(new_data)
            
            # Останавливаем таймер ожидания ответа, так как данные пришли
            if self._expecting_response:
                self._response_timer.stop()
                self._expecting_response = False
            
            # Перезапускаем таймер обработки буфера
            self._data_timeout_timer.start(self._timeout_ms)
    
    def _on_response_timeout(self):
        """
        Таймаут ожидания ответа
        """
        if self._expecting_response:
            print("Таймаут ожидания ответа")
            self.response_timeout.emit()
            self._expecting_response = False
    
    def _process_buffer(self):
        """
        Обработка данных из буфера по таймауту
        """
        if self._buffer.isEmpty():
            return
        
        data = bytes(self._buffer)
        # print(f"Обработка буфера: {data.hex()}")  # Раскомментировать для отладки
        
        # Обрабатываем все полные команды в данных
        processed = self._process_data_stream(data)
        
        # Удаляем обработанные данные из буфера
        if processed > 0:
            self._buffer = self._buffer.mid(processed)
        else:
            # Если не обработали ни одного байта, очищаем буфер
            self._clear_buffer()
    
    def _process_data_stream(self, data: bytes) -> int:
        """
        Обработка потока данных, поиск и валидация команд
        Возвращает количество обработанных байт
        """
        pos = 0
        processed = 0
        
        while pos < len(data):
            # Минимальный размер команды: команда(1) + длина(1) + CRC(1) = 3 байта
            if len(data) - pos < 3:
                break
            
            command_byte = data[pos]
            length_byte = data[pos + 1]
            args_length = length_byte
            
            # Проверяем, достаточно ли данных для полной команды
            total_length = 3 + args_length  # команда + длина + аргументы + CRC
            if len(data) - pos < total_length:
                break
            
            # Извлекаем полный пакет
            packet = data[pos:pos + total_length]
            packet_data = packet[:-1]  # данные без CRC
            received_crc = packet[-1:]  # только CRC
            
            # Проверяем CRC
            calculated_crc = self.crc8_calc(packet_data)
            
            if received_crc == calculated_crc:
                # Извлекаем аргументы
                arguments = data[pos + 2:pos + 2 + args_length]
                
                # Обрабатываем системные ответы
                if command_byte == 0x80:
                    self.ack_received.emit()
                    print("Получен ACK")
                elif command_byte == 0x81:
                    self.nack_received.emit()
                    print("Получен NACK")
                elif command_byte == 0x82:
                    self.nack_crc_received.emit()
                    print("Получен NACK+CRC")
                
                # Отправляем общий сигнал с командой и аргументами
                self.command_received.emit(bytes([command_byte]), arguments)
                
                print(f"Получена команда: 0x{command_byte:02X}, "
                      f"аргументы ({args_length} байт): {arguments.hex()}")
                
                pos += total_length
                processed = pos
            else:
                # Ошибка CRC, пропускаем 1 байт и продолжаем поиск
                self.crc_error.emit(packet)
                print(f"Ошибка CRC в пакете: {packet.hex()}")
                pos += 1
                processed = pos
        
        return processed
    
    def _clear_buffer(self):
        """Очистка буфера"""
        self._buffer.clear()
    
    def _on_error(self, error):
        """Обработка ошибок порта"""
        if error != QSerialPort.NoError:
            error_msg = f"Ошибка порта: {self.serial.errorString()}"
            self.port_error.emit(error_msg)
            print(error_msg)
    
    def is_connected(self) -> bool:
        """Проверка подключения"""
        return self.serial.isOpen()
    
    def get_available_ports(self) -> List[dict]:
        """Получение списка доступных портов"""
        ports = []
        for port_info in QSerialPortInfo.availablePorts():
            ports.append({
                'name': port_info.portName(),
                'description': port_info.description(),
                'manufacturer': port_info.manufacturer(),
                'system_location': port_info.systemLocation(),
                'vendor_id': port_info.vendorIdentifier(),
                'product_id': port_info.productIdentifier()
            })
        return ports
    
    def set_timeout(self, timeout_ms: int):
        """Установка таймаута для сборки пакетов"""
        self._timeout_ms = timeout_ms
    
    def set_response_timeout(self, timeout_ms: int):
        """Установка таймаута ожидания ответа"""
        self._response_timeout_ms = timeout_ms
    
    def get_buffer_size(self) -> int:
        """Получение текущего размера буфера"""
        return self._buffer.size()