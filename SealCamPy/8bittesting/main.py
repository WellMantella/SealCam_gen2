import cv2, os, sys
import time
import datetime
import numpy as np

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QApplication, QMainWindow, QLabel, 
                              QVBoxLayout, QWidget, QSlider, QHBoxLayout, QSpinBox, QPushButton)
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

        self.preview_channel = 0

        # Создаем слайдеры для управления усилением
        self.slider_r = self._create_slider("R", self.on_r_gain_changed)
        self.slider_g = self._create_slider("G", self.on_g_gain_changed)
        self.slider_b = self._create_slider("B", self.on_b_gain_changed)
        self.slider_a = self._create_slider("C", self.on_contrast_changed)
        self.spinbox_ch = QSpinBox()
        self.spinbox_ch.setRange(0,3)
        self.spinbox_ch.setSingleStep(1)
        self.spinbox_ch.valueChanged.connect(self._on_preview_channel_changed)
        self.saveBtn = QPushButton()
        self.saveBtn.setText("Save")
        self.saveBtn.clicked.connect(self.on_save_btn_clicked)
        
        # Устанавливаем начальные значения (усиление = 1.0)
        self.slider_r.setValue(100)
        self.slider_g.setValue(100)
        self.slider_b.setValue(100)
        self.slider_a.setValue(100)
        self.slider_a.setMaximum(500)
        self.spinbox_ch.setValue(self.preview_channel)
        
        # Layout для слайдеров
        sliders_layout = QHBoxLayout()
        sliders_layout.addWidget(self.slider_r)
        sliders_layout.addWidget(self.slider_g)
        sliders_layout.addWidget(self.slider_b)
        sliders_layout.addWidget(self.slider_a)
        sliders_layout.addWidget(self.spinbox_ch)
        sliders_layout.addWidget(self.saveBtn)

        # Основной layout
        layout = QVBoxLayout()
        layout.addWidget(self.label)
        layout.addLayout(sliders_layout)
        
        container = QWidget()
        container.setLayout(layout)
        self.setCentralWidget(container)

        # Таймер для захвата кадров (~30 FPS)
        self.timer = QTimer()
        self.timer.timeout.connect(self.update_frame)
        self.timer.start(10)  # ~30 кадров/сек

        print("Video feed started.")

    def _create_slider(self, channel, callback):
        """Создает слайдер для указанного канала"""
        slider = QSlider(Qt.Horizontal)
        slider.setRange(0, 10000)  # 0.0 - 3.0 (с шагом 0.01)
        slider.setSingleStep(1)
        slider.setPageStep(10)
        slider.valueChanged.connect(callback)
        return slider

    def on_r_gain_changed(self, value):
        """Обработчик изменения усиления для красного канала"""
        gain_value = value / 100.0  # Преобразуем в float (0.0 - 3.0)
        self.camera.set_gain("R", gain_value)

    def on_g_gain_changed(self, value):
        """Обработчик изменения усиления для зеленого канала"""
        gain_value = value / 100.0
        self.camera.set_gain("G", gain_value)

    def on_b_gain_changed(self, value):
        """Обработчик изменения усиления для синего канала"""
        gain_value = value / 100.0
        self.camera.set_gain("B", gain_value)
    def on_a_gain_changed(self, value):
        """Обработчик изменения усиления для синего канала"""
        gain_value = value / 100.0
        self.camera.set_gain("A", gain_value)
    def on_contrast_changed(self, value):
        c_val = value / 100.0
        self.camera.set_contrast(c_val)
    def on_save_btn_clicked(self):
        pixmap = self.label.pixmap()
        if pixmap is None or pixmap.isNull():
            print("fail to save")
            pass
        dt = datetime.datetime.now()
        filename = dt.strftime('%m_%d_%Y_%H_%M_%S') + '.png'
        success = pixmap.save(filename)
        print(f"Saving is {success}")
        
        

    def update_frame(self):
        try:
            # Получаем QImage напрямую из моста
            start_time = time.time()
            qimg = self.camera.get_rgb_image(self.preview_channel)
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
    def _on_preview_channel_changed(self, value):
        self.preview_channel = value

    def closeEvent(self, event):
        self.timer.stop()
        self.camera.close()
        event.accept()

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())