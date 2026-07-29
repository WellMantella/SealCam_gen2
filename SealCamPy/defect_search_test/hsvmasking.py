import cv2, time, os, math
import numpy as np

# src_img = cv2.imread("defect_search_test/10_03_2025_15_43_08.png")
# src_img = cv2.imread("defect_search_test/10_03_2025_15_43_27.png")
# src_img = cv2.imread("defect_search_test/10_03_2025_17_04_05.png")
# src_img = cv2.imread("defect_search_test/10_03_2025_21_33_16.png")
# src_img = cv2.imread("defect_search_test/10_03_2025_23_08_12.png")
# src_img = cv2.imread("defect_search_test/10_03_2025_23_08_20.png")
# src_img = cv2.imread("defect_search_test/10_04_2025_01_09_04.png")
# src_img = cv2.imread("defect_search_test/10_04_2025_01_10_30.png")
# src_img = cv2.imread("defect_search_test/10_04_2025_02_29_21.png")
# src_img = cv2.imread("defect_search_test/10_04_2025_02_40_33.png")

def nothing(x):
    pass

def create_trackbars():
    """Создает окно со слайдерами для настройки параметров"""
    cv2.namedWindow('Controls')
    
    # HSV диапазон
    cv2.createTrackbar('H_min', 'Controls', 100, 179, nothing)
    cv2.createTrackbar('H_max', 'Controls', 130, 179, nothing)
    cv2.createTrackbar('S_min', 'Controls', 150, 255, nothing)
    cv2.createTrackbar('S_max', 'Controls', 255, 255, nothing)
    cv2.createTrackbar('V_min', 'Controls', 0, 255, nothing)
    cv2.createTrackbar('V_max', 'Controls', 255, 255, nothing)
    
    # Дополнительные параметры
    cv2.createTrackbar('CLAHE Clip', 'Controls', 2, 10, nothing)
    cv2.createTrackbar('Blur Size', 'Controls', 5, 15, nothing)
    cv2.createTrackbar('Min Area', 'Controls', 5000, 50000, nothing)
    cv2.createTrackbar('Circularity (%)', 'Controls', 70, 100, nothing)
    cv2.createTrackbar('Radius', 'Controls', 480, 1000, nothing)
    # Исправление: теперь Offset X и Y могут быть отрицательными
    cv2.createTrackbar('Offset X', 'Controls', 0, 200, nothing)
    cv2.createTrackbar('Offset X Neg', 'Controls', 0, 200, nothing)
    cv2.createTrackbar('Offset Y', 'Controls', 0, 200, nothing)
    cv2.createTrackbar('Offset Y Neg', 'Controls', 0, 200, nothing)
    cv2.createTrackbar('Bright Threshold', 'Controls', 240, 255, nothing)

def get_trackbar_values():
    """Получает текущие значения со слайдеров"""
    h_min = cv2.getTrackbarPos('H_min', 'Controls')
    h_max = cv2.getTrackbarPos('H_max', 'Controls')
    s_min = cv2.getTrackbarPos('S_min', 'Controls')
    s_max = cv2.getTrackbarPos('S_max', 'Controls')
    v_min = cv2.getTrackbarPos('V_min', 'Controls')
    v_max = cv2.getTrackbarPos('V_max', 'Controls')
    
    clip_limit = cv2.getTrackbarPos('CLAHE Clip', 'Controls') / 10.0
    blur_size = cv2.getTrackbarPos('Blur Size', 'Controls')
    if blur_size % 2 == 0:
        blur_size += 1
    
    min_area = cv2.getTrackbarPos('Min Area', 'Controls')
    circularity = cv2.getTrackbarPos('Circularity (%)', 'Controls') / 100.0
    check_area_radius = cv2.getTrackbarPos('Radius', 'Controls')
    # Исправление: вычисляем отрицательные смещения
    offset_x = cv2.getTrackbarPos('Offset X', 'Controls') - cv2.getTrackbarPos('Offset X Neg', 'Controls')
    offset_y = cv2.getTrackbarPos('Offset Y', 'Controls') - cv2.getTrackbarPos('Offset Y Neg', 'Controls')
    bright_threshold = cv2.getTrackbarPos('Bright Threshold', 'Controls')
    
    return (h_min, h_max, s_min, s_max, v_min, v_max, 
            clip_limit, blur_size, min_area, circularity,
            check_area_radius, offset_x, offset_y, bright_threshold)

