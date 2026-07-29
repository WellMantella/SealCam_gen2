import logging
import time
from typing import Dict, List, Optional, Callable, Any, Deque
from collections import deque
from dataclasses import dataclass
from PySide6.QtCore import QObject, Signal, QThread, QMutex, QWaitCondition, QTimer
from PySide6.QtSerialPort import QSerialPort, QSerialPortInfo

class AnsiColor:
    RESET = '\033[0m'
    WHITE = '\033[37m'
    CYAN = '\033[36m'
    MAGENTA = '\033[35m'
    GREEN = '\033[32m'
    YELLOW = '\033[33m'
    RED = '\033[31m'

class CustomColoredFormatter(logging.Formatter):
    LEVEL_COLORS = {
        'DEBUG': AnsiColor.CYAN,
        'INFO': AnsiColor.GREEN,
        'WARNING': AnsiColor.YELLOW,
        'ERROR': AnsiColor.RED,
        'CRITICAL': AnsiColor.RED,
    }

    def __init__(self):
        super().__init__(datefmt="%H:%M:%S")

    def format(self, record):
        time_color = AnsiColor.CYAN
        name_color = AnsiColor.MAGENTA
        level_color = self.LEVEL_COLORS.get(record.levelname, AnsiColor.WHITE)
        message_color = AnsiColor.WHITE
        reset = AnsiColor.RESET

        time_str = self.formatTime(record, self.datefmt)
        log_line = (
            f"{time_color}[{time_str}]{reset}"
            f"{name_color}[{record.name}]{reset}"
            f"{level_color}[{record.levelname}]{reset}"
            f"{message_color}\t{record.getMessage()}{reset}"
        )
        return log_line

@dataclass
class Command:
    code: int
    payload: bytes = b''
    timestamp: float = 0.0
    response_callback: Optional[Callable[[bytes], Any]] = None
    timeout_callback: Optional[Callable[[], Any]] = None
    attempts: int = 0


