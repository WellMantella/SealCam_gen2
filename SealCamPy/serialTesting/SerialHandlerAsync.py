from PySide6.QtCore import QObject, Signal, QThread, QMutex, QWaitCondition, QTimer
from PySide6.QtSerialPort import QSerialPort, QSerialPortInfo
from dataclasses import dataclass
from collections import deque
from typing import Dict, List, Optional, Callable, Any
import time
import sys


@dataclass
class Command:
    """Класс для представления команды"""
    code: int
    payload: bytes = b''
    timestamp: float = 0
    response_callback: Optional[Callable[[bytes], Any]] = None
    timeout_callback: Optional[Callable[[], Any]] = None
    response_received: bool = False
    attempts: int = 0  # Добавляем счетчик попыток


class CommandManager(QObject):
    """
    Менеджер команд с привязкой ответов и отдельным потоком для приема
    """
    # Сигналы для событий
    event_received = Signal(bytes, bytes)  # События/уведомления (не связанные с командами)
    command_response = Signal(int, bytes, bytes)  # Ответ на команду (cmd, payload, response)
    command_timeout = Signal(int, bytes)  # Таймаут команды (cmd, payload)
    port_error = Signal(str)
    
    def __init__(self, response_timeout: float = 1.0, parent=None):
        super().__init__(parent)
        self.response_timeout = response_timeout
        
        # Очередь команд на отправку
        self._command_queue = deque()
        self._pending_commands: Dict[int, Command] = {}  # Ожидающие ответа команды
        self._command_counter = 0
        
        # Синхронизация
        self._mutex = QMutex()
        self._wait_condition = QWaitCondition()
        
        # Поток для отправки команд
        self._sender_thread = CommandSenderThread(self)
        self._sender_thread.command_ready.connect(self._send_next_command)
        
        # Поток для приема данных
        self._receiver_thread = DataReceiverThread(self)
        self._receiver_thread.data_received.connect(self._process_received_data)
        self._receiver_thread.port_error.connect(self.port_error)
        
        # Таймер для проверки таймаутов
        self._timeout_timer = QTimer()
        self._timeout_timer.timeout.connect(self._check_timeouts)
        self._timeout_timer.start(100)  # Проверяем каждые 100 мс
        
        # Буфер для накопления байтов
        self._receive_buffer = bytearray()
        
        print("CommandManager initialized")
        
    def start(self, port_name: str, baudrate: int = 9600) -> bool:
        """Запуск менеджера команд"""
        print(f"CommandManager.start: Opening port {port_name} with baudrate {baudrate}")
        if self._receiver_thread.start_reading(port_name, baudrate):
            self._sender_thread.start()
            print("CommandManager started successfully")
            return True
        print("CommandManager failed to start")
        return False
    
    def stop(self):
        """Остановка менеджера команд"""
        print("CommandManager stopping...")
        self._sender_thread.stop()
        self._receiver_thread.stop_reading()
        self._timeout_timer.stop()
        
        # Очищаем ожидающие команды
        self._mutex.lock()
        try:
            for cmd in self._pending_commands.values():
                if cmd.timeout_callback:
                    cmd.timeout_callback()
            self._pending_commands.clear()
            self._command_queue.clear()
        finally:
            self._mutex.unlock()
        
        # Очищаем буфер приема
        self._receive_buffer.clear()
        
        print("CommandManager stopped")
    
    def send_command(self, code: int, payload: bytes = b'', 
                response_callback: Optional[Callable[[bytes], Any]] = None,
                timeout_callback: Optional[Callable[[], Any]] = None) -> int:
        """
        Отправка команды с колбэками для ответа и таймаута
        Возвращает ID команды для отслеживания
        """
        command_id = self._get_next_command_id()
        command = Command(
            code=code,
            payload=payload,
            timestamp=time.time(),
            response_callback=response_callback,
            timeout_callback=timeout_callback,
            attempts=0  # Инициализируем счетчик попыток
        )
        
        self._mutex.lock()
        try:
            self._command_queue.append((command_id, command))
            print(f"Command queued: ID={command_id}, CMD=0x{code:02X}, PAYLOAD={payload.hex()}, "
                f"queue_size={len(self._command_queue)}")
        finally:
            self._mutex.unlock()
        
        self._wait_condition.wakeAll()
        return command_id
    
    def _get_next_command_id(self) -> int:
        """Генерация следующего ID команды"""
        self._command_counter += 1
        return self._command_counter
    
    def _send_next_command(self):
        """Отправка следующей команды из очереди"""
        self._mutex.lock()
        try:
            if not self._command_queue:
                print("No commands in queue to send")
                return
            
            command_id, command = self._command_queue.popleft()
            
            # Формируем пакет
            packet = self._create_packet(command.code, command.payload)
            
            print(f"Attempting to send command: ID={command_id}, "
                f"CMD=0x{command.code:02X}, attempt={command.attempts + 1}, full_packet={packet.hex()}")
            
            # Отправляем через receiver thread (у него доступ к порту)
            if self._receiver_thread.send_data(packet):
                # Увеличиваем счетчик попыток
                command.attempts += 1
                
                # Добавляем в ожидающие (или обновляем, если уже там)
                self._pending_commands[command_id] = command
                print(f"Command sent successfully: ID={command_id}, "
                    f"attempt={command.attempts}, pending_commands={len(self._pending_commands)}")
            else:
                # Ошибка отправки
                print(f"Failed to send command: ID={command_id}")
                if command.timeout_callback:
                    command.timeout_callback()
        finally:
            self._mutex.unlock()
    
    def _create_packet(self, code: int, payload: bytes) -> bytes:
        """Создание пакета: CMD + LEN + PAYLOAD + CRC"""
        length = len(payload)
        packet_data = bytes([code, length]) + payload
        crc = self._calculate_crc(packet_data)
        full_packet = packet_data + crc
        
        print(f"Packet created: CMD=0x{code:02X}, LEN={length}, "
              f"PAYLOAD={payload.hex()}, CRC={crc.hex()}, "
              f"FULL={full_packet.hex()}")
        
        return full_packet
    
    def _calculate_crc(self, data: bytes) -> bytes:
        """Расчет CRC-8"""
        crc = 0xFF
        for byte in data:
            crc ^= byte
            for _ in range(8):
                if crc & 0x80:
                    crc = ((crc << 1) & 0xFF) ^ 0x31
                else:
                    crc = (crc << 1) & 0xFF
        
        result = bytes([crc])
        return result
    
    def _process_received_data(self, data: bytes):
        """Обработка полученных данных - накапливаем в буфере и обрабатываем по таймауту"""
        print(f"Received raw data: {data.hex()} (length={len(data)})")
        
        # Добавляем данные в буфер
        self._receive_buffer.extend(data)
        print(f"Buffer after adding: {bytes(self._receive_buffer).hex()} (length={len(self._receive_buffer)})")
        
        # Обрабатываем все полные ответы в буфере
        processed = self._process_buffer()
        print(f"Processed {processed} bytes from buffer")
    
    def _process_buffer(self) -> int:
        """
        Обработка буфера приема - ищем полные ответы (2 байта: команда + CRC)
        Возвращает количество обработанных байт
        """
        processed = 0
        
        # Обрабатываем, пока в буфере есть хотя бы 2 байта (команда + CRC)
        while len(self._receive_buffer) >= 2:
            # Берем первые 2 байта как потенциальный ответ
            potential_response = bytes(self._receive_buffer[:2])
            cmd_byte = potential_response[0]
            received_crc = potential_response[1]
            
            print(f"Checking potential response: {potential_response.hex()}")
            
            # Проверяем CRC (только для байта команды)
            calculated_crc = self._calculate_crc(bytes([cmd_byte]))
            
            if received_crc == calculated_crc[0]:
                # Нашли валидный ответ
                print(f"Valid response found: CMD=0x{cmd_byte:02X}")
                
                # Удаляем обработанные байты из буфера
                self._receive_buffer = self._receive_buffer[2:]
                processed += 2
                
                # Обрабатываем ответ
                self._handle_received_response(cmd_byte)
            else:
                # Невалидный CRC, удаляем первый байт и продолжаем поиск
                print(f"Invalid CRC: received={received_crc:02X}, calculated={calculated_crc[0]:02X}, skipping first byte")
                self._receive_buffer = self._receive_buffer[1:]
                processed += 1
        
        print(f"Buffer after processing: {bytes(self._receive_buffer).hex()} (length={len(self._receive_buffer)})")
        return processed
    
    def _handle_received_response(self, response_code: int):
        """Обработка полученного ответа"""
        print(f"Handling response: 0x{response_code:02X}")
        
        # Ищем команду, на которую это может быть ответом
        matched_command_id = self._find_matching_command(response_code)
        
        if matched_command_id is not None:
            # Это ответ на команду
            self._handle_command_response(matched_command_id, response_code, b'')
        else:
            # Это событие/уведомление
            print(f"Unmatched response treated as event: CMD=0x{response_code:02X}")
            self.event_received.emit(bytes([response_code]), b'')
    
    def _find_matching_command(self, response_code: int) -> Optional[int]:
        """
        Поиск команды, на которую может быть ответ
        Логика связывания ответов с командами
        """
        current_time = time.time()
        matched_command_id = None
        min_time_diff = float('inf')
        
        print(f"Looking for matching command for response: CMD=0x{response_code:02X}")
        
        self._mutex.lock()
        try:
            # Системные ответы (ACK/NACK) связываем с последней командой
            if response_code in [0x80, 0x81, 0x82]:
                print(f"Response is system response (ACK/NACK), looking in {len(self._pending_commands)} pending commands")
                for cmd_id, cmd in self._pending_commands.items():
                    time_diff = current_time - cmd.timestamp
                    print(f"Checking command ID {cmd_id}: CMD=0x{cmd.code:02X}, age={time_diff:.3f}s")
                    if time_diff < self.response_timeout and time_diff < min_time_diff:
                        min_time_diff = time_diff
                        matched_command_id = cmd_id
                        print(f"Potential match: ID={cmd_id}, time_diff={time_diff:.3f}")
            
            # Если не нашли по системным кодам, ищем по другим критериям
            if matched_command_id is None:
                print("No match found for system response, checking other commands")
                # Здесь можно добавить дополнительную логику связывания
        finally:
            self._mutex.unlock()
        
        print(f"Matching result: {'ID=' + str(matched_command_id) if matched_command_id else 'No match'}")
        return matched_command_id
    
    def _handle_command_response(self, command_id: int, response_code: int, response_payload: bytes):
        """Обработка ответа на команду"""
        print(f"Handling response for command ID {command_id}: CMD=0x{response_code:02X}")
        
        self._mutex.lock()
        try:
            if command_id in self._pending_commands:
                command = self._pending_commands[command_id]
                
                # Проверяем, является ли ответ NACKCRC (0x82)
                if response_code == 0x82:  # NACKCRC
                    # Увеличиваем счетчик попыток
                    if not hasattr(command, 'attempts'):
                        command.attempts = 1
                    else:
                        command.attempts += 1
                    
                    print(f"NACKCRC received for command ID {command_id}, attempt {command.attempts}/10")
                    
                    # Проверяем, не превысили ли лимит попыток
                    if command.attempts < 10:
                        # Повторно отправляем команду
                        print(f"Retrying command ID {command_id}, attempt {command.attempts}")
                        
                        # Формируем пакет заново
                        packet = self._create_packet(command.code, command.payload)
                        
                        # Отправляем через receiver thread
                        if self._receiver_thread.send_data(packet):
                            # Обновляем timestamp для новой попытки
                            command.timestamp = time.time()
                            print(f"Command ID {command_id} resent successfully")
                        else:
                            print(f"Failed to resend command ID {command_id}")
                            # Если не удалось отправить, считаем это ошибкой
                            self._finalize_command_failure(command_id, command)
                    else:
                        # Превышен лимит попыток
                        print(f"Command ID {command_id} failed after 10 attempts")
                        self._finalize_command_failure(command_id, command)
                    
                    # Не удаляем команду из pending_commands при NACKCRC (ждем успеха или превышения попыток)
                    return
                else:
                    # Для других ответов (ACK, NACK) завершаем обработку команды
                    command = self._pending_commands.pop(command_id)
                    command.response_received = True
                    
                    print(f"Command ID {command_id} completed with response 0x{response_code:02X}")
                    
                    # Вызываем колбэк
                    if command.response_callback:
                        command.response_callback(response_payload)
                    
                    # Отправляем сигнал
                    self.command_response.emit(command.code, command.payload, response_payload)
            else:
                print(f"Command ID {command_id} not found in pending commands")
        finally:
            self._mutex.unlock()

    def _finalize_command_failure(self, command_id: int, command: Command):
        """Завершение команды с ошибкой после исчерпания попыток"""
        # Удаляем команду из ожидающих
        self._pending_commands.pop(command_id, None)
        
        # Вызываем timeout_callback
        if command.timeout_callback:
            command.timeout_callback()
        
        # Отправляем сигнал таймаута
        self.command_timeout.emit(command.code, command.payload)
    
    def _check_timeouts(self):
        """Проверка таймаутов ожидающих команд"""
        current_time = time.time()
        timed_out_commands = []
        
        self._mutex.lock()
        try:
            # print(f"Checking timeouts for {len(self._pending_commands)} pending commands")
            
            for command_id, command in self._pending_commands.items():
                age = current_time - command.timestamp
                print(f"Command ID {command_id}: CMD=0x{command.code:02X}, age={age:.3f}s, timeout={self.response_timeout}s")
                if age > self.response_timeout:
                    print(f"Command ID {command_id} timed out (age={age:.3f}s)")
                    timed_out_commands.append(command_id)
            
            for command_id in timed_out_commands:
                command = self._pending_commands.pop(command_id)
                if command.timeout_callback:
                    command.timeout_callback()
                self.command_timeout.emit(command.code, command.payload)
        finally:
            self._mutex.unlock()
    
    def get_available_ports(self) -> List[dict]:
        """Получение списка доступных портов"""
        ports = []
        for port_info in QSerialPortInfo.availablePorts():
            ports.append({
                'name': port_info.portName(),
                'description': port_info.description(),
                'system_location': port_info.systemLocation(),
            })
        return ports


