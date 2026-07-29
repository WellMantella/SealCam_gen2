import cv2, time, sys
import numpy as np

# src_img = cv2.imread("defect_search_test/10_03_2025_15_43_08.png")
# src_img = cv2.imread("defect_search_test/10_03_2025_15_43_27.png")
# src_img = cv2.imread("defect_search_test/10_03_2025_17_04_05.png")
# src_img = cv2.imread("defect_search_test/10_03_2025_23_07_17.png")
src_img = cv2.imread("defect_search_test/10_03_2025_23_08_12.png")
# src_img = cv2.imread("defect_search_test/10_03_2025_23_08_20.png")
# src_img = cv2.imread("defect_search_test/10_04_2025_01_09_04.png")
# src_img = cv2.imread("defect_search_test/10_04_2025_01_10_30.png")
# src_img = cv2.imread("defect_search_test/10_04_2025_02_29_21.png")
# src_img = cv2.imread("defect_search_test/10_04_2025_02_40_33.png")
# src_img = cv2.imread("defect_search_test/10_04_2025_08_46_35.png")
# src_img = cv2.imread("defect_search_test/10_04_2025_09_31_57.png")
# src_img = cv2.imread("defect_search_test/10_03_2025_15_43_08.png")
h_min, h_max, s_min, s_max, v_min, v_max = 84, 127, 126, 255, 73, 255
# h_min, h_max, s_min, s_max, v_min, v_max = 84, 127, 126, 255, 102, 255
# h_min, h_max, s_min, s_max, v_min, v_max = 100, 130, 150, 255, 166, 255
# h_min, h_max, s_min, s_max, v_min, v_max = 78, 127, 126, 255, 117, 255

check_area_radius = 480
k_size = 5
bottle_sizes = [300, 230, 20]  # [внешний радиус, внутренний радиус, допуск]
underpress_zones_sizes = [300, 265]  #outer zone, inner_zone
string_zones_sizes = [295, 265]  #outer zone, inner_zone
overpress_zones_sizes = [265, 255]  #outer zone, inner_zone
dirt_zones_sizes = [265, 250]  #outer zone, inner_zone
center_offsets = [-100, 75]
underpress_min_defect_area = 200
string_min_defect_area = 1000
overpress_min_defect_area = 6500
dirt_min_defect_area = 1000

start_time = time.time()
h, w = src_img.shape[:2]

thresholds = [75,140,85] #b g r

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

# --- 2. Цветовая маска и морфология ---
src_hsv = cv2.cvtColor(src_cropped, cv2.COLOR_BGR2HSV)
mask_blue = cv2.inRange(src_hsv, np.array([h_min, s_min, v_min]), np.array([h_max, s_max, v_max]))

kernel_open = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k_size, k_size))
kernel_close = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15))
mask_blue = cv2.morphologyEx(mask_blue, cv2.MORPH_OPEN, kernel_open)
mask_blue = cv2.morphologyEx(mask_blue, cv2.MORPH_CLOSE, kernel_close)

