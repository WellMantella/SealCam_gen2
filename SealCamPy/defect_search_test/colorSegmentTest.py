import cv2, time, os, math
import numpy as np
import matplotlib.pyplot as plt

# Глобальные переменные для хранения значений слайдеров
h_min, h_max, s_min, s_max, v_min, v_max = 100, 130, 150, 255, 0, 255
kernel_size, iterations, morph_operation = 3, 1, 2
color_mode = 1  # 1 = цвет, 0 = монохром (серый)
update_histogram = False

def update_histograms(hsv_image):
    global update_histogram
    if not update_histogram:
        return

    plt.clf()
    h_hist = cv2.calcHist([hsv_image], [0], None, [180], [0, 180])
    s_hist = cv2.calcHist([hsv_image], [1], None, [256], [0, 256])
    v_hist = cv2.calcHist([hsv_image], [2], None, [256], [0, 256])

    h_hist = h_hist / h_hist.max() if h_hist.max() > 0 else h_hist
    s_hist = s_hist / s_hist.max() if s_hist.max() > 0 else s_hist
    v_hist = v_hist / v_hist.max() if v_hist.max() > 0 else v_hist

    plt.subplot(3, 1, 1)
    plt.plot(h_hist, color='r')
    plt.title('Hue (H) Histogram')
    plt.xlim([0, 180])

    plt.subplot(3, 1, 2)
    plt.plot(s_hist, color='g')
    plt.title('Saturation (S) Histogram')
    plt.xlim([0, 256])

    plt.subplot(3, 1, 3)
    plt.plot(v_hist, color='b')
    plt.title('Value (V) Histogram')
    plt.xlim([0, 256])

    plt.tight_layout()
    plt.draw()
    plt.pause(0.001)
    update_histogram = False

def nothing(x):
    pass

def create_trackbars():
    cv2.namedWindow('Controls')
    cv2.createTrackbar('H_min', 'Controls', h_min, 179, nothing)
    cv2.createTrackbar('H_max', 'Controls', h_max, 179, nothing)
    cv2.createTrackbar('S_min', 'Controls', s_min, 255, nothing)
    cv2.createTrackbar('S_max', 'Controls', s_max, 255, nothing)
    cv2.createTrackbar('V_min', 'Controls', v_min, 255, nothing)
    cv2.createTrackbar('V_max', 'Controls', v_max, 255, nothing)
    cv2.createTrackbar('Kernel Size', 'Controls', kernel_size, 20, nothing)
    cv2.createTrackbar('Iterations', 'Controls', iterations, 10, nothing)
    cv2.createTrackbar('Morph Operation', 'Controls', morph_operation, 4, nothing)
    cv2.createTrackbar('Color Mode', 'Controls', color_mode, 1, nothing)  # 0=gray, 1=color

def get_trackbar_values():
    h_min = cv2.getTrackbarPos('H_min', 'Controls')
    h_max = cv2.getTrackbarPos('H_max', 'Controls')
    s_min = cv2.getTrackbarPos('S_min', 'Controls')
    s_max = cv2.getTrackbarPos('S_max', 'Controls')
    v_min = cv2.getTrackbarPos('V_min', 'Controls')
    v_max = cv2.getTrackbarPos('V_max', 'Controls')
    kernel_size = cv2.getTrackbarPos('Kernel Size', 'Controls')
    iterations = cv2.getTrackbarPos('Iterations', 'Controls')
    morph_operation = cv2.getTrackbarPos('Morph Operation', 'Controls')
    color_mode = cv2.getTrackbarPos('Color Mode', 'Controls')
    return (h_min, h_max, s_min, s_max, v_min, v_max, 
            kernel_size, iterations, morph_operation, color_mode)

def apply_morphology(mask, kernel_size, iterations, operation):
    if kernel_size <= 0:
        kernel_size = 1
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (kernel_size, kernel_size))
    operations = {
        0: cv2.MORPH_ERODE,
        1: cv2.MORPH_DILATE,
        2: cv2.MORPH_OPEN,
        3: cv2.MORPH_CLOSE,
        4: cv2.MORPH_GRADIENT
    }
    if operation in operations:
        return cv2.morphologyEx(mask, operations[operation], kernel, iterations=iterations)
    return mask

