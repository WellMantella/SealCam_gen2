# from camera.cameraHandler import CameraHandler
import cv2, os, sys
import time
import numpy as np

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication, QMainWindow, QLabel, QVBoxLayout, QWidget
from PySide6.QtGui import QPixmap
from QCamera import CameraQtBridge

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Camera Video Feed")
        self.resize(1500, 1100)

        # Инициализация моста
        self.camera = CameraQtBridge()

        # Виджет для отображения кадров
        self.label = QLabel("Загрузка...")
        self.label.setAlignment(Qt.AlignCenter)
        self.label.setStyleSheet("background-color: black; color: white;")

        # Layout
        layout = QVBoxLayout()
        layout.addWidget(self.label)
        container = QWidget()
        container.setLayout(layout)
        self.setCentralWidget(container)

        # Таймер для захвата кадров (~30 FPS)
        self.timer = QTimer()
        self.timer.timeout.connect(self.update_frame)
        self.timer.start(10)  # ~30 кадров/сек

        print("Video feed started.")

    def update_frame(self):
        try:
            # Получаем QImage напрямую из моста
            start_time = time.time()
            qimg = self.camera.get_bgr16_image()
            pixmap = QPixmap.fromImage(qimg)
            self.label.setPixmap(
                pixmap.scaled(
                    self.label.width(),
                    self.label.height(),
                    Qt.KeepAspectRatio,
                    Qt.SmoothTransformation
                )
            )
            end_time = time.time()
            print((end_time-start_time)*1000)
        except Exception as e:
            self.label.setText(f"Ошибка: {str(e)}")
            print("Error:", e)

    def closeEvent(self, event):
        self.timer.stop()
        self.camera.close()
        event.accept()

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
        
        
    