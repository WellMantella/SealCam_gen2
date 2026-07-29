import cv2, os
import time
import numpy as np
from picamera2 import Picamera2
from numba import jit, njit ,prange

os.environ['NUMBA_NUM_THREADS'] = '4'

SCALE = 65536
SCALE8 = 255

@jit(nopython=True, cache=True, parallel=True, fastmath=True)
def apply_gains_int(arr, gains_int, scale):
    h, w = arr.shape
    r_mult, g_mult, b_mult = gains_int[0], gains_int[1], gains_int[2]

    for i in prange(h):
        for j in range(w):
            if i % 2 == 0:
                if j % 2 == 0:
                    mult = r_mult
                else:
                    mult = g_mult
            else:
                if j % 2 == 0:
                    mult = g_mult
                else:
                    mult = b_mult

            val = arr[i, j]
            result = (val * mult) // scale
            arr[i, j] = result

class CameraHandler():
    def __init__(self):
        self._gains = np.array([1.0, 1.0, 1.0])
        self._gains_int = np.round(self._gains * SCALE).astype(np.int32)
        self._picam = Picamera2()
        config = self._picam.create_still_configuration(
        # config = self._picam.create_preview_configuration(
            main= {
            "format": "BGR888",
            "size": (1456, 1088)    
            },
            raw={
            "format": "SBGGR10",
            "size": (1456, 1088)
        }, buffer_count=2,
        controls= {
            'FrameRate':60,
            "FrameDurationLimits": (33333, 33333)
        })
        self._picam.configure(config)
        self._picam.set_controls({
            "ExposureTime": 2000
        })
        self._picam.start()
        time.sleep(1)
        temp = self.get_frame()
        print("Camera Driver is Ready")

    def __del__(self):
        self._picam.stop()
        self._picam.close()

    def get_frame(self):
        start_time = time.time()
        raw_array = self._picam.capture_array("raw")
        end_time = time.time()
        print(f"Frame got for {(end_time-start_time)*1000}")
        if(raw_array.dtype == np.uint8 and raw_array.shape == (1088, 1456 * 2 + 32)):
            raw_cropped = raw_array[:, :1456 * 2]
            raw_array_U16 = raw_cropped.view(np.uint16)
        apply_gains_int(raw_array_U16, self._gains_int, SCALE)
        demosaied = cv2.demosaicing(raw_array_U16, cv2.COLOR_BAYER_BG2BGR)
        return demosaied
    
    @property
    def gains(self) -> np.array:
        return self._gains
    def set_gains(self, ch:str, gain:float)->bool:
        ch = ch.upper()
        if gain < 0:
            return False
        match ch:
            case "R":
                self._gains[0] = gain
            case "G":
                self._gains[1] = gain
            case "B":
                self._gains[2] = gain
            case "A":
                self._gains = gain
        return True