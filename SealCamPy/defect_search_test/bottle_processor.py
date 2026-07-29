import cv2
import numpy as np
import json
import os
from typing import Optional, Tuple, List, Dict, Any


class DefectDetector:
    def __init__(self, settings_path: str = "settings.json"):
        self.settings_path = settings_path
        self._load_settings()

    def _load_settings(self):
        """Загружает настройки из JSON-файла."""
        if not os.path.exists(self.settings_path):
            raise FileNotFoundError(f"Settings file not found: {self.settings_path}")

        with open(self.settings_path, 'r') as f:
            config = json.load(f)

        obj = config["obj_detection"]
        self.detection_mode = obj.get("detection_mode", "grayscale")  # по умолчанию — grayscale

        if self.detection_mode == "color":
            self.h_range = obj["h_range"]
            self.s_range = obj["s_range"]
            self.v_range = obj["v_range"]

        defc = config["def_detection"]

        # Общие параметры
        self.center_offsets = obj["center_offsets"]
        self.roi_radius = obj["roi_radius"]
        self.k_size = obj["k_size"]
        self.bottle_sizes = obj["bottle_sizes"]  # [outer, inner, tolerance]
        self.bottle_padding = obj.get("bottle_padding", 20)  # по умолчанию 20
        self.clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))

        # HSV маска
        self.h_range = obj["h_range"]
        self.s_range = obj["s_range"]
        self.v_range = obj["v_range"]

        # Зоны дефектов
        self.underpress_zones_sizes = defc["underpress_zones_sizes"]
        self.string_zones_sizes = defc["string_zones_sizes"]
        self.overpress_zones_sizes = defc["overpress_zones_sizes"]

        # Пороги и площади
        self.thresholds = defc["thresholds"]  # [B, G, R]
        self.underpress_min_defect_area = defc["underpress_min_defect_area"]
        self.string_min_defect_area = defc["string_min_defect_area"]
        self.overpress_min_defect_area = defc["overpress_min_defect_area"]
        self.dirt_zones_sizes = defc.get("dirt_zones_sizes", [265, 250])
        self.dirt_min_defect_area = defc.get("dirt_min_defect_area", 300)

        # Внутренние переменные (не сохраняются в JSON)
        self._src_img = None
        self._roi_img = None
        self._hsv_mask = None
        self._bottle_img = None
        self._bottle_center = None
        self._bottle_radius = None
        self._bottle_img_clean = None      # ← для анализа (кольцо без padding)
        self._bottle_img_padded = None     # ← для визуализации (с отступом)
        self._bottle_vis_offset = (0, 0)   # ← смещение padded относительно clean

    def save_settings(self, path: Optional[str] = None):
        path = path or self.settings_path
        config = {
            "camera_settings": {},
            "obj_detection": {
                "detection_mode": self.detection_mode,
                "h_range": self.h_range if hasattr(self, 'h_range') else [0, 179],
                "s_range": self.s_range if hasattr(self, 's_range') else [0, 255],
                "v_range": self.v_range if hasattr(self, 'v_range') else [0, 255],
                "grayscale_s_max": getattr(self, 'grayscale_s_max', 80),
                "grayscale_v_range": [getattr(self, 'grayscale_v_min', 50), getattr(self, 'grayscale_v_max', 220)],
                "center_offsets": self.center_offsets,
                "roi_radius": self.roi_radius,
                "k_size": self.k_size,
                "bottle_sizes": self.bottle_sizes
            },
            "def_detection": {
                "underpress_zones_sizes": self.underpress_zones_sizes,
                "string_zones_sizes": self.string_zones_sizes,
                "overpress_zones_sizes": self.overpress_zones_sizes,
                "thresholds": self.defect_thresholds,  # теперь это dict
                "underpress_min_defect_area": self.underpress_min_defect_area,
                "string_min_defect_area": self.string_min_defect_area,
                "overpress_min_defect_area": self.overpress_min_defect_area
            }
        }
        with open(path, 'w') as f:
            json.dump(config, f, indent=4)

    # -------------------------
    # Публичные методы
    # -------------------------

    def crop2ROI(self, src_img: np.ndarray) -> np.ndarray:
        """Вырезает ROI по центру с учётом смещения и радиуса."""
        self._src_img = src_img.copy()
        h, w = src_img.shape[:2]

        center_x = np.clip(w // 2 + self.center_offsets[0], 0, w)
        center_y = np.clip(h // 2 + self.center_offsets[1], 0, h)

        mask = np.zeros((h, w), dtype=np.uint8)
        cv2.circle(mask, (center_x, center_y), self.roi_radius, 255, -1)
        masked = cv2.bitwise_and(src_img, src_img, mask=mask)

        y1 = max(0, center_y - self.roi_radius)
        y2 = min(h, center_y + self.roi_radius)
        x1 = max(0, center_x - self.roi_radius)
        x2 = min(w, center_x + self.roi_radius)

        self._roi_img = masked[y1:y2, x1:x2]
        return self._roi_img.copy()

    def create_hsv_mask(self, img: Optional[np.ndarray] = None) -> np.ndarray:
        """Создаёт маску для поиска бутылки: либо по цвету, либо по серым тонам."""
        img = img if img is not None else self._roi_img
        if img is None:
            raise ValueError("ROI image not set. Call crop2ROI first.")

        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)

        h, s, v = cv2.split(hsv)
        
        v_clahe = self.clahe.apply(v)
        hsv_clahe = cv2.merge([h, s, v_clahe])

        # if self.detection_mode == "color":
        #     lower = np.array([self.h_range[0], self.s_range[0], self.v_range[0]])
        #     upper = np.array([self.h_range[1], self.s_range[1], self.v_range[1]])
        # else:  # grayscale mode
        #     lower = np.array([0, self.s_range[0], self.v_range[0]])
        #     upper = np.array([255, self.s_range[1], self.v_range[1]])
        h_min = self.h_range[0]
        h_max = self.h_range[1]

        s_min = self.s_range[0]
        s_max = self.s_range[1]

        v_min = self.v_range[0]
        v_max = self.v_range[1]
        # lower = np.array([self.h_range[0], self.s_range[0], self.v_range[0]])
        # upper = np.array([self.h_range[1], self.s_range[1], self.v_range[1]])

        lower = np.array([h_min, s_min, v_min])
        upper = np.array([h_max, s_max, v_max])

        mask = cv2.inRange(hsv_clahe, lower, upper)
        # mask = cv2.inRange(hsv, lower, upper)

        kernel_open = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (self.k_size, self.k_size))
        # kernel_close = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15))
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel_open)
        # mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel_close)

        self._hsv_mask = mask
        return mask.copy()

    def crop2bottle(self, img: Optional[np.ndarray] = None, mask: Optional[np.ndarray] = None) -> np.ndarray:
        """Возвращает изображение кольца БЕЗ отступа (для анализа).
        Внутренне сохраняет также версию С отступом (для визуализации)."""
        img = img if img is not None else self._roi_img
        mask = mask if mask is not None else self._hsv_mask
        if img is None or mask is None:
            raise ValueError("ROI image and HSV mask must be set.")

        # ... (поиск контура, fit_circle — как раньше)
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not contours:
            raise RuntimeError("No contours found in HSV mask.")

        contours = sorted(contours, key=cv2.contourArea, reverse=True)
        main_contour = None
        for cnt in contours:
            _, radius = cv2.minEnclosingCircle(cnt)
            if self.bottle_sizes[0] - self.bottle_sizes[2] <= radius <= self.bottle_sizes[0] + self.bottle_sizes[2]:
                main_contour = cnt
                break
        if main_contour is None:
            main_contour = contours[0]

        cleaned = self._remove_positive_outliers(main_contour)

        (center_x_mc, center_y_mc), rad_mc = cv2.minEnclosingCircle(cleaned)
        points = cleaned[:, 0, :].astype(np.float64)
        distances = np.sqrt((points[:, 0] - center_x_mc)**2 + (points[:, 1] - center_y_mc)**2)

        R_outer = self.bottle_sizes[0]
        tolerance = self.bottle_sizes[2]
        valid_mask = (R_outer - tolerance <= distances) & (distances <= R_outer + tolerance)
        filtered_points = points[valid_mask]

        if len(filtered_points) < 3:
            valid_mask = np.abs(distances - rad_mc) <= tolerance
            filtered_points = points[valid_mask]

        cx, cy, radius = self._fit_circle_robust(filtered_points)

        self._bottle_center = (cx, cy)
        self._bottle_radius = radius

        # === 1. Аналитическое изображение: ТОЛЬКО кольцо (без padding) ===
        mask_clean = np.zeros(img.shape[:2], dtype=np.uint8)
        cv2.circle(mask_clean, (int(cx), int(cy)), int(radius), 255, -1)
        cv2.circle(mask_clean, (int(cx), int(cy)), self.bottle_sizes[1], 0, -1)
        self._bottle_img_clean = cv2.bitwise_and(img, img, mask=mask_clean)

        # Обрезаем до квадрата вокруг центра (без отступа)
        r_int = int(radius)
        y1_clean = max(0, int(cy) - r_int)
        y2_clean = min(img.shape[0], int(cy) + r_int)
        x1_clean = max(0, int(cx) - r_int)
        x2_clean = min(img.shape[1], int(cx) + r_int)
        cropped_clean = self._bottle_img_clean[y1_clean:y2_clean, x1_clean:x2_clean]
        self._bottle_img_clean = cropped_clean

        # === 2. Визуальное изображение: с отступом (только цвет, без маски!) ===
        pad = self.bottle_padding
        x1_vis = max(0, int(cx) - r_int - pad)
        y1_vis = max(0, int(cy) - r_int - pad)
        x2_vis = min(img.shape[1], int(cx) + r_int + pad)
        y2_vis = min(img.shape[0], int(cy) + r_int + pad)

        self._bottle_img_padded = img[y1_vis:y2_vis, x1_vis:x2_vis].copy()
        # Смещение: на сколько пикселей "clean" сдвинут относительно "padded"
        self._bottle_vis_offset = (x1_clean - x1_vis, y1_clean - y1_vis)

        # Возвращаем изображение ДЛЯ АНАЛИЗА (без отступа!)
        return self._bottle_img_clean.copy()

    def find_defects(
        self,
        img: Optional[np.ndarray] = None,
        return_all: bool = True
    ) -> Dict[str, List[Dict[str, Any]]]:
        """
        Находит дефекты всех типов.
        
        Args:
            img: изображение бутылки (кольцо). Если None — используется внутреннее.
            return_all: если True — возвращает все дефекты, иначе только критические.
        
        Returns:
            Словарь с ключами: 'string', 'underpress', 'overpress', 'dirt'.
            Каждое значение — список словарей с полями: 'contour', 'area', 'is_critical'.
        """
        img = img if img is not None else self._bottle_img_clean
        if img is None:
            raise ValueError("Bottle image not set. Call crop2bottle first.")

        b, g, r = cv2.split(img)
        h, w = img.shape[:2]
        cx, cy = w // 2, h // 2

        results = {
            "string": [],
            "underpress": [],
            "overpress": [],
            "dirt": []
        }

        # Вспомогательная функция для обработки канала
        def _process_channel(channel, outer_zone, inner_zone, threshold_val, min_area, is_inverted=False, use_morph=False):
            outer = min(outer_zone, min(h, w) // 2)
            mask_zone = np.zeros((h, w), dtype=np.uint8)
            cv2.circle(mask_zone, (cx, cy), outer, 255, -1)
            cv2.circle(mask_zone, (cx, cy), inner_zone, 0, -1)

            if is_inverted:
                _, thresh = cv2.threshold(channel, threshold_val, 255, cv2.THRESH_BINARY_INV)
            else:
                _, thresh = cv2.threshold(channel, threshold_val, 255, cv2.THRESH_BINARY)

            # Опциональная морфология для "грязи"
            if use_morph:
                kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
                thresh = cv2.morphologyEx(thresh, cv2.MORPH_CLOSE, kernel)

            masked = cv2.bitwise_and(thresh, thresh, mask=mask_zone)
            contours, _ = cv2.findContours(masked, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)

            defects = []
            for cnt in contours:
                area = cv2.contourArea(cnt)
                is_critical = area >= min_area
                defect = {
                    "contour": cnt,
                    "area": float(area),
                    "is_critical": is_critical
                }
                if return_all or is_critical:
                    defects.append(defect)
            return defects

        # --- Нить (зелёный) ---
        results["string"] = _process_channel(
            g,
            self.string_zones_sizes[0],
            self.string_zones_sizes[1],
            self.thresholds[1],
            self.string_min_defect_area,
            is_inverted=False
        )

        # --- Недопресс (синий, инвертированный) ---
        results["underpress"] = _process_channel(
            b,
            self.underpress_zones_sizes[0],
            self.underpress_zones_sizes[1],
            self.thresholds[0],
            self.underpress_min_defect_area,
            is_inverted=True
        )

        # --- Перепресс (красный) ---
        results["overpress"] = _process_channel(
            r,
            self.overpress_zones_sizes[0],
            self.overpress_zones_sizes[1],
            self.thresholds[2],
            self.overpress_min_defect_area,
            is_inverted=False
        )

        # --- Грязь (опционально, можно добавить позже) ---
        # Пока оставим пустым или реализуем по аналогии при необходимости
                # --- Грязь ---
        results["dirt"] = _process_channel(
            r,
            self.dirt_zones_sizes[0],
            self.dirt_zones_sizes[1],
            self.thresholds[3],
            self.dirt_min_defect_area,
            is_inverted=False,
            use_morph=True  # ← объединяет мелкие пятна
        )

        return results

    # -------------------------
    # Приватные методы
    # -------------------------

    def _remove_positive_outliers(self, contour: np.ndarray, outlier_threshold: float = 1.5) -> np.ndarray:
        points = contour[:, 0, :].astype(np.float64)
        center = np.median(points, axis=0)
        distances = np.linalg.norm(points - center, axis=1)
        med_dist = np.median(distances)
        mad = np.median(np.abs(distances - med_dist))
        threshold = med_dist + outlier_threshold * mad
        inlier_mask = distances <= threshold
        if np.sum(inlier_mask) < 3:
            return contour
        filtered = points[inlier_mask]
        return filtered.reshape(-1, 1, 2).astype(np.int32)

    def _fit_circle_robust(self, points: np.ndarray, max_iterations: int = 5, inlier_threshold: float = 8) -> Tuple[float, float, float]:
        points = np.array(points, dtype=np.float64)
        if points.ndim == 3 and points.shape[1] == 1:
            points = points[:, 0, :]  # из (N, 1, 2) → (N, 2)
        elif points.ndim == 2 and points.shape[1] != 2:
            raise ValueError(f"Expected points of shape (N, 2), got {points.shape}")
        elif points.ndim == 1:
        # Очень редкий случай — но на всякий
            points = points.reshape(-1, 2)
        if len(points) < 3:
            cx, cy = points.mean(axis=0)
            r = np.linalg.norm(points - [cx, cy], axis=1).mean()
            return (cx, cy, r)

        best_inliers = []
        best_circle = None

        for _ in range(max_iterations):
            idx = np.random.choice(len(points), size=3, replace=False)
            p1, p2, p3 = points[idx]
            try:
                A = np.array([
                    [2*(p2[0] - p1[0]), 2*(p2[1] - p1[1])],
                    [2*(p3[0] - p1[0]), 2*(p3[1] - p1[1])]
                ])
                B = np.array([
                    p2[0]**2 - p1[0]**2 + p2[1]**2 - p1[1]**2,
                    p3[0]**2 - p1[0]**2 + p3[1]**2 - p1[1]**2
                ])
                center = np.linalg.solve(A, B)
                radius = np.linalg.norm(p1 - center)
            except np.linalg.LinAlgError:
                continue

            distances_all = np.linalg.norm(points - center, axis=1)
            inlier_mask = np.abs(distances_all - radius) < inlier_threshold
            inlier_indices = np.where(inlier_mask)[0]

            if len(inlier_indices) > len(best_inliers):
                best_inliers = inlier_indices
                best_circle = (center[0], center[1], radius)

        if best_circle is not None and len(best_inliers) >= 3:
            inlier_points = points[best_inliers]
            x, y = inlier_points[:, 0], inlier_points[:, 1]
            A = np.column_stack([x, y, np.ones(len(x))])
            b = x**2 + y**2
            try:
                c, d, e = np.linalg.lstsq(A, b, rcond=None)[0]
                center_x = c / 2
                center_y = d / 2
                radius = np.sqrt(e + center_x**2 + center_y**2)
                return (center_x, center_y, radius)
            except np.linalg.LinAlgError:
                return best_circle

        try:
            (cx, cy), r = cv2.minEnclosingCircle(points.reshape(-1, 1, 2))
            return (cx, cy, r)
        except:
            cx, cy = points.mean(axis=0)
            r = np.linalg.norm(points - [cx, cy], axis=1).mean()
            return (cx, cy, r)
    def visualize_defects(self, defects: dict, vis_type: bool = True) -> np.ndarray:
        """
        Визуализирует дефекты на изображении с отступом.
        Автоматически переносит контуры из системы координат clean → padded.
        """
        if self._bottle_img_padded is None:
            raise RuntimeError("Padded bottle image not available. Call crop2bottle first.")

        vis = self._bottle_img_padded.copy()

        colors = {
            "string": (0, 255, 0),      # зелёный
            "underpress": (255, 255, 255),  # белый
            "overpress": (0, 0, 255),   # красный
            "dirt": (0, 255, 255)       # жёлтый
        }

        dx, dy = self._bottle_vis_offset  # смещение: padded = clean + (dx, dy)

        for defect_type, defect_list in defects.items():
            color = colors.get(defect_type, (128, 128, 128))
            for defect in defect_list:
                # Копируем контур и сдвигаем его в систему координат padded
                cnt = defect["contour"].copy()
                cnt[:, 0, 0] += dx  # x += dx
                cnt[:, 0, 1] += dy  # y += dy

                if defect["is_critical"]:
                    if vis_type is True:
                        cv2.drawContours(vis, [cnt], -1, color, thickness=-1)
                    else:
                        (x,y),r = cv2.minEnclosingCircle(cnt)
                        center = (int(x), int(y))
                        r = int(r) + 20
                        cv2.circle(vis, center, r, color, 2)
                else:
                    overlay = vis.copy()
                    cv2.drawContours(overlay, [cnt], -1, (100, 100, 100), thickness=-1)
                    vis = cv2.addWeighted(vis, 0.7, overlay, 0.3, 0)

        return vis
    
    def analyze(self, image: cv2.Mat):
        roi = self.crop2ROI(image)
        mask = self.create_hsv_mask(roi)
        bottle = self.crop2bottle(roi, mask)
        all_defects = self.find_defects(return_all=True)
        return all_defects