import sys
import os
import json
import cv2
import numpy as np
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QPushButton, QVBoxLayout,
    QWidget, QFileDialog, QLabel, QMessageBox
)
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtCore import Qt

# Импортируйте ваш класс (предполагается, что он в том же каталоге или в PYTHONPATH)
from defect_processor import ImageAnalyzer, AnalysisParams  # ← замените на имя вашего файла


class TestAnalyzerApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Тест анализатора дефектов")
        self.resize(1000, 700)

        self.central_widget = QWidget()
        self.setCentralWidget(self.central_widget)

        self.layout = QVBoxLayout()
        self.btn_open = QPushButton("Выбрать изображение")
        self.btn_open.clicked.connect(self.select_image)

        self.image_label = QLabel()
        self.image_label.setAlignment(Qt.AlignCenter)

        self.layout.addWidget(self.btn_open)
        self.layout.addWidget(self.image_label)
        self.central_widget.setLayout(self.layout)

        # Настройки анализа (можно загрузить из файла)
        self.params = AnalysisParams()
        # self.params = AnalysisParams.load_from_file("analysis_settings.json")
        # Подключаем логи к консоли
        self.log_message_handler = lambda time_str, level, msg: print(f"[{time_str}][{level}] {msg}")

    def select_image(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Выберите изображение",
            "",
            "Images (*.png *.jpg *.jpeg *.bmp)"
        )
        if file_path:
            self.run_analysis(file_path)

    def run_analysis(self, image_path: str):
        try:
            # analyzer = ImageAnalyzer(log_level="DEBUG")
            # result = analyzer.analyze(image_path)

            analyzer = ImageAnalyzer(log_level="DEBUG", params=self.params)
            # Подключаем логи к консоли
            analyzer.log_message.connect(self.log_message_handler)

            result = analyzer.analyze(image_path)

            if not result.get("success"):
                raise RuntimeError(result.get("error", "Неизвестная ошибка"))

            # Вывод в консоль
            print("\n" + "="*60)
            print("РЕЗУЛЬТАТ АНАЛИЗА:")
            print("="*60)
            print(f"Изображение: {result['image_path']}")
            print(f"Радиус бутылки: {result['bottle_radius']:.1f} px")
            print(f"Всего дефектов: {result['total_defects']}")
            for defect_type, defects in result["defects"].items():
                critical = sum(1 for d in defects if d["critical"])
                print(f"  {defect_type}: всего={len(defects)}, критичных={critical}")
                for i, d in enumerate(defects):
                    print(f"    [{i}] площадь={d['area']:.0f}, критичен={d['critical']}, bbox={d['bbox']}")

            # Визуализация
            self.visualize_result(image_path, result)

        except Exception as e:
            QMessageBox.critical(self, "Ошибка", f"Анализ завершился с ошибкой:\n{e}")
            print(f"[ERROR] {e}")

    def visualize_result(self, image_path: str, result: dict):
        # Загружаем исходное изображение
        img = cv2.imread(image_path)
        if img is None:
            return

        # Получаем смещения
        roi_y0, roi_x0 = result["roi_offsets"]
        bottle_y0, bottle_x0 = result["bottle_offsets"]

        # Рисуем дефекты
        for defect_type, defects in result["defects"].items():
            color = {
                "underpress": (255, 50, 50),    # синий
                "string": (50, 255, 50),        # зелёный
                "overpress": (50, 50, 255),     # красный
            }.get(defect_type, (255, 255, 255))

            for d in defects:
                x, y, w, h = d["bbox"]
                # Переводим координаты из системы "бутылка" → "ROI" → "исходное изображение"
                abs_x = roi_x0 + bottle_x0 + x
                abs_y = roi_y0 + bottle_y0 + y
                abs_w, abs_h = w, h

                cv2.rectangle(img, (abs_x, abs_y), (abs_x + abs_w, abs_y + abs_h), color, 2)
                label = "CRIT" if d["critical"] else "minor"
                cv2.putText(img, f"{defect_type[:3]} {label}", (abs_x, abs_y - 5),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1)

        # Конвертируем в QPixmap
        img_rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
        h, w, ch = img_rgb.shape
        bytes_per_line = ch * w
        q_img = QImage(img_rgb.data, w, h, bytes_per_line, QImage.Format_RGB888)
        pixmap = QPixmap.fromImage(q_img)
        self.image_label.setPixmap(pixmap.scaled(
            self.image_label.width(),
            self.image_label.height(),
            Qt.KeepAspectRatio,
            Qt.SmoothTransformation
        ))
    def log_message_handler(self, time_str: str, level: str, msg: str):
        print(f"[{time_str}][{level}] {msg}")


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = TestAnalyzerApp()
    window.show()
    sys.exit(app.exec())