class CommandSenderThread(QThread):
    """Поток для отправки команд"""
    command_ready = Signal()
    
    def __init__(self, command_manager: CommandManager):
        super().__init__()
        self.command_manager = command_manager
        self._running = True
    
    def run(self):
        print("CommandSenderThread started")
        while self._running:
            # Ждем команды для отправки
            self.command_manager._mutex.lock()
            if not self.command_manager._command_queue:
                print("CommandSenderThread waiting for commands...")
                self.command_manager._wait_condition.wait(self.command_manager._mutex)
            self.command_manager._mutex.unlock()
            
            if self._running:
                self.command_ready.emit()
        print("CommandSenderThread stopped")
    
    def stop(self):
        print("Stopping CommandSenderThread...")
        self._running = False
        self.command_manager._wait_condition.wakeAll()
        self.wait()


class DataReceiverThread(QThread):
    """Поток для приема данных из порта"""
    data_received = Signal(bytes)
    port_error = Signal(str)
    
    def __init__(self, command_manager: CommandManager):
        super().__init__()
        self.command_manager = command_manager
        self.serial = QSerialPort()
        self._running = False
        
        # Настройка порта
        self.serial.setBaudRate(9600)
        self.serial.setDataBits(QSerialPort.Data8)
        self.serial.setParity(QSerialPort.NoParity)
        self.serial.setStopBits(QSerialPort.OneStop)
        self.serial.setFlowControl(QSerialPort.NoFlowControl)
        
        self.serial.readyRead.connect(self._on_data_available)
        self.serial.errorOccurred.connect(self._on_error)
    
    def start_reading(self, port_name: str, baudrate: int) -> bool:
        """Запуск чтения из порта"""
        print(f"DataReceiverThread.start_reading: {port_name} at {baudrate} baud")
        
        self.serial.setPortName(port_name)
        self.serial.setBaudRate(baudrate)
        
        if self.serial.open(QSerialPort.ReadWrite):
            self._running = True
            self.start()
            print(f"DataReceiverThread started successfully on {port_name}")
            return True
        else:
            error_msg = f"Не удалось открыть порт: {self.serial.errorString()}"
            print(f"DataReceiverThread failed to open port: {error_msg}")
            self.port_error.emit(error_msg)
            return False
    
    def stop_reading(self):
        """Остановка чтения"""
        print("DataReceiverThread stopping...")
        self._running = False
        if self.serial.isOpen():
            self.serial.close()
            print("Serial port closed")
        self.wait()
        print("DataReceiverThread stopped")
    
    def send_data(self, data: bytes) -> bool:
        """Отправка данных (вызывается из основного потока)"""
        if self.serial.isOpen():
            written = self.serial.write(data)
            success = written == len(data)
            print(f"DataReceiverThread.send_data: {data.hex()}, written={written}, success={success}")
            return success
        print(f"DataReceiverThread.send_data: port not open, cannot send {data.hex()}")
        return False
    
    def run(self):
        """Основной цикл потока"""
        print("DataReceiverThread running")
        while self._running:
            self.msleep(10)  # Небольшая пауза
        print("DataReceiverThread finished")
    
    def _on_data_available(self):
        """Обработка доступных данных"""
        if self.serial.bytesAvailable():
            data = self.serial.readAll()
            data_bytes = data.data()
            print(f"DataReceiverThread._on_data_available: received {len(data_bytes)} bytes: {data_bytes.hex()}")
            self.data_received.emit(data_bytes)
        else:
            print("DataReceiverThread._on_data_available: no data available")
    
    def _on_error(self, error):
        """Обработка ошибок порта"""
        if error != QSerialPort.NoError:
            error_msg = f"Ошибка порта: {self.serial.errorString()}"
            print(f"DataReceiverThread._on_error: {error_msg}")
            self.port_error.emit(error_msg)


