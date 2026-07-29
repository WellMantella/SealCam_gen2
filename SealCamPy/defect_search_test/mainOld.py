import cv2, time, os, math
import numpy as np

# def calc_angle(contour):

# h_min, h_max, s_min, s_max, v_min, v_max = 84, 127, 126, 255, 73, 255
# h_min, h_max, s_min, s_max, v_min, v_max = 84, 127, 126, 255, 102, 255
h_min, h_max, s_min, s_max, v_min, v_max = 100, 130, 150, 255, 9, 255
k_size = 5
thresholds = [70, 0, 0]
check_area_radius = 480
bottle_sizes = [300, 200, 20]
center_offsets = [-100, 75]
# src_img = cv2.imread("defect_search_test/10_03_2025_15_43_08.png")
# src_img = cv2.imread("defect_search_test/10_03_2025_15_43_27.png")
# src_img = cv2.imread("defect_search_test/10_03_2025_15_43_44.png")
# src_img = cv2.imread("defect_search_test/10_03_2025_23_08_12.png")
# src_img = cv2.imread("defect_search_test/10_03_2025_23_08_20.png")
src_img = cv2.imread("defect_search_test/10_04_2025_02_40_33.png")


start_time = time.time()
h, w = src_img.shape[:2]
center_x = max(w//2 + center_offsets[0], 0)
center_x = min(w, center_x)

center_y = max(h//2 + center_offsets[1], 0)
center_y = min(h, center_y)

main_mask = np.zeros((h,w), dtype=np.uint8)
cv2.circle(main_mask, (center_x, center_y), check_area_radius, 255, -1)
src_cropped = cv2.bitwise_and(src_img, src_img, mask=main_mask)
src_cropped = src_cropped[(center_y - check_area_radius):(center_y + check_area_radius),
                            (center_x - check_area_radius):(center_x + check_area_radius)]
src_b, src_g, src_r = cv2.split(src_cropped)

src_hsv = cv2.cvtColor(src_cropped, cv2.COLOR_BGR2HSV)

lower_blue = np.array([h_min, s_min, v_min])
upper_blue = np.array([h_max, s_max, v_max])

mask_blue = cv2.inRange(src_hsv, lower_blue, upper_blue)

kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k_size, k_size))

mask_blue = cv2.morphologyEx(mask_blue, cv2.MORPH_OPEN, kernel, iterations=1)

contours, _ = cv2.findContours(mask_blue, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)

contours_filtered = []

for contour in contours:
    x,y,w,h = cv2.boundingRect(contour)
    area = w * h
    # print(f"area: {area}")
    if area > 50000:
        contours_filtered.append([contour, area])

contours_filtered = sorted(contours_filtered, key=lambda x: x[1], reverse=True)
contours_filtered = [item[0] for item in contours_filtered]

bottle_out_cnt = None

for cnt in contours_filtered:
    p,r = cv2.minEnclosingCircle(cnt)
    # print(f"radius {r}")
    if r <= bottle_sizes[0] + bottle_sizes[2] and r >= bottle_sizes[0] - bottle_sizes[2]:

        bottle_out_cnt = cnt

if bottle_out_cnt is None:
    bottle_out_cnt = contours_filtered[1:]

cv2.drawContours(src_cropped, [bottle_out_cnt], -1, (255,255,255), 2)

hull = cv2.convexHull(bottle_out_cnt, returnPoints=False)
defects = cv2.convexityDefects(bottle_out_cnt, hull)

# success_points = []
# defect_points = []

n = len(bottle_out_cnt)
is_defect = np.zeros(n, dtype=bool)

for i in range(defects.shape[0]):
    s, e, f, d = defects[i, 0]
    actual_d = d / 256.0
    start = tuple(bottle_out_cnt[s][0])
    end = tuple(bottle_out_cnt[e][0])
    far = tuple(bottle_out_cnt[f][0])
    # print(f"depth {i} : {actual_d}")
    if actual_d >= 2.0:
        # cv2.line(src_cropped, start, end, (0,0,255), 2)
        is_defect[s] = True
        is_defect[e] = True
        is_defect[f] = True
    # else:
        # cv2.line(src_cropped, start, end, (0,255,0), 2)

defect_cnt = bottle_out_cnt[is_defect].reshape(-1,1,2)
success_cnt = bottle_out_cnt[~is_defect].reshape(-1,1,2)

(x,y), radius = cv2.minEnclosingCircle(success_cnt)
center = (int(x), int(y))
radius = int(radius)
h,w = src_cropped.shape[:2]
final_mask = np.zeros((h,w), dtype=np.uint8)
cv2.circle(final_mask, center, radius, (255,255,255), -1)
cv2.circle(final_mask, center, bottle_sizes[1], (0,0,0), -1)
cropped = src_cropped[center[1] - radius: center[1] + radius,
                      center[0] - radius: center[0] + radius]
final_mask = final_mask[center[1] - radius: center[1] + radius,
                      center[0] - radius: center[0] + radius]
cropped = cv2.bitwise_and(cropped, cropped, mask=final_mask)
# print(f"circle: {center}, {radius}")



end_time = time.time()
print(f"Elapsed time: {(end_time-start_time)*1000:.2f} ms")
# cv2.imshow("blue", mask_blue)
cv2.imshow("src", src_cropped)
cv2.imshow("crop", cropped)
cv2.waitKey(0)
cv2.destroyAllWindows()