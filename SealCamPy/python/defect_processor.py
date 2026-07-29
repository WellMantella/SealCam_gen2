import cv2
import numpy as np
import logging
from typing import Optional, Tuple, List, Dict, Any
from PySide6.QtCore import QObject, Signal
from dataclasses import dataclass
import time
from functools import wraps


@dataclass
class AnalysisParams:
    # ROI (область интереса на исходном изображении)
    roi_offset_x: int = -100
    roi_offset_y: int = 65
    roi_radius: int = 500

    # Параметры поиска бутылки
    min_bottle_radius: int = 230
    max_bottle_radius: int = 300
    bottle_area_threshold: int = 200_000
    bottle_padding: int = 20  # ← добавлено!

    # Маски дефектов: [внутренний отступ, внешний отступ]
    underpress_mask_offsets: Tuple[int, int] = (0, 25)
    string_mask_offsets: Tuple[int, int] = (5, 5)
    overpress_mask_offsets: Tuple[int, int] = (30, 10)

    # Пороги бинаризации каналов
    underpress_channel_thresh: int = 80
    string_channel_thresh: int = 100
    overpress_channel_thresh: int = 30

    # Пороги площади дефектов
    underpress_defect_thresh: int = 500
    string_defect_thresh: int = 100
    overpress_defect_thresh: int = 100


def timer(analyzer_method):
    @wraps(analyzer_method)
    def wrapper(self, *args, **kwargs):
        if self._log_level <= logging.DEBUG:
            start = time.perf_counter()
            result = analyzer_method(self, *args, **kwargs)
            elapsed_ms = (time.perf_counter() - start) * 1000
            self._log(logging.DEBUG, f"Метод {analyzer_method.__name__} выполнен за {elapsed_ms:.2f} мс")
            return result
        else:
            return analyzer_method(self, *args, **kwargs)
    return wrapper


class ImageAnalyzer(QObject):
    progress = Signal(int)
    log_message = Signal(str, str, str)
    finished = Signal(dict)
    error = Signal(str)

    def __init__(self, log_level="INFO", params: Optional[AnalysisParams] = None):
        super().__init__()
        self._log_level = getattr(logging, log_level.upper(), logging.INFO)
        self.params = params or AnalysisParams()

    def _log(self, level: int, msg: str):
        if level >= self._log_level:
            time_str = logging.Formatter().formatTime(logging.LogRecord("", 0, "", 0, "", (), None))
            level_name = logging.getLevelName(level)
            self.log_message.emit(time_str.split(",")[0], level_name, msg)

    def _logger(self, level: int, msg: str):
        self._log(level, msg)

    @timer
    def analyze(self, image_path: str) -> Dict[str, Any]:
        try:
            self._log(logging.INFO, f"Загрузка изображения: {image_path}")
            src = cv2.imread(image_path)
            if src is None:
                raise ValueError(f"Не удалось загрузить изображение: {image_path}")

            cropped, roi_offsets = self.extract_roi(src)
            if cropped.size == 0:
                raise ValueError("ROI пуст")

            bottle_data = self.locate_bottle(cropped)
            if bottle_data is None:
                raise ValueError("Бутылка не найдена")

            bottle_img, bottle_img_padded, bottle_offsets = bottle_data
            defects = self._analyze_defects(bottle_img, bottle_img.shape[0] // 2)

            result = {
                "success": True,
                "image_path": image_path,
                "roi_offsets": roi_offsets,          # (y0, x0) — смещение ROI в исходном изображении
                "bottle_offsets": bottle_offsets,    # (y0, x0) — смещение бутылки в ROI
                "bottle_radius": float(bottle_img.shape[0] // 2),
                "bottle_img": bottle_img,            # для анализа
                "bottle_img_padded": bottle_img_padded,  # для визуализации
                "defects": defects,
                "total_defects": sum(len(v) for v in defects.values()),
            }
            self.finished.emit(result)
            return result

        except Exception as e:
            error_msg = f"Ошибка анализа: {str(e)}"
            self._log(logging.ERROR, error_msg)
            self.error.emit(error_msg)
            self.finished.emit({"success": False, "error": str(e)})
            raise

    @timer
    def extract_roi(self, src: np.ndarray) -> Tuple[np.ndarray, Tuple[int, int]]:
        h, w = src.shape[:2]
        cx = w // 2 + self.params.roi_offset_x
        cy = h // 2 + self.params.roi_offset_y
        mask = np.zeros((h, w), dtype=np.uint8)
        cv2.circle(mask, (cx, cy), self.params.roi_radius, 255, -1)

        y0 = max(cy - self.params.roi_radius, 0)
        y1 = min(cy + self.params.roi_radius, h)
        x0 = max(cx - self.params.roi_radius, 0)
        x1 = min(cx + self.params.roi_radius, w)

        masked = cv2.bitwise_and(src, src, mask=mask)
        cropped = masked[y0:y1, x0:x1]
        return cropped, (y0, x0)

    @timer
    def locate_bottle(self, cropped: np.ndarray) -> Optional[Tuple[np.ndarray, np.ndarray, Tuple[int, int]]]:
        hsv = cv2.cvtColor(cropped, cv2.COLOR_BGR2HSV)
        lower_blue = np.array([100, 110, 120])
        upper_blue = np.array([130, 255, 200])
        blue_mask = cv2.inRange(hsv, lower_blue, upper_blue)
        _, thresh = cv2.threshold(blue_mask, 80, 255, cv2.THRESH_BINARY)

        contours, _ = cv2.findContours(thresh, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
        valid_contours = []
        for cnt in contours:
            area = cv2.contourArea(cnt)
            if area > self.params.bottle_area_threshold:
                (x, y), r = cv2.minEnclosingCircle(cnt)
                r = int(r)
                if self.params.min_bottle_radius <= r <= self.params.max_bottle_radius:
                    valid_contours.append((cnt, area, (x, y), r))

        if not valid_contours:
            return None

        valid_contours.sort(key=lambda x: x[1], reverse=True)
        cnt, _, center, radius = valid_contours[0]
        center = (int(center[0]), int(center[1]))
        radius = int(radius)

        # Точная обрезка (для анализа)
        y0 = max(0, center[1] - radius)
        y1 = min(cropped.shape[0], center[1] + radius)
        x0 = max(0, center[0] - radius)
        x1 = min(cropped.shape[1], center[0] + radius)
        bottle_img = cropped[y0:y1, x0:x1]

        # Обрезка с padding'ом (для визуализации)
        pad = self.params.bottle_padding
        y0_p = max(0, center[1] - radius - pad)
        y1_p = min(cropped.shape[0], center[1] + radius + pad)
        x0_p = max(0, center[0] - radius - pad)
        x1_p = min(cropped.shape[1], center[0] + radius + pad)
        bottle_img_padded = cropped[y0_p:y1_p, x0_p:x1_p]

        return bottle_img, bottle_img_padded, (y0, x0)

    @timer
    def _analyze_defects(self, bottle_img: np.ndarray, radius: int) -> Dict[str, List[Dict]]:
        h, w = bottle_img.shape[:2]
        cx, cy = w // 2, h // 2

        b, g, r = cv2.split(bottle_img)

        underpress_mask = self._create_ring_mask(h, w, cx, cy, radius, self.params.underpress_mask_offsets)
        string_mask = self._create_ring_mask(h, w, cx, cy, radius, self.params.string_mask_offsets)
        overpress_mask = self._create_ring_mask(h, w, cx, cy, radius, self.params.overpress_mask_offsets)

        _, under_thresh = cv2.threshold(b, self.params.underpress_channel_thresh, 255, cv2.THRESH_BINARY_INV)
        _, string_thresh = cv2.threshold(g, self.params.string_channel_thresh, 255, cv2.THRESH_BINARY)
        _, over_thresh = cv2.threshold(r, self.params.overpress_channel_thresh, 255, cv2.THRESH_BINARY_INV)

        under_masked = cv2.bitwise_and(under_thresh, under_thresh, mask=underpress_mask)
        string_masked = cv2.bitwise_and(string_thresh, string_thresh, mask=string_mask)
        over_masked = cv2.bitwise_and(over_thresh, over_thresh, mask=overpress_mask)

        under_defects = self._extract_defects(under_masked, self.params.underpress_defect_thresh)
        string_defects = self._extract_defects(string_masked, self.params.string_defect_thresh)
        over_defects = self._extract_defects(over_masked, self.params.overpress_defect_thresh)

        return {
            "underpress": under_defects,
            "string": string_defects,
            "overpress": over_defects,
        }

    @timer
    def _create_ring_mask(self, h: int, w: int, cx: int, cy: int, outer_r: int, offsets: Tuple[int, int]) -> np.ndarray:
        mask = np.zeros((h, w), dtype=np.uint8)
        inner_r = outer_r - offsets[0]
        outer_r = outer_r + offsets[1]
        cv2.circle(mask, (cx, cy), outer_r, 255, -1)
        cv2.circle(mask, (cx, cy), inner_r, 0, -1)
        return mask

    @timer
    def _extract_defects(self, binary_img: np.ndarray, min_area: int) -> List[Dict]:
        contours, _ = cv2.findContours(binary_img, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
        defects = []
        for cnt in contours:
            area = cv2.contourArea(cnt)
            if area > 10:
                is_critical = area >= min_area
                x, y, w, h = cv2.boundingRect(cnt)
                defects.append({
                    "area": float(area),
                    "critical": is_critical,
                    "bbox": [int(x), int(y), int(w), int(h)],
                })
        return defects