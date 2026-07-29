from bottle_processor import DefectDetector
import cv2, os, time, sys
import numpy as np

src_img = cv2.imread("defect_search_test/10_03_2025_15_43_08.png")
# src_img = cv2.imread("defect_search_test/10_03_2025_15_43_27.png")
# src_img = cv2.imread("defect_search_test/10_03_2025_17_04_05.png")
# src_img = cv2.imread("defect_search_test/10_03_2025_23_07_17.png")
# src_img = cv2.imread("defect_search_test/10_03_2025_23_08_12.png")
# src_img = cv2.imread("defect_search_test/10_03_2025_23_08_20.png")
# src_img = cv2.imread("defect_search_test/10_04_2025_01_09_04.png")
# src_img = cv2.imread("defect_search_test/10_04_2025_01_10_30.png")
# src_img = cv2.imread("defect_search_test/10_04_2025_02_29_21.png")
# src_img = cv2.imread("defect_search_test/10_04_2025_02_40_33.png")
# src_img = cv2.imread("defect_search_test/10_04_2025_08_46_35.png")
# src_img = cv2.imread("defect_search_test/10_04_2025_09_31_57.png")
# src_img = cv2.imread("defect_search_test/10_03_2025_15_43_08.png")
# src_img = cv2.imread("defect_search_test/10_08_2025_17_20_30.png")
# h_min, h_max, s_min, s_max, v_min, v_max = 84, 127, 126, 255, 73, 255
# h_min, h_max, s_min, s_max, v_min, v_max = 84, 127, 126, 255, 102, 255
# h_min, h_max, s_min, s_max, v_min, v_max = 100, 130, 150, 255, 166, 255
# h_min, h_max, s_min, s_max, v_min, v_max = 78, 127, 126, 255, 117, 255
# h_min, h_max, s_min, s_max, v_min, v_max = 84, 127, 180, 255, 125, 255
# h_min, h_max, s_min, s_max, v_min, v_max = 84, 130, 150, 245, 86, 255
# h_min, h_max, s_min, s_max, v_min, v_max = 84, 130, 150, 255, 183, 255
h_min, h_max, s_min, s_max, v_min, v_max = 109, 124, 192, 255, 90, 135
detector = DefectDetector()
detector.h_range = [h_min, h_max]
detector.s_range = [s_min, s_max]
detector.v_range = [v_min, v_max]

detector.string_min_defect_area = 500
detector.underpress_min_defect_area = 200
detector.underpress_zones_sizes[0] = 265
# detector.underpress_zones_sizes[1] = 255
detector.dirt_min_defect_area = 80
detector.bottle_sizes[1] = 250
detector.thresholds[0] = 150

start_time = time.time()

# roi = detector.crop2ROI(src_img)
# mask = detector.create_hsv_mask(roi)
# bottle = detector.crop2bottle(roi, mask)
# all_defects = detector.find_defects(return_all=True)

all_defects = detector.analyze(src_img)

end_time = time.time()

vis_img = detector.visualize_defects(all_defects, vis_type=False)

for defect_type, defects in all_defects.items():
    print(f"\n{defect_type.upper()}:")
    for i, d in enumerate(defects):
        status = "CRITICAL" if d["is_critical"] else "minor"
        print(f"  [{i}] Area: {d['area']:.1f} → {status}")


# src_gr = cv2.cvtColor(src_img, cv2.COLOR_BGR2GRAY)
# clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8,8))
# cv2.imshow("src gray", src_gr)
cv2.imshow("src", src_img)
# cv2.imshow("roi", roi)
# cv2.imshow("mask", mask)
# cv2.imshow("cropped", bottle)
cv2.imshow("defects", vis_img)
print(f"\nElapsed time {(end_time-start_time)*1000:.2f} ms")
while True:
    key = cv2.waitKey(0)
    if key == ord('q'):
        break
cv2.destroyAllWindows()