def main():
    global h_min, h_max, s_min, s_max, v_min, v_max, kernel_size, iterations, morph_operation, color_mode, update_histogram

    thresholds = [70, 0, 0]
    check_area_radius = 480
    center_offsets = [-100, 75]
    # src_img = cv2.imread("defect_search_test/10_03_2025_15_43_08.png")
    # src_img = cv2.imread("defect_search_test/10_03_2025_15_43_27.png")
    # src_img = cv2.imread("defect_search_test/10_03_2025_17_04_05.png")
    # src_img = cv2.imread("defect_search_test/10_03_2025_21_33_16.png")
    src_img = cv2.imread("defect_search_test/10_03_2025_23_08_12.png")
    # src_img = cv2.imread("defect_search_test/10_03_2025_23_08_20.png")
    # src_img = cv2.imread("defect_search_test/10_04_2025_01_09_04.png")
    # src_img = cv2.imread("defect_search_test/10_04_2025_01_10_30.png")
    # src_img = cv2.imread("defect_search_test/10_04_2025_02_29_21.png")
    # src_img = cv2.imread("defect_search_test/10_04_2025_02_40_33.png")
    # src_img = cv2.imread("defect_search_test/10_04_2025_08_46_35.png")
    # src_img = cv2.imread("defect_search_test/10_04_2025_09_31_57.png")
    # src_img = cv2.imread("defect_search_test/10_08_2025_17_20_30.png")
    # src_img = cv2.imread("defect_search_test/10_04_2025_08_46_35.png")
    # src_img = cv2.imread("defect_search_test/10_04_2025_01_09_04.png")

    if src_img is None:
        print("Ошибка: не удалось загрузить изображение!")
        return

    start_time = time.time()
    b, g, r = cv2.split(src_img)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    b = clahe.apply(b)
    src_img = cv2.merge((b, g, r))
    h, w = src_img.shape[:2]
    center_x = np.clip(w // 2 + center_offsets[0], 0, w)
    center_y = np.clip(h // 2 + center_offsets[1], 0, h)

    main_mask = np.zeros((h, w), dtype=np.uint8)
    cv2.circle(main_mask, (center_x, center_y), check_area_radius, 255, -1)
    src_cropped = cv2.bitwise_and(src_img, src_img, mask=main_mask)
    src_cropped = src_cropped[
        (center_y - check_area_radius):(center_y + check_area_radius),
        (center_x - check_area_radius):(center_x + check_area_radius)
    ]
    
    src_hsv = cv2.cvtColor(src_cropped, cv2.COLOR_BGR2HSV)

    # Инициализация matplotlib
    plt.ion()
    plt.figure(figsize=(8, 6))
    plt.show()

    create_trackbars()
    print("Управление:")
    print("H_min/H_max - диапазон оттенка (0-179)")
    print("S_min/S_max - диапазон насыщенности (0-255)")
    print("V_min/V_max - диапазон яркости (0-255)")
    print("Color Mode: 0=серый (низкая S), 1=цвет (синий)")
    print("Kernel Size - размер ядра морфологии (1-20)")
    print("Iterations - количество итераций морфологии (0-10)")
    print("Morph Operation - тип операции: 0-эрозия, 1-дилатация, 2-открытие, 3-закрытие, 4-градиент")
    print("Нажмите 'q' для выхода, 's' для сохранения параметров, 'h' для гистограмм")

    while True:
        (h_min, h_max, s_min, s_max, v_min, v_max,
         kernel_size, iterations, morph_operation, color_mode) = get_trackbar_values()

        if color_mode == 1:
            # Цветной режим: синий диапазон
            lower = np.array([h_min, s_min, v_min])
            upper = np.array([h_max, s_max, v_max])
        else:
            # Монохромный режим: серые тона = низкая насыщенность
            # Используем s_max как порог "серости": чем меньше s_max, тем ближе к серому
            lower = np.array([0, 0, v_min])
            upper = np.array([179, s_max, v_max])  # ✅ правильно: S <= s_max

        mask = cv2.inRange(src_hsv, lower, upper)
        mask = apply_morphology(mask, kernel_size, iterations, morph_operation)

        # Отображение
                # Отображение: цветное или серое в зависимости от режима
        if color_mode == 0:
            # Показываем оттенки серого
            gray_display = cv2.cvtColor(src_cropped, cv2.COLOR_BGR2GRAY)
            display_img = cv2.cvtColor(gray_display, cv2.COLOR_GRAY2BGR)  # обратно в BGR для совместимости
        else:
            display_img = src_cropped.copy()

        mode_text = "GRAY" if color_mode == 0 else "COLOR"
        info_text = [
            f"Mode: {mode_text}",
            f"H: [{h_min}-{h_max}]",
            f"S: [{s_min}-{s_max}]",
            f"V: [{v_min}-{v_max}]",
            f"Kernel: {kernel_size}, Iter: {iterations}, Op: {morph_operation}"
        ]
        for i, text in enumerate(info_text):
            cv2.putText(display_img, text, (10, 30 + i * 30),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)

        cv2.imshow("Source", display_img)
        cv2.imshow("Mask", mask)
        mask_colored = cv2.cvtColor(mask, cv2.COLOR_GRAY2BGR)
        result = cv2.addWeighted(display_img, 0.7, mask_colored, 0.3, 0)
        cv2.imshow("Mask Overlay", result)

        update_histograms(src_hsv)

        key = cv2.waitKey(1) & 0xFF
        if key == ord('q'):
            break
        elif key == ord('s'):
            params = {
                'h_min': h_min, 'h_max': h_max,
                's_min': s_min, 's_max': s_max,
                'v_min': v_min, 'v_max': v_max,
                'kernel_size': kernel_size,
                'iterations': iterations,
                'morph_operation': morph_operation,
                'color_mode': color_mode
            }
            print("Текущие параметры:")
            for k, v in params.items():
                print(f"{k}: {v}")
            cv2.imwrite("current_mask.png", mask)
            print("Маска сохранена как 'current_mask.png'")
        elif key == ord('h'):
            update_histogram = True

    end_time = time.time()
    print(f"Elapsed time: {(end_time - start_time) * 1000:.2f} ms")
    cv2.destroyAllWindows()
    plt.close('all')

if __name__ == "__main__":
    main()