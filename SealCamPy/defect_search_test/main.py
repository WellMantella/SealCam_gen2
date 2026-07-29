import cv2
import time
import numpy as np

h_min, h_max, s_min, s_max, v_min, v_max = 84, 127, 126, 255, 73, 255
# h_min, h_max, s_min, s_max, v_min, v_max = 84, 127, 126, 255, 102, 255
# h_min, h_max, s_min, s_max, v_min, v_max = 100, 130, 150, 255, 9, 255
k_size = 5
check_area_radius = 480
bottle_sizes = [300, 255, 20]  # [outer_radius, inner_radius, tolerance]
center_offsets = [-100, 75]

src_img = cv2.imread("defect_search_test/10_03_2025_15_43_08.png")
# src_img = cv2.imread("defect_search_test/10_03_2025_15_43_27.png")
# src_img = cv2.imread("defect_search_test/10_03_2025_15_43_44.png")
# src_img = cv2.imread("defect_search_test/10_03_2025_23_08_12.png")
# src_img = cv2.imread("defect_search_test/10_03_2025_23_08_20.png")
# src_img = cv2.imread("defect_search_test/10_04_2025_02_40_33.png")

start_time = time.time()
h, w = src_img.shape[:2]

# Центр области интереса
cx = np.clip(w // 2 + center_offsets[0], 0, w)
cy = np.clip(h // 2 + center_offsets[1], 0, h)

# Маска круга и обрезка
main_mask = np.zeros((h, w), dtype=np.uint8)
cv2.circle(main_mask, (cx, cy), check_area_radius, 255, -1)
src_cropped = cv2.bitwise_and(src_img, src_img, mask=main_mask)
src_cropped = src_cropped[cy - check_area_radius:cy + check_area_radius,
                          cx - check_area_radius:cx + check_area_radius]

# Поиск синего объекта
hsv = cv2.cvtColor(src_cropped, cv2.COLOR_BGR2HSV)
mask_blue = cv2.inRange(hsv, (h_min, s_min, v_min), (h_max, s_max, v_max))
kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k_size, k_size))
mask_blue = cv2.morphologyEx(mask_blue, cv2.MORPH_OPEN, kernel)

# Поиск крупного контура (бутылки)
contours, _ = cv2.findContours(mask_blue, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
bottle_out_cnt = None

for cnt in contours:
    _, radius = cv2.minEnclosingCircle(cnt)
    if bottle_sizes[0] - bottle_sizes[2] <= radius <= bottle_sizes[0] + bottle_sizes[2]:
        bottle_out_cnt = cnt
        break

if bottle_out_cnt is None and contours:
    # fallback: самый большой контур
    bottle_out_cnt = max(contours, key=cv2.contourArea)

if bottle_out_cnt is None:
    raise ValueError("No valid contour found!")

cv2.drawContours(src_cropped, [bottle_out_cnt], -1, (255, 255, 255), 2)

# Анализ выпуклых дефектов
hull = cv2.convexHull(bottle_out_cnt, returnPoints=False)
defects = cv2.convexityDefects(bottle_out_cnt, hull)

# Разделение на defect / success точки
n = len(bottle_out_cnt)
is_defect = np.zeros(n, dtype=bool)

if defects is not None:
    for i in range(defects.shape[0]):
        s, e, f, d = defects[i, 0]
        depth = d / 256.0
        if depth >= 2.0:
            is_defect[s] = is_defect[e] = is_defect[f] = True

defect_cnt = bottle_out_cnt[is_defect]
success_cnt = bottle_out_cnt[~is_defect]

# Построение кольцевой маски по success-контур
if len(success_cnt) >= 3:
    (x, y), radius = cv2.minEnclosingCircle(success_cnt)
    center = (int(x), int(y))
    radius = int(radius)
    
    # Создание кольца: внешний радиус = radius, внутренний = bottle_sizes[1]
    h_crop, w_crop = src_cropped.shape[:2]
    ring_mask = np.zeros((h_crop, w_crop), dtype=np.uint8)
    cv2.circle(ring_mask, center, radius, 255, -1)
    cv2.circle(ring_mask, center, bottle_sizes[1], 0, -1)
    
    # Обрезка по bounding box круга
    y1, y2 = max(0, center[1] - radius), min(h_crop, center[1] + radius)
    x1, x2 = max(0, center[0] - radius), min(w_crop, center[0] + radius)
    cropped = src_cropped[y1:y2, x1:x2]
    final_mask = ring_mask[y1:y2, x1:x2]
    cropped = cv2.bitwise_and(cropped, cropped, mask=final_mask)
else:
    cropped = src_cropped  # fallback

end_time = time.time()
print(f"Elapsed time: {(end_time - start_time) * 1000:.2f} ms")

cv2.imshow("src", src_cropped)
cv2.imshow("crop", cropped)
cv2.waitKey(0)
cv2.destroyAllWindows()