# --- 3. Поиск контура горлышка ---
contours, _ = cv2.findContours(mask_blue, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
main_contour = None

if contours:
    contours = sorted(contours, key=cv2.contourArea, reverse=True)
    for cnt in contours:
        _, radius = cv2.minEnclosingCircle(cnt)
        if bottle_sizes[0] - bottle_sizes[2] <= radius <= bottle_sizes[0] + bottle_sizes[2]:
            main_contour = cnt
            break
    if main_contour is None:
        main_contour = contours[0]

if main_contour is None:
    print("Контур не найден!")
    sys.exit()

# --- 4. Удаление положительных выбросов ---
def remove_positive_outliers(contour, outlier_threshold=1.5):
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

contour_clean = remove_positive_outliers(main_contour)

# --- 5. Фильтрация по внешнему радиусу ---
(center_x_mc, center_y_mc), rad_mc = cv2.minEnclosingCircle(contour_clean)
points = contour_clean[:, 0, :].astype(np.float64)
distances = np.sqrt((points[:, 0] - center_x_mc)**2 + (points[:, 1] - center_y_mc)**2)

R_outer = bottle_sizes[0]
tolerance = bottle_sizes[2]
valid_mask = (R_outer - tolerance <= distances) & (distances <= R_outer + tolerance)
filtered_points = points[valid_mask]

if len(filtered_points) < 3:
    valid_mask = np.abs(distances - rad_mc) <= tolerance
    filtered_points = points[valid_mask]

# --- 6. RANSAC-аппроксимация окружности ---
def fit_circle_robust(points, max_iterations=5, inlier_threshold=10):
    points = np.array(points, dtype=np.float64)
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

cx, cy, ransac_radius = fit_circle_robust(filtered_points, inlier_threshold=8, max_iterations=5)
# --- 7. Маскирование ---
mask = np.zeros((src_cropped.shape[0],src_cropped.shape[1]), dtype=np.uint8)
intcx = int(cx)
intcy = int(cy)
intransac_radius = int(ransac_radius)
cv2.circle(mask, (intcx,intcy), intransac_radius, 255, -1)
cv2.circle(mask, (intcx,intcy), bottle_sizes[1], 0, -1)
cropped_final = cv2.bitwise_and(src_cropped, src_cropped, mask = mask)

cropped_final = cropped_final[intcy-intransac_radius:intcy+intransac_radius,
                            intcx - intransac_radius: intcx + intransac_radius]

b, g, r = cv2.split(cropped_final)
# --- 8. Нить ---
if string_zones_sizes[0] > intransac_radius:
    string_outer = intransac_radius
else:
    string_outer = string_zones_sizes[0]

g_mask = np.zeros((g.shape[0], g.shape[1]), dtype=np.uint8)
gcx = g_mask.shape[1] // 2
gcy = g_mask.shape[0] // 2
cv2.circle(g_mask, (gcx,gcy), string_outer, 255, -1)
cv2.circle(g_mask, (gcx,gcy), string_zones_sizes[1], 0, -1)
g_masked = cv2.bitwise_and(g,g,mask = g_mask)
_, g_masked = cv2.threshold(g, thresholds[1], 255, cv2.THRESH_BINARY)

string_contours, _  = cv2.findContours(g_masked, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
string_contours_filtered = []

for cnt in string_contours:
    x,y,w,h = cv2.boundingRect(cnt)
    area = w * h
    if area > string_min_defect_area:
        string_contours_filtered.append([cnt, area])


# --- 9. Недопрессовка ---
if underpress_zones_sizes[0] > intransac_radius:
    underpress_outer = intransac_radius
else:
    underpress_outer = underpress_zones_sizes[0]

b_mask = np.zeros((b.shape[0], b.shape[1]), dtype=np.uint8)
bcx = b_mask.shape[1] // 2
bcy = b_mask.shape[0] // 2
cv2.circle(b_mask, (bcx,bcy), underpress_outer, 255, -1)
cv2.circle(b_mask, (bcx,bcy), underpress_zones_sizes[1], 0, -1)
_, b_thresh = cv2.threshold(b, thresholds[0], 255, cv2.THRESH_BINARY_INV)
b_masked = cv2.bitwise_and(b_thresh,b_thresh,mask = b_mask)

underpess_contours, _  = cv2.findContours(b_masked, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
underpess_contours_filtered = []
if underpess_contours is not None:
    for contour in underpess_contours:
        x,y,w,h = cv2.boundingRect(contour)
        area = w*h
        if area >= underpress_min_defect_area:
            underpess_contours_filtered.append([
                contour, area
            ])
underpess_contours_filtered = sorted(underpess_contours_filtered,
                                     key = lambda x: x[1],
                                     reverse=True)
# --- 10. Перепрессовка ---
if overpress_zones_sizes[0] > intransac_radius:
    overpress_outer = intransac_radius
else:
    overpress_outer = overpress_zones_sizes[0]

r_mask = np.zeros((r.shape[0], r.shape[1]), dtype=np.uint8)
rcx = r_mask.shape[1] // 2
rcy = r_mask.shape[0] // 2
cv2.circle(r_mask, (rcx,rcy), overpress_outer, 255, -1)
cv2.circle(r_mask, (rcx,rcy), overpress_zones_sizes[1], 0, -1)
r_masked = cv2.bitwise_and(r,r,mask = r_mask)
_, r_masked = cv2.threshold(r, thresholds[2], 255, cv2.THRESH_BINARY)

overpress_contours, _  = cv2.findContours(r_masked, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
overpress_contours_filtered = []

for cnt in overpress_contours:
    # x,y,w,h = cv2.boundingRect(cnt)
    # area = w * h
    area = cv2.contourArea(cnt)
    if area > overpress_min_defect_area:
        overpress_contours_filtered.append([cnt, area])

end_time = time.time()
# --- 12. Визуализация ---
vis_defects = cropped_final.copy()
if len(string_contours_filtered) > 0:
    def_cnt = 0
    for item in string_contours_filtered:
        cv2.drawContours(vis_defects, [item[0]], -1, (0,255,0),-1)
        print(f"String {def_cnt}: {item[1]}")
        def_cnt += 1
else:
    print("String not detected")
if len(underpess_contours_filtered) > 0:
    def_cnt = 0
    for item in underpess_contours_filtered:
        cv2.drawContours(vis_defects, [item[0]], -1, (255,255,255),-1)
        print(f"Unferpress {def_cnt}: {item[1]}")
        def_cnt += 1
else:
    print("Underpress not detected")
if len(overpress_contours_filtered) > 0:
    def_cnt = 0
    for item in overpress_contours_filtered:
        cv2.drawContours(vis_defects, [item[0]], -1, (0,0,255),-1)
        print(f"Overpress {def_cnt}: {item[1]}")
        def_cnt += 1
else:
    print("Overpress not detected")
# --- 13. Вывод ---
src_show = src_cropped.copy()
cv2.drawContours(src_show, [main_contour], -1, (0, 0, 255), 2)  # исходный контур — красный
cv2.circle(src_show, (int(cx), int(cy)), int(ransac_radius), (100, 255, 100), 2)  # RANSAC — светло-зелёный
cv2.circle(src_show, (int(center_x_mc), int(center_y_mc)), int(rad_mc), (255, 255, 255), 2)  # minEnclosing — белый

for point in filtered_points:
    x, y = int(point[0]), int(point[1])
    cv2.circle(src_show, (x, y), 3, (0, 255, 0), -1)  # отфильтрованные точки — зелёные

cv2.imshow("Analysis", src_show)
cv2.imshow("Cropped", cropped_final)
cv2.imshow("Threshold green masked", g_masked)
cv2.imshow("Threshold blue masked", b_masked)
cv2.imshow("Threshold red masked", r_masked)
cv2.imshow("Red", r)
# cv2.imshow("Green", g)
# cv2.imshow("Blue", b)
cv2.imshow("Defects", vis_defects)
print(f"Elapsed time: {(end_time - start_time) * 1000:.2f} ms")
while True:
    key = cv2.waitKey(0)
    if key == ord('q'):
        break
cv2.destroyAllWindows()