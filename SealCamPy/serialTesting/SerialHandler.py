from PySide6.QtCore import QObject, Signal, QThread, QMutex, QWaitCondition, QTimer
from PySide6.QtSerialPort import QSerialPort, QSerialPortInfo
from dataclasses import dataclass
from collections import deque
from typing import Dict, List, Optional, Callable, Any
import time
import sys