class DataReceiverThread(QThread):
    """Поток для приема данных из порта"""
    data_received = Signal(bytes)
    port_error = Signal(str)
    
    def __init__(self, command_manager: CommandManager):
        super().__init__()
        self.command_manager = command_manager
        self.serial = QSerialPort()
        self._running = False
        
        # Настройка порта
        self.serial.setBaudRate(9600)
        self.serial.setDataBits(QSerialPort.Data8)
        self.serial.setParity(QSerialPort.NoParity)
        self.serial.setStopBits(QSerialPort.OneStop)
        self.serial.setFlowControl(QSerialPort.NoFlowControl)
        
        self.serial.readyRead.connect(self._on_data_available)
        self.serial.errorOccurred.connect(self._on_error)
    
    def start_reading(self, port_name: str, baudrate: int) -> bool:
        """Запуск чтения из порта"""
        self.serial.setPortName(port_name)
        self.serial.setBaudRate(baudrate)
        
        if self.serial.open(QSerialPort.ReadWrite):
            self._running = True
            self.start()
            return True
        else:
            self.port_error.emit(f"Не удалось открыть порт: {self.serial.errorString()}")
            return False
    
    def stop_reading(self):
        """Остановка чтения"""
        self._running = False
        if self.serial.isOpen():
            self.serial.close()
        self.wait()
    
    def send_data(self, data: bytes) -> bool:
        """Отправка данных (вызывается из основного потока)"""
        if self.serial.isOpen():
            written = self.serial.write(data)
            print(f"Sent {data}")
            return written == len(data)
        return False
    
    def run(self):
        """Основной цикл потока"""
        while self._running:
            self.msleep(10)  # Небольшая пауза
    
    def _on_data_available(self):
        """Обработка доступных данных"""
        if self.serial.bytesAvailable():
            data = self.serial.readAll()
            print(f"Recieved {data}")
            self.data_received.emit(data.data())
    
    def _on_error(self, error):
        """Обработка ошибок порта"""
        if error != QSerialPort.NoError:
            self.port_error.emit(f"Ошибка порта: {self.serial.errorString()}")