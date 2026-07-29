import cv2, os
import time
import numpy as np
from picamera2 import Picamera2
from numba import jit, njit, prange

os.environ['NUMBA_NUM_THREADS'] = '4'

SCALE = 256  # Для 8-битного изображения

@jit(nopython=True, cache=True, parallel=True, fastmath=True)
def apply_gains_rgb888(rgb_array, gains):
    """Применяет gains к готовому RGB888 изображению"""
    h, w, c = rgb_array.shape
    r_gain, g_gain, b_gain = gains[0], gains[1], gains[2]
    
    
    for i in prange(h):
        for j in prange(w):
            # Применяем gains к каждому каналу
            r = min(255, int(rgb_array[i, j, 0] * r_gain))
            g = min(255, int(rgb_array[i, j, 1] * g_gain))
            b = min(255, int(rgb_array[i, j, 2] * b_gain))
            
            rgb_array[i, j, 0] = r
            rgb_array[i, j, 1] = g  
            rgb_array[i, j, 2] = b

class CameraHandler():
    def __init__(self):
        self._gains = np.array([1.0, 1.0, 1.0])
        self._picam = Picamera2()
        self._contrast = 1.0
        
        # Упрощенная конфигурация - убираем несовместимые параметры
        config = self._picam.create_still_configuration(
            main={
                "size": (1456, 1088),
                "format": "RGB888"
            },
            buffer_count=2
        )
        
        self._picam.configure(config)
        
        # Устанавливаем контролы ПОСЛЕ конфигурации
        self._picam.set_controls({
            "ExposureTime": 2000,
            "FrameRate": 60.0,  # Убедитесь, что это float
            "AnalogueGain": 1.0,
            "ColourGains": (1,1),
            "Contrast": self._contrast
        })
        
        self._picam.start()
        time.sleep(2)  # Даем камере больше времени на инициализацию
        
        # Тестовый захват
        try:
            temp = self.get_frame()
            print("Camera Driver is Ready - RGB888 Mode")
        except Exception as e:
            print(f"Camera test failed: {e}")
            raise

    def __del__(self):
        if hasattr(self, '_picam'):
            self._picam.stop()
            self._picam.close()

    def get_frame(self):
        start_time = time.time()
        
        # Получаем готовый RGB888 кадр
        rgb_array = self._picam.capture_array("main")
        
        end_time = time.time()
        print(f"RGB888 Frame captured in {(end_time-start_time)*1000:.2f} ms")
        
        # Применяем gains если они отличаются от [1.0, 1.0, 1.0]
        if not np.allclose(self._gains, [1.0, 1.0, 1.0]):
            apply_gains_rgb888(rgb_array, self._gains)
        
        return cv2.cvtColor(rgb_array, cv2.COLOR_RGB2BGR)

    def get_frame_fast(self):
        """Ультра-быстрая версия без gains коррекции"""
        return self._picam.capture_array("main")

    @property
    def gains(self) -> np.array:
        return self._gains.copy()
    
    def set_gains(self, ch: str, gain: float) -> bool:
        ch = ch.upper()
        if gain < 0:
            return False
            
        if ch == "R":
            self._gains[0] = gain
        elif ch == "G":  
            self._gains[1] = gain
        elif ch == "B":
            self._gains[2] = gain
        elif ch == "A":
            # if isinstance(gain, (list, tuple, np.ndarray)) and len(gain) == 3:
                # self._gains = np.array(gain)
            self._gains *= gain
            # else:
            #     self._gains = np.array([gain, gain, gain])
        else:
            return False
            
        return True
    @property
    def contrast(self)->float:
        return self._contrast
    def set_contrast(self, val:float)->None:
        self._contrast = val
        print(f"New contrast: {val}")
        self._picam.set_controls({
            "Contrast": val
        })

    def reset_gains(self):
        """Сбрасывает gains к значениям по умолчанию"""
        self._gains = np.array([1.0, 1.0, 1.0])