def main():
    # Загрузка изображения
    # src_img = cv2.imread("defect_search_test/10_03_2025_15_43_08.png")
    # src_img = cv2.imread("defect_search_test/10_03_2025_15_43_27.png")
    # src_img = cv2.imread("defect_search_test/10_03_2025_17_04_05.png")
    # src_img = cv2.imread("defect_search_test/10_03_2025_21_33_16.png")
    # src_img = cv2.imread("defect_search_test/10_03_2025_23_08_12.png")
    # src_img = cv2.imread("defect_search_test/10_03_2025_23_08_20.png")
    # src_img = cv2.imread("defect_search_test/10_04_2025_01_09_04.png")
    # src_img = cv2.imread("defect_search_test/10_04_2025_01_10_30.png")
    # src_img = cv2.imread("defect_search_test/10_04_2025_02_29_21.png")
    src_img = cv2.imread("defect_search_test/10_04_2025_02_40_33.png")
    src_img = cv2.imread("defect_search_test/10_04_2025_08_46_35.png")
    if src_img is None:
        print("Ошибка: не удалось загрузить изображение!")
        return

    # Создаем окно с слайдерами
    create_trackbars()

    print("Управление:")
    print("HSV диапазон: H, S, V")
    print("CLAHE Clip: улучшение контраста (0.1-1.0)")
    print("Blur Size: размытие перед HSV (нечетное число)")
    print("Min Area: минимальная площадь контура")
    print("Circularity: минимальная круглость контура (0-100%)")
    print("Radius: радиус круговой маски ROI")
    print("Offset X: положительное смещение по X (0-200)")
    print("Offset X Neg: отрицательное смещение по X (0-200)")
    print("Offset Y: положительное смещение по Y (0-200)")
    print("Offset Y Neg: отрицательное смещение по Y (0-200)")
    print("Bright Threshold: порог для ярких источников")
    print("Нажмите 'q' для выхода, 's' для сохранения параметров")

    while True:
        # Получаем текущие значения со слайдеров
        (h_min, h_max, s_min, s_max, v_min, v_max, 
         clip_limit, blur_size, min_area, circularity,
         check_area_radius, offset_x, offset_y, bright_threshold) = get_trackbar_values()
        
        start_time = time.time()
        
        h, w = src_img.shape[:2]
        center_x = w//2 + offset_x
        center_y = h//2 + offset_y
        
        # Создаем круговую маску для ROI
        main_mask = np.zeros((h,w), dtype=np.uint8)
        cv2.circle(main_mask, (center_x, center_y), check_area_radius, 255, -1)
        src_cropped = cv2.bitwise_and(src_img, src_img, mask=main_mask)
        # Обрезаем по маске
        src_cropped = src_cropped[(center_y - check_area_radius):(center_y + check_area_radius),
                                (center_x - check_area_radius):(center_x + check_area_radius)]
        
        # Применяем CLAHE для улучшения контраста
        b, g, r = cv2.split(src_cropped)
        clahe = cv2.createCLAHE(clipLimit=clip_limit, tileGridSize=(8,8))
        b = clahe.apply(b)
        src_cropped_clahe = cv2.merge((b, g, r))
        
        # Размытие Гаусса перед HSV
        blurred = cv2.GaussianBlur(src_cropped_clahe, (blur_size, blur_size), 0)
        src_hsv = cv2.cvtColor(blurred, cv2.COLOR_BGR2HSV)
        
        # Создаем HSV-маску
        lower_blue = np.array([h_min, s_min, v_min])
        upper_blue = np.array([h_max, s_max, v_max])
        mask_blue = cv2.inRange(src_hsv, lower_blue, upper_blue)
        
        # Убираем яркие источники света
        gray = cv2.cvtColor(src_cropped_clahe, cv2.COLOR_BGR2GRAY)
        bright_mask = cv2.threshold(gray, bright_threshold, 255, cv2.THRESH_BINARY)[1]
        mask_blue = cv2.bitwise_and(mask_blue, cv2.bitwise_not(bright_mask))
        
        # Морфологические операции для очистки маски
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
        mask_blue = cv2.morphologyEx(mask_blue, cv2.MORPH_OPEN, kernel)
        mask_blue = cv2.morphologyEx(mask_blue, cv2.MORPH_CLOSE, kernel)
        
        # Поиск контуров и фильтрация по площади и круглости
        contours, _ = cv2.findContours(mask_blue, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        found_contour = None
        for cnt in contours:
            area = cv2.contourArea(cnt)
            if area < min_area:
                continue
            perimeter = cv2.arcLength(cnt, True)
            circularity_check = 4 * np.pi * area / (perimeter * perimeter) if perimeter > 0 else 0
            if circularity_check >= circularity:
                found_contour = cnt
                break
        
        # Расчет центра через медиану точек контура
        cx_median, cy_median = None, None
        if found_contour is not None:
            points = found_contour.reshape(-1, 2)
            cx_median = np.median(points[:, 0])
            cy_median = np.median(points[:, 1])
        
        # Отображаем результаты
        display_img = src_cropped_clahe.copy()
        if found_contour is not None:
            cv2.drawContours(display_img, [found_contour], -1, (0, 255, 0), 2)
            cv2.circle(display_img, (int(cx_median), int(cy_median)), 5, (0, 0, 255), -1)
        
        # Создаем маску для отображения
        mask_colored = cv2.cvtColor(mask_blue, cv2.COLOR_GRAY2BGR)
        result = cv2.addWeighted(display_img, 0.7, mask_colored, 0.3, 0)
        
        # Отображаем информацию на изображении
        info_text = [
            f"H: [{h_min}-{h_max}]",
            f"S: [{s_min}-{s_max}]",
            f"V: [{v_min}-{v_max}]",
            f"CLAHE: {clip_limit:.1f}",
            f"Blur: {blur_size}",
            f"Area: {min_area}",
            f"Circ: {circularity*100:.1f}%",
            f"Center: ({cx_median:.1f}, {cy_median:.1f})" if cx_median is not None else "Center: Not found",
            f"Radius: {check_area_radius}, Offset: ({offset_x}, {offset_y})",
            f"Bright: {bright_threshold}"
        ]
        
        for i, text in enumerate(info_text):
            cv2.putText(display_img, text, (10, 30 + i*30), 
                       cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
        
        # Показываем результаты
        cv2.imshow("Source", src_cropped)
        cv2.imshow("CLAHE", src_cropped_clahe)
        cv2.imshow("HSV Mask", mask_blue)
        cv2.imshow("Result", display_img)
        cv2.imshow("Mask Overlay", result)
        
        # Обработка клавиш
        key = cv2.waitKey(1) & 0xFF
        if key == ord('q'):
            break
        elif key == ord('s'):
            # Сохраняем текущие параметры
            params = {
                'h_min': h_min, 'h_max': h_max,
                's_min': s_min, 's_max': s_max,
                'v_min': v_min, 'v_max': v_max,
                'clip_limit': clip_limit,
                'blur_size': blur_size,
                'min_area': min_area,
                'circularity': circularity,
                'check_area_radius': check_area_radius,
                'offset_x': offset_x,
                'offset_y': offset_y,
                'bright_threshold': bright_threshold
            }
            print("Текущие параметры:")
            for key, value in params.items():
                print(f"{key}: {value}")
            
            # Сохраняем маску
            cv2.imwrite("current_mask.png", mask_blue)
            print("Маска сохранена как 'current_mask.png'")
        
        # Вывод времени обработки
        end_time = time.time()
        print(f"Обработка: {(end_time-start_time)*1000:.2f} мс")
    
    cv2.destroyAllWindows()

if __name__ == "__main__":
    main()