class CommandManager(QObject):
    event_received = Signal(bytes, bytes)
    command_response = Signal(int, bytes, bytes)
    command_timeout = Signal(int, bytes)
    port_error = Signal(str)
    frame_ready = Signal()

    

    def __init__(self, response_timeout: float = 1.0, parent=None):
        super().__init__(parent)
        self.logger = logging.getLogger(self.__class__.__name__)
        self.response_timeout = response_timeout

        self._command_queue: Deque[tuple[int, Command]] = deque()
        self._pending_commands: Dict[int, Command] = {}
        self._command_counter = 0

        self._mutex = QMutex()
        self._wait_condition = QWaitCondition()

        self._sender_thread = CommandSenderThread(self)
        self._sender_thread.command_ready.connect(self._send_next_command)

        self._receiver_thread = DataReceiverThread()
        self._receiver_thread.data_received.connect(self._process_received_data)
        self._receiver_thread.port_error.connect(self.port_error)

        self._timeout_timer = QTimer()
        self._timeout_timer.timeout.connect(self._check_timeouts)
        self._timeout_timer.start(100)

        self._receive_buffer = bytearray()

        self.logger.info("CommandManager initialized")

        self._frame_pending = False          # флаг: ожидаем подтверждение

    def start(self, port_name: str, baudrate: int = 9600) -> bool:
        self.logger.info(f"Opening serial port: {port_name} @ {baudrate} baud")
        if self._receiver_thread.start_reading(port_name, baudrate):
            self._sender_thread.start()
            self.logger.info("CommandManager started successfully")
            return True
        self.logger.error("Failed to start CommandManager")
        return False

    def stop(self):
        self.logger.info("Stopping CommandManager...")
        self._sender_thread.stop()
        self._receiver_thread.stop_reading()
        self._timeout_timer.stop()

        with QMutexLocker(self._mutex):
            for cmd in self._pending_commands.values():
                if cmd.timeout_callback:
                    cmd.timeout_callback()
            self._pending_commands.clear()
            self._command_queue.clear()
        self._receive_buffer.clear()
        self.logger.info("CommandManager stopped")

    def send_command(
        self,
        code: int,
        payload: bytes = b'',
        response_callback: Optional[Callable[[bytes], Any]] = None,
        timeout_callback: Optional[Callable[[], Any]] = None,
    ) -> int:
        command_id = self._get_next_command_id()
        command = Command(
            code=code,
            payload=payload,
            timestamp=time.time(),
            response_callback=response_callback,
            timeout_callback=timeout_callback,
            attempts=0,
        )

        with QMutexLocker(self._mutex):
            self._command_queue.append((command_id, command))
            self.logger.debug(f"Command queued: ID={command_id}, CMD=0x{code:02X}, payload={payload.hex()}")

        self._wait_condition.wakeAll()
        return command_id

    def _get_next_command_id(self) -> int:
        self._command_counter += 1
        return self._command_counter

    def _send_next_command(self):
        with QMutexLocker(self._mutex):
            if not self._command_queue:
                return
            command_id, command = self._command_queue.popleft()
            packet = self._create_packet(command.code, command.payload)

            if self._receiver_thread.send_data(packet):
                command.attempts += 1
                command.timestamp = time.time()
                self._pending_commands[command_id] = command
                self.logger.info(
                    f"Sent command ID={command_id}, CMD=0x{command.code:02X}, "
                    f"attempt={command.attempts}, payload={command.payload.hex()}"
                )
            else:
                self.logger.error(f"Failed to send command ID={command_id}")
                if command.timeout_callback:
                    command.timeout_callback()

    def _create_packet(self, code: int, payload: bytes) -> bytes:
        length = len(payload)
        header = bytes([code, length])
        data = header + payload
        crc = self._calculate_crc(data)
        packet = data + crc
        self.logger.debug(f"Created packet: {packet.hex()}")
        return packet

    @staticmethod
    def _calculate_crc(data: bytes) -> bytes:
        crc = 0xFF
        for b in data:
            crc ^= b
            for _ in range(8):
                if crc & 0x80:
                    crc = ((crc << 1) & 0xFF) ^ 0x31
                else:
                    crc = (crc << 1) & 0xFF
        return bytes([crc])

    def _process_received_data(self, data: bytes):
        self._receive_buffer.extend(data)
        self.logger.debug(f"Received {len(data)} bytes: {data.hex()}, buffer size: {len(self._receive_buffer)}")
        self._process_buffer()

    def _process_buffer(self) -> int:
        processed = 0
        while len(self._receive_buffer) >= 2:
            cmd_byte = self._receive_buffer[0]
            received_crc = self._receive_buffer[1]

            # Считаем CRC только от CMD
            calculated_crc = self._calculate_crc(bytes([cmd_byte]))[0]

            if received_crc == calculated_crc:
                # Валидный ответ/событие
                self._receive_buffer = self._receive_buffer[2:]
                processed += 2
                self._handle_packet(cmd_byte, b'')  # payload пуст
            else:
                # Невалидный — сдвигаем на 1 байт (поиск синхронизации)
                self._receive_buffer = self._receive_buffer[1:]
                processed += 1
        return processed

    def _handle_packet(self, cmd: int, payload: bytes):
        if cmd == 0x10:
            self.logger.info("Event: Frame ready")
            self._frame_pending = True
            self.frame_ready.emit()  # ← эмитим сигнал
        elif cmd in (0x80, 0x81, 0x82):
            self._handle_system_response(cmd, payload)
        else:
            self.logger.info(f"Unknown event: 0x{cmd:02X}, payload={payload.hex()}")
            self.event_received.emit(bytes([cmd]), payload)

    def _handle_system_response(self, response_code: int, payload: bytes):
        current_time = time.time()
        matched_id = None
        oldest_cmd_id = None
        oldest_time = float('inf')

        with QMutexLocker(self._mutex):
            for cmd_id, cmd in self._pending_commands.items():
                age = current_time - cmd.timestamp
                if age < oldest_time:
                    oldest_time = age
                    oldest_cmd_id = cmd_id

            if oldest_cmd_id is not None:
                matched_id = oldest_cmd_id

        if matched_id is not None:
            self._handle_command_response(matched_id, response_code, payload)
        else:
            self.logger.warning(f"Unmatched system response: 0x{response_code:02X}")

    def _handle_command_response(self, command_id: int, response_code: int, response_payload: bytes):
        with QMutexLocker(self._mutex):
            if command_id not in self._pending_commands:
                return
            command = self._pending_commands[command_id]

            if response_code == 0x82:  # NACKCRC
                if command.attempts < 3:
                    self.logger.warning(f"NACKCRC for ID={command_id}, retrying (attempt {command.attempts + 1})")
                    packet = self._create_packet(command.code, command.payload)
                    if self._receiver_thread.send_data(packet):
                        command.timestamp = time.time()
                        command.attempts += 1
                    else:
                        self._finalize_failure(command_id, command)
                else:
                    self.logger.error(f"Command ID={command_id} failed after 3 NACKCRC")
                    self._finalize_failure(command_id, command)
            else:
                # Успешный ответ (ACK=0x80) или NACK=0x81
                self._pending_commands.pop(command_id)
                self.logger.info(f"Command ID={command_id} completed with response 0x{response_code:02X}")
                if command.response_callback:
                    command.response_callback(response_payload)
                self.command_response.emit(command.code, command.payload, response_payload)

    def _finalize_failure(self, command_id: int, command: Command):
        self._pending_commands.pop(command_id, None)
        if command.timeout_callback:
            command.timeout_callback()
        self.command_timeout.emit(command.code, command.payload)

    def _check_timeouts(self):
        current_time = time.time()
        to_remove = []
        with QMutexLocker(self._mutex):
            for cmd_id, cmd in self._pending_commands.items():
                if current_time - cmd.timestamp > self.response_timeout:
                    to_remove.append(cmd_id)

            for cmd_id in to_remove:
                cmd = self._pending_commands.pop(cmd_id)
                self.logger.warning(f"Command ID={cmd_id} timed out")
                if cmd.timeout_callback:
                    cmd.timeout_callback()
                self.command_timeout.emit(cmd.code, cmd.payload)
    def get_available_ports(self) -> List[dict]:
        """Получение списка доступных COM-портов"""
        ports = []
        for port_info in QSerialPortInfo.availablePorts():
            ports.append({
                'name': port_info.portName(),
                'description': port_info.description(),
                'system_location': port_info.systemLocation(),
            })
        return ports
    
    # Новый слот (публичный метод):
    def acknowledge_frame(self):
        """Вызывается внешним обработчиком после завершения анализа кадра"""
        if self._frame_pending:
            # Отправляем эхо: 0x10 + CRC
            packet = bytes([0x10]) + self._calculate_crc(bytes([0x10]))
            if self._receiver_thread.send_data(packet):
                self.logger.info("Frame acknowledged: sent 0x10 echo")
            else:
                self.logger.error("Failed to send frame acknowledgment")
            self._frame_pending = False
        else:
            self.logger.warning("No pending frame to acknowledge")


class QMutexLocker:
    """Контекстный менеджер для QMutex"""
    def __init__(self, mutex: QMutex):
        self.mutex = mutex
    def __enter__(self):
        self.mutex.lock()
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.mutex.unlock()


# --- Потоки ---


class CommandSenderThread(QThread):
    command_ready = Signal()
    def __init__(self, manager: CommandManager):
        super().__init__()
        self.manager = manager
        self._running = True
    def run(self):
        while self._running:
            with QMutexLocker(self.manager._mutex):
                if not self.manager._command_queue:
                    self.manager._wait_condition.wait(self.manager._mutex)
            if self._running:
                self.command_ready.emit()
    def stop(self):
        self._running = False
        self.manager._wait_condition.wakeAll()
        self.wait()


class DataReceiverThread(QThread):
    data_received = Signal(bytes)
    port_error = Signal(str)
    def __init__(self):
        super().__init__()
        self.serial = QSerialPort()
        self._running = False
        self.serial.setBaudRate(9600)
        self.serial.setDataBits(QSerialPort.Data8)
        self.serial.setParity(QSerialPort.NoParity)
        self.serial.setStopBits(QSerialPort.OneStop)
        self.serial.setFlowControl(QSerialPort.NoFlowControl)
        self.serial.readyRead.connect(self._on_data_available)
        self.serial.errorOccurred.connect(self._on_error)
    def start_reading(self, port_name: str, baudrate: int) -> bool:
        self.serial.setPortName(port_name)
        self.serial.setBaudRate(baudrate)
        if self.serial.open(QSerialPort.ReadWrite):
            self._running = True
            self.start()
            return True
        self.port_error.emit(f"Failed to open {port_name}: {self.serial.errorString()}")
        return False
    def stop_reading(self):
        self._running = False
        if self.serial.isOpen():
            self.serial.close()
        self.wait()
    def send_data(self, data: bytes) -> bool:
        if self.serial.isOpen():
            return self.serial.write(data) == len(data)
        return False
    def run(self):
        while self._running:
            self.msleep(10)
    def _on_data_available(self):
        if self.serial.bytesAvailable():
            data = self.serial.readAll().data()
            self.data_received.emit(data)
    def _on_error(self, error):
        if error != QSerialPort.NoError:
            msg = self.serial.errorString()
            self.port_error.emit(msg)