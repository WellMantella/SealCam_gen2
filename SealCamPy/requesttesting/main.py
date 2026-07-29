import sys
import numpy as np
import cv2
from picamera2 import Picamera2
from PySide6.QtWidgets import QApplication, QMainWindow, QLabel, QPushButton, QVBoxLayout, QWidget
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtCore import Qt


class CameraApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Raw Capture → QImage")
        self.resize(1500, 1100)

        # Инициализация камеры
        self.picam2 = Picamera2()
        config = self.picam2.create_still_configuration(
            raw={"format": "SBGGR10", "size": (1456, 1088)},
            buffer_count=1
        )
        self.picam2.configure(config)
        self.picam2.set_controls({"ExposureTime": 2000})
        self.picam2.start()

        # GUI
        self.label = QLabel("Нажмите 'Снять кадр'")
        self.label.setAlignment(Qt.AlignCenter)
        self.label.setStyleSheet("background-color: black; color: white;")

        self.btn = QPushButton("Снять кадр")
        self.btn.clicked.connect(self.capture_and_display)

        layout = QVBoxLayout()
        layout.addWidget(self.label)
        layout.addWidget(self.btn)

        container = QWidget()
        container.setLayout(layout)
        self.setCentralWidget(container)

        print("Camera ready. Press button to capture.")

    def capture_and_display(self):
        request = self.picam2.capture_request()
        try:
            raw_array = request.make_array("raw")

            # Обработка raw (как в вашем коде)
            if raw_array.dtype == np.uint8 and raw_array.shape == (1088, 1456 * 2 + 32):
                raw_cropped = raw_array[:, :1456 * 2]
                raw_array_U16 = raw_cropped.view(np.uint16)
            else:
                raise ValueError(f"Unexpected raw format: {raw_array.dtype}, {raw_array.shape}")

            # Демозаика
            demosaiced = cv2.cvtColor(raw_array_U16, cv2.COLOR_BAYER_BG2BGR)  # BGR, uint8

            # Конвертация в QImage (16-битная версия — но у вас uint8!)
            # Так как demosaiced — uint8, используем Format_BGR888
            h, w = demosaiced.shape[:2]
            qimg = QImage(
                demosaiced.data,
                w,
                h,
                w * 3,
                QImage.Format_BGR888
            ).copy()

            # Отображение
            pixmap = QPixmap.fromImage(qimg)
            self.label.setPixmap(
                pixmap.scaled(
                    self.label.width(),
                    self.label.height(),
                    Qt.KeepAspectRatio,
                    Qt.SmoothTransformation
                )
            )

        finally:
            request.release()  # ← критически важно!

    def closeEvent(self, event):
        self.picam2.stop()
        self.picam2.close()
        event.accept()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = CameraApp()
    window.show()
    sys.exit(app.exec())