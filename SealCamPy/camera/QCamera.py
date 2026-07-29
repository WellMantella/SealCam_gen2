import numpy as np
from PySide6.QtGui import QImage
from cameraHandler import CameraHandler  # ваш драйвер без изменений
import time

class CameraQtBridge:
    """
    Мост между CameraHandler и Qt.
    Все методы синхронные — вызываются по запросу (например, по триггеру).
    """

    def __init__(self):
        self._camera = CameraHandler()

    def get_bgr16_image(self) ->QImage:
        frame = self._camera.get_frame()
        return self._bgr16_to_qimage(frame)


    # --- Вспомогательные функции ---
    def _bgr16_to_qimage(self, bgr16: np.ndarray) -> QImage:
        """Конвертирует BGR16 → QImage (Format_RGBX64)."""
        start_time = time.time()
        h, w = bgr16.shape[:2]
        rgbx16 = np.empty((h, w, 4), dtype=np.uint16)
        rgbx16[:, :, 0] = bgr16[:, :, 2]  # R
        rgbx16[:, :, 1] = bgr16[:, :, 1]  # G
        rgbx16[:, :, 2] = bgr16[:, :, 0]  # B
        rgbx16[:, :, 3] = 65535           # X

        qimg = QImage(
            rgbx16.data,
            w,
            h,
            w * 8,  # 4 канала × 2 байта
            QImage.Format_RGBX64
        ).copy()

        end_time = time.time()
        print(f"converted to image for {(end_time-start_time)*1000:.2f} ms")
        return qimg

    # --- Управление камерой ---
    def set_gain(self, channel: str, value: float) -> bool:
        return self._camera.set_gain(channel, value)

    def close(self):
        del self._camera