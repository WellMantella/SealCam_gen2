import numpy as np
from PySide6.QtGui import QImage
from PySide6.QtCore import QObject, Signal
from cameraHandler import CameraHandler
import time, cv2
class CameraQtBridge(QObject):
    """
    Мост между CameraHandler и Qt для работы с RGB888.
    Все методы синхронные — вызываются по запросу (например, по триггеру).
    """
    frame_acquired = Signal()

    def __init__(self):
        self._camera = CameraHandler()

    def get_rgb_image(self, channel) -> QImage:
        """Получает RGB888 кадр и конвертирует в QImage."""
        frame = self._camera.get_frame()
        self.frame_acquired.emit()
        return self._rgb888_to_qimage(frame, channel)

    def get_rgb_image_fast(self) -> QImage:
        """Быстрая версия без применения gains (если они не нужны для отображения)."""
        frame = self._camera.get_frame_fast()  # Добавьте этот метод в CameraHandler
        return self._rgb888_to_qimage(frame)

    # --- Вспомогательные функции ---
    def _rgb888_to_qimage(self, rgb888: np.ndarray, channel) -> QImage:
        start_time = time.time()
        
        # Выбираем канал ДО получения размеров
        # match channel:
        #     case 1:
        #         rgb888 = rgb888[:,:,0]  # Красный канал
        #     case 2:
        #         rgb888 = rgb888[:,:,1]  # Зеленый канал  
        #     case 3:
        #         rgb888 = rgb888[:,:,2]  # Синий канал
        r_ch, g_ch, b_ch = cv2.split(rgb888)
        channels = [r_ch, g_ch, b_ch]

        # Получаем размеры ПОСЛЕ выбора канала
        if len(rgb888.shape) == 3:
            h, w, ch = rgb888.shape
        else:
            h, w = rgb888.shape
            ch = 1

        # Проверяем формат
        if rgb888.dtype != np.uint8:
            rgb888 = np.clip(rgb888, 0, 255).astype(np.uint8)
        
        # Создаем QImage с правильным шагом байт
        match channel:
            case 0:
                # RGB888: 3 байта на пиксель
                qimg = QImage(
                    rgb888.data,
                    w, h,
                    w * 3,  # ✅ ПРАВИЛЬНО: ширина * 3 байта
                    QImage.Format_RGB888
                )
            case 1 | 2 | 3:
                # Grayscale8: 1 байт на пиксель
                qimg = QImage(
                    channels[channel-1].data,
                    w, h,
                    w,  # ✅ ПРАВИЛЬНО: ширина * 1 байт
                    QImage.Format_Grayscale8
                )
        
        # Всегда делаем копию, чтобы данные не освободились
        qimg = qimg.copy()

        end_time = time.time()
        print(f"converted to image for {(end_time-start_time)*1000:.2f} ms")
        return qimg

    def _bgr888_to_qimage(self, bgr888: np.ndarray) -> QImage:
        """Конвертирует BGR888 → QImage (Format_RGB888)."""
        start_time = time.time()
        
        # Конвертируем BGR в RGB
        rgb888 = cv2.cvtColor(bgr888, cv2.COLOR_BGR2RGB)
        
        h, w = rgb888.shape[:2]
        qimg = QImage(
            rgb888.data,
            w,
            h,
            w * 3,
            QImage.Format_RGB888
        ).copy()

        end_time = time.time()
        print(f"converted BGR to RGB image for {(end_time-start_time)*1000:.2f} ms")
        return qimg

    # --- Управление камерой ---
    def set_gain(self, channel: str, value: float) -> bool:
        return self._camera.set_gains(channel, value)  # исправлено на set_gains
    def set_contrast(self, value):
        self._camera.set_contrast(value)

    def get_gains(self):
        return self._camera.gains

    def reset_gains(self):
        """Сбрасывает gains к значениям по умолчанию."""
        self._camera.reset_gains()

    def close(self):
        del self._camera

    # --- Дополнительные утилиты ---
    def get_image_stats(self, image: np.ndarray) -> dict:
        """Возвращает статистику по изображению для отладки."""
        return {
            'shape': image.shape,
            'dtype': str(image.dtype),
            'min': np.min(image),
            'max': np.max(image),
            'mean': np.mean(image),
            'size_MB': image.nbytes / (1024 * 1024)
        }