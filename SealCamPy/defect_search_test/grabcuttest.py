import cv2, time, sys
import numpy as np

import numpy as np
import cv2

def fit_circle_robust(points, max_iterations=5, inlier_threshold=10):
    """
    Устойчивая аппроксимация окружности с RANSAC-подобной фильтрацией.
    
    Возвращает: (center_x, center_y, radius)
    """
    points = np.array(points, dtype=np.float64)
    if len(points) < 3:
        # Fallback: центр масс
        cx, cy = points.mean(axis=0)
        r = np.linalg.norm(points - [cx, cy], axis=1).mean()
        return (cx, cy, r)
    
    best_inliers = []
    best_circle = None

    for _ in range(max_iterations):
        # Случайно выбираем 3 точки
        idx = np.random.choice(len(points), size=3, replace=False)
        p1, p2, p3 = points[idx]
        
        # Вычисляем центр окружности по трём точкам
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

        # Находим inliers
        distances = np.linalg.norm(points - center, axis=1)
        inlier_mask = np.abs(distances - radius) < inlier_threshold
        inlier_indices = np.where(inlier_mask)[0]

        if len(inlier_indices) > len(best_inliers):
            best_inliers = inlier_indices
            best_circle = (center[0], center[1], radius)

    # Уточнение по inliers
    if best_circle is not None and len(best_inliers) >= 3:
        inlier_points = points[best_inliers]
        x = inlier_points[:, 0]
        y = inlier_points[:, 1]
        
        # Метод наименьших квадратов для окружности
        A = np.column_stack([x, y, np.ones(len(x))])
        b = x**2 + y**2
        try:
            c, d, e = np.linalg.lstsq(A, b, rcond=None)[0]
            center_x = c / 2
            center_y = d / 2
            radius = np.sqrt(e + center_x**2 + center_y**2)
            return (center_x, center_y, radius)
        except np.linalg.LinAlgError:
            pass

    # Fallback: minEnclosingCircle
    try:
        (cx, cy), r = cv2.minEnclosingCircle(points.reshape(-1, 1, 2))
        return (cx, cy, r)
    except:
        pass

    # Последний fallback: центр масс
    cx, cy = points.mean(axis=0)
    r = np.linalg.norm(points - [cx, cy], axis=1).mean()
    return (cx, cy, r)

def find_center_fixed_radius(points, R_fixed, max_iterations=5, inlier_threshold=10):
    """
    RANSAC-подобный поиск центра окружности с фиксированным радиусом R_fixed.
    """
    points = np.array(points, dtype=np.float64)
    if len(points) < 2:
        return np.mean(points, axis=0) if len(points) > 0 else np.array([0.0, 0.0])
    
    best_inliers = []
    best_center = None

    for _ in range(max_iterations):
        # Случайно выбираем 1 точку
        idx = np.random.randint(len(points))
        p = points[idx]
        
        # Случайный угол для генерации возможного центра
        angle = np.random.rand() * 2 * np.pi
        candidate_center = p + R_fixed * np.array([np.cos(angle), np.sin(angle)])
        
        # Находим inliers: точки, расстояние до центра ≈ R_fixed
        distances = np.linalg.norm(points - candidate_center, axis=1)
        inlier_mask = np.abs(distances - R_fixed) < inlier_threshold
        inlier_indices = np.where(inlier_mask)[0]

        if len(inlier_indices) > len(best_inliers):
            best_inliers = inlier_indices
            best_center = candidate_center

    # Уточнение по inliers
    if best_center is not None and len(best_inliers) >= 2:
        inlier_points = points[best_inliers]
        # Проецируем точки на окружность радиуса R_fixed
        vectors = inlier_points - best_center
        norms = np.linalg.norm(vectors, axis=1, keepdims=True)
        norms[norms == 0] = 1  # избегаем деления на ноль
        projected = best_center + R_fixed * (vectors / norms)
        return np.mean(projected, axis=0)
    
    return best_center if best_center is not None else np.mean(points, axis=0)

def fit_circle_robust_with_prior(points, R_outer=None, tolerance=20, max_iterations=5):
    """
    Устойчивая аппроксимация окружности с использованием априорного знания R_outer.
    
    Если R_outer задан — сначала ищем центр с фиксированным радиусом,
    затем (опционально) уточняем радиус.
    """
    points = np.array(points, dtype=np.float64)
    if len(points) < 3:
        cx, cy = points.mean(axis=0)
        r = np.linalg.norm(points - [cx, cy], axis=1).mean()
        return (cx, cy, r)
    
    if R_outer is not None:
        # Этап 1: Найти центр с фиксированным радиусом
        center = find_center_fixed_radius(
            points, 
            R_fixed=R_outer, 
            max_iterations=max_iterations, 
            inlier_threshold=tolerance
        )
        
        # Этап 2: Уточнить радиус (опционально)
        distances = np.linalg.norm(points - center, axis=1)
        # Фильтруем выбросы
        valid_mask = np.abs(distances - R_outer) <= tolerance * 2
        if np.sum(valid_mask) >= 3:
            radius = np.median(distances[valid_mask])
        else:
            radius = R_outer  # оставляем априорное значение
        
        return (center[0], center[1], radius)
    
    else:
        # Стандартный RANSAC (твой оригинальный код)
        return fit_circle_robust(points, max_iterations=max_iterations, inlier_threshold=tolerance)

def fit_circle_robust_filtered(points, R_outer, tolerance, max_iterations=5, inlier_threshold=10):
    """
    Улучшенная версия fit_circle_robust с предварительной фильтрацией.
    """
    points = np.array(points, dtype=np.float64)
    if len(points) < 3:
        cx, cy = points.mean(axis=0)
        r = np.linalg.norm(points - [cx, cy], axis=1).mean()
        return (cx, cy, r)
    
    # === ШАГ 1: Грубая оценка центра через медиану ===
    rough_center = np.median(points, axis=0)
    
    # === ШАГ 2: Фильтрация точек по расстоянию до грубого центра ===
    distances = np.linalg.norm(points - rough_center, axis=1)
    
    # Оставляем точки, близкие к R_outer (с расширенным допуском)
    extended_tol = tolerance * 2
    valid_mask = (R_outer - extended_tol <= distances) & (distances <= R_outer + extended_tol)
    filtered_points = points[valid_mask]
    
    # Если мало точек — используем все
    if len(filtered_points) < 3:
        filtered_points = points
    
    # === ШАГ 3: RANSAC на отфильтрованных точках ===
    best_inliers = []
    best_circle = None

    for _ in range(max_iterations):
        if len(filtered_points) < 3:
            break
        idx = np.random.choice(len(filtered_points), size=3, replace=False)
        p1, p2, p3 = filtered_points[idx]
        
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

        # Находим inliers ОТНОСИТЕЛЬНО ВСЕХ точек (не только filtered!)
        distances_all = np.linalg.norm(points - center, axis=1)
        inlier_mask = np.abs(distances_all - radius) < inlier_threshold
        inlier_indices = np.where(inlier_mask)[0]

        if len(inlier_indices) > len(best_inliers):
            best_inliers = inlier_indices
            best_circle = (center[0], center[1], radius)

    # Уточнение по inliers
    if best_circle is not None and len(best_inliers) >= 3:
        inlier_points = points[best_inliers]
        x = inlier_points[:, 0]
        y = inlier_points[:, 1]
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

    # Fallback: minEnclosingCircle
    try:
        (cx, cy), r = cv2.minEnclosingCircle(points.reshape(-1, 1, 2))
        return (cx, cy, r)
    except:
        pass

    return (rough_center[0], rough_center[1], R_outer)

def remove_positive_outliers(contour, outlier_threshold=1.5):
    """
    Удаляет точки, сильно выступающие за пределы основной массы.
    """
    points = contour[:, 0, :].astype(np.float64)
    
    # Грубый центр — медиана
    center = np.median(points, axis=0)
    
    # Расстояния до центра
    distances = np.linalg.norm(points - center, axis=1)
    
    # Медиана и MAD (медианное абсолютное отклонение)
    med_dist = np.median(distances)
    mad = np.median(np.abs(distances - med_dist))
    
    # Порог для выбросов (по аналогии с 1.5*IQR)
    threshold = med_dist + outlier_threshold * mad
    
    # Оставляем только точки внутри порога
    inlier_mask = distances <= threshold
    if np.sum(inlier_mask) < 3:
        return contour  # если мало точек — возвращаем оригинал
    
    filtered_points = points[inlier_mask]
    return filtered_points.reshape(-1, 1, 2).astype(np.int32)

# src_img = cv2.imread("defect_search_test/10_03_2025_15_43_08.png")
# src_img = cv2.imread("defect_search_test/10_03_2025_15_43_27.png")
# src_img = cv2.imread("defect_search_test/10_03_2025_23_08_12.png")
# src_img = cv2.imread("defect_search_test/10_03_2025_23_08_20.png")
# src_img = cv2.imread("defect_search_test/10_04_2025_01_09_04.png")
# src_img = cv2.imread("defect_search_test/10_04_2025_01_10_30.png")
# src_img = cv2.imread("defect_search_test/10_04_2025_02_29_21.png")
# src_img = cv2.imread("defect_search_test/10_04_2025_02_40_33.png")
# src_img = cv2.imread("defect_search_test/10_04_2025_08_46_35.png")
src_img = cv2.imread("defect_search_test/10_04_2025_09_31_57.png")

# h_min, h_max, s_min, s_max, v_min, v_max = 84, 127, 126, 255, 73, 255
# h_min, h_max, s_min, s_max, v_min, v_max = 84, 127, 126, 255, 102, 255
h_min, h_max, s_min, s_max, v_min, v_max = 100, 130, 150, 255, 166, 255
check_area_radius = 480
k_size = 5
bottle_sizes = [300, 200, 20]  # [ожидаемый внешний радиус, внутренний радиус, допуск]
center_offsets = [-100, 75]

tolerance = 10
min_defect_depth = 15
min_defect_len = 10
start_time = time.time()
h, w = src_img.shape[:2]

# --- 1. Центр и ROI ---
center_x = np.clip(w // 2 + center_offsets[0], 0, w)
center_y = np.clip(h // 2 + center_offsets[1], 0, h)

main_mask = np.zeros((h, w), dtype=np.uint8)
cv2.circle(main_mask, (center_x, center_y), check_area_radius, 255, -1)
src_cropped = cv2.bitwise_and(src_img, src_img, mask=main_mask)
src_cropped = src_cropped[
    (center_y - check_area_radius):(center_y + check_area_radius),
    (center_x - check_area_radius):(center_x + check_area_radius)
]

# --- 2. Цветовая маска ---
src_hsv = cv2.cvtColor(src_cropped, cv2.COLOR_BGR2HSV)
mask_blue = cv2.inRange(src_hsv, np.array([h_min, s_min, v_min]), np.array([h_max, s_max, v_max]))

# --- 3. Морфология для сглаживания ---
kernel_open = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k_size, k_size))
kernel_close = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15))  # больше для заполнения

mask_blue = cv2.morphologyEx(mask_blue, cv2.MORPH_OPEN, kernel_open)   # убрать шум
mask_blue = cv2.morphologyEx(mask_blue, cv2.MORPH_CLOSE, kernel_close) # заполнить дыры

# --- 4. Найти крупнейший контур по площади (не по bbox!) ---
contours, _ = cv2.findContours(mask_blue, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

if not contours:
    print("Контур не найден!")
    final_mask = np.zeros_like(mask_blue)
else:
    # Сортируем по ПЛОЩАДИ контура (а не по bbox area)
    contours = sorted(contours, key=cv2.contourArea, reverse=True)
    
    # Фильтр по радиусу (через minEnclosingCircle)
    main_contour = None
    for cnt in contours:
        _, radius = cv2.minEnclosingCircle(cnt)
        if bottle_sizes[0] - bottle_sizes[2] <= radius <= bottle_sizes[0] + bottle_sizes[2]:
            main_contour = cnt
            break
    
    if main_contour is None:
        main_contour = contours[0]  # fallback: самый большой

#     # --- 5. Создаём маску из контура ---
#     final_mask = np.zeros(src_cropped.shape[:2], dtype=np.uint8)
#     cv2.drawContours(final_mask, [main_contour], -1, 255, thickness=cv2.FILLED)

#     # --- 6. Дополнительная очистка маски ---
#     final_mask = cv2.morphologyEx(final_mask, cv2.MORPH_CLOSE, kernel_close)
#     final_mask = cv2.morphologyEx(final_mask, cv2.MORPH_OPEN, kernel_open)

# # --- 7. Применяем маску ---
# masked = cv2.bitwise_and(src_cropped, src_cropped, mask=final_mask)

# M = cv2.moments(main_contour)
# if M['m00'] == 0:
#     raise ValueError("No center")
# cx = int(M['m10'] / M["m00"])
# cy = int(M['m01'] / M['m00'])
# center = np.array([cx,cy])

# points = main_contour[:,0, :].astype(np.float32)
# N = len(points)

# vectors = points - center
# distances = np.sqrt(np.sum(vectors**2, axis=1))
# nominal_r = np.median(distances)
# deviations = distances - nominal_r
# labels = np.zeros(N, dtype=np.uint8)
# labels[np.abs(deviations) > tolerance] = 1
# labels[deviations < -min_defect_depth] = 1

# defects_info = []
# in_defect = False
# start_idx = -1

# # Удваиваем массив для обработки кругового контура (замкнутого)
# extended_labels = np.concatenate([labels, labels])
# extended_points = np.concatenate([points, points], axis=0)

# for i in range(N):
#     if extended_labels[i] == 1 and not in_defect:
#         in_defect = True
#         start_idx = i
#     elif extended_labels[i] == 0 and in_defect:
#         in_defect = False
#         end_idx = i - 1
#         if end_idx - start_idx + 1 >= min_defect_len:
#             defects_info.append({
#                 'start_idx': start_idx % N,
#                 'end_idx': end_idx % N,
#                 'points': extended_points[start_idx:end_idx+1]
#             })

# # Обработка случая, когда дефект переходит через "нуль"
# if in_defect:
#     end_idx = N + (N - 1)  # до конца удвоенного массива
#     if end_idx - start_idx + 1 >= min_defect_len:
#         segment_points = extended_points[start_idx:end_idx+1]
#         # Разделим на две части, если нужно
#         defects_info.append({
#             'start_idx': start_idx % N,
#             'end_idx': (end_idx) % N,
#             'points': segment_points
#         })

# 8. Визуализация
# result_img = np.zeros((src_cropped[0], src_cropped[1], 3), dtype=np.uint8)
contour_clean = remove_positive_outliers(main_contour)
(center_x, center_y), rad = cv2.minEnclosingCircle(contour_clean)
center = (int(center_x), int(center_y))
rad = int(rad)
points = contour_clean[:,0,:].astype(np.float64)
distances = np.sqrt((points[:,0] - center[0])**2 + (points[:, 1] - center[1])**2)

R_outer = bottle_sizes[0]
tolerance = bottle_sizes[2]

valid_mask = (R_outer - tolerance + 10 <= distances) & (distances <= R_outer + tolerance + 10)
filtered_points = points[valid_mask]

if len(filtered_points) < 3:
    # Если мало точек — используем все точки, близкие к radius из minEnclosingCircle
    valid_mask = np.abs(distances - radius) <= tolerance
    filtered_points = points[valid_mask]

# print(f"filtered points: {filtered_points}")

# lines = []
# print(f"points: {points}")
# # for point in points:
# #     print(f"point: {point}")
# points_amount = len(points)
# for i in range(points_amount):
#     lines.append([points[i],[points[points_amount - 1 -i]]])
# print(f"lines: {lines}")
cx,cy,ransac_radius = fit_circle_robust(filtered_points, inlier_threshold=8, max_iterations=5)
# cx,cy,nominal_radius = fit_circle_robust_with_prior(
#     points,
#     R_outer=bottle_sizes[0],
#     tolerance=bottle_sizes[2],
#     max_iterations=5
# )

# cx,cy,nominal_radius = fit_circle_robust_filtered(
#     points,
#     R_outer=bottle_sizes[0],
#     tolerance=bottle_sizes[2],
#     max_iterations=10,
#     inlier_threshold=bottle_sizes[2]
# )


ransac_center = (int(cx),int(cy))
ransac_radius = int(ransac_radius)

end_time = time.time()

# --- Визуализация ---
src_show = src_cropped.copy()
if 'main_contour' in locals():
    cv2.drawContours(src_show, [main_contour], -1, (0, 0, 255), 2)
    cv2.circle(src_show, ransac_center, ransac_radius, (100,255,100), 2)
    cv2.circle(src_show, center, rad, (255,255,255), 2)
    for point in filtered_points:
        x, y = int(point[0]), int(point[1])
        cv2.circle(src_show, (x, y), radius=3, color=(0, 255, 0), thickness=-1)  # зелёные точки
# Рисуем контур по точкам
# for i in range(N):
#     color = (0, 255, 0) if labels[i] == 0 else (0, 0, 255)  # зелёный / красный
#     pt = tuple(points[i].astype(int))
#     cv2.circle(src_show, pt, 2, color, -1)

# Рисуем идеальную окружность
# cv2.circle(src_show, (cx, cy), int(nominal_r), (255, 255, 255), 1)

cv2.imshow("src", src_show)
# cv2.imshow("masked", masked)
# cv2.imshow("mask", final_mask)
print(f"Elapsed time: {(end_time - start_time) * 1000:.2f} ms")
cv2.waitKey(0)
cv2.destroyAllWindows()