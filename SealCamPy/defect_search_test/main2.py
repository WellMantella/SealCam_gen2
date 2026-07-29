import time, cv2, sys
import numpy as np

image = cv2.imread("defect_search_test/10_03_2025_15_43_08.png")
# image = cv2.imread("defect_search_test/10_03_2025_15_43_27.png")
# image = cv2.imread("defect_search_test/10_03_2025_15_43_44.png")
# image = cv2.imread("defect_search_test/10_03_2025_23_08_12.png")
# image = cv2.imread("defect_search_test/10_03_2025_23_08_20.png")
# image = cv2.imread("defect_search_test/10_04_2025_02_40_33.png")
if image is None:
    print(f"❌ Ошибка: изображение не найдено по пути")
    sys.exit(1)

print(f"✅ Изображение загружено. Размер: {image.shape}")

height, width = image.shape[:2]

def main():
    # Проверка графического дисплея
    try:
        cv2.namedWindow('Test', cv2.WINDOW_NORMAL)
        cv2.imshow('Test', np.zeros((100, 100), dtype=np.uint8))
        cv2.waitKey(1)
        cv2.destroyWindow('Test')
        print("✅ Графический дисплей доступен")
    except Exception as e:
        print(f"❌ Ошибка графического дисплея: {e}")
        print("❗ Попробуйте запустить с переменной окружения: DISPLAY=:0")
        sys.exit(1)

    # Создаем окна
    cv2.namedWindow('Original with Mask', cv2.WINDOW_NORMAL)
    cv2.namedWindow('Circle Mask', cv2.WINDOW_NORMAL)
    cv2.namedWindow('Cropped Image', cv2.WINDOW_NORMAL)
    cv2.namedWindow('CLAHE', cv2.WINDOW_NORMAL)
    cv2.namedWindow('Threshold', cv2.WINDOW_NORMAL)
    cv2.namedWindow('Result', cv2.WINDOW_NORMAL)
    cv2.namedWindow('Settings', cv2.WINDOW_NORMAL)

    # Инициализация параметров
    clip_limit = 2.0
    tile_size = 8
    min_area = 5000
    max_area = 30000
    circularity = 70
    bright_threshold = 240
    cx = width // 2
    cy = height // 2
    radius = min(width, height) // 3
    blockSize = 11  # Для адаптивного порога (должно быть нечетным)
    C = 2           # Корректирующая константа

    def update(*args):
        try:
            # Получаем значения из слайдеров
            clip_limit_val = cv2.getTrackbarPos('clipLimit', 'Settings') / 10.0
            tile_size_val = max(2, cv2.getTrackbarPos('tileSize', 'Settings'))
            min_area_val = max(0, cv2.getTrackbarPos('minArea', 'Settings'))
            max_area_val = max(min_area_val, cv2.getTrackbarPos('maxArea', 'Settings'))
            circularity_val = max(0, min(100, cv2.getTrackbarPos('circularity', 'Settings'))) / 100.0
            bright_threshold_val = max(0, min(255, cv2.getTrackbarPos('brightThreshold', 'Settings')))
            cx_val = cv2.getTrackbarPos('cx', 'Settings')
            cy_val = cv2.getTrackbarPos('cy', 'Settings')
            radius_val = max(1, cv2.getTrackbarPos('radius', 'Settings'))
            blockSize_val = cv2.getTrackbarPos('blockSize', 'Settings')
            if blockSize_val % 2 == 0:
                blockSize_val += 1
            C_val = cv2.getTrackbarPos('C', 'Settings')
            
            # Создаем круговую маску
            mask = np.zeros((height, width), dtype=np.uint8)
            cv2.circle(mask, (cx_val, cy_val), radius_val, 255, -1)
            
            # Найти boundingRect для маски
            contours_mask, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            if contours_mask:
                x, y, w, h = cv2.boundingRect(contours_mask[0])
            else:
                x, y, w, h = 0, 0, 0, 0
            
            # Обрезаем изображение по маске
            image_cropped = image[y:y+h, x:x+w] if w > 0 and h > 0 else np.zeros((1, 1, 3), dtype=np.uint8)
            blue_cropped = image_cropped[:, :, 0] if w > 0 and h > 0 else np.zeros((1, 1), dtype=np.uint8)
            
            # Начало измерения времени обработки
            start_time = time.time()
            
            # Обработка обрезанного изображения
            result_img = image_cropped.copy()
            cx_median, cy_median = None, None
            processing_time = 0.0
            
            if blue_cropped.size > 0:
                # CLAHE
                clahe = cv2.createCLAHE(clipLimit=clip_limit_val, tileGridSize=(tile_size_val, tile_size_val))
                blue_clahe = clahe.apply(blue_cropped)
                
                # Адаптивный порог вместо Otsu
                thresh = cv2.adaptiveThreshold(
                    blue_clahe,
                    255,
                    cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                    cv2.THRESH_BINARY,
                    blockSize_val,
                    C_val
                )
                
                # Маска ярких источников
                bright_mask = cv2.threshold(blue_clahe, bright_threshold_val, 255, cv2.THRESH_BINARY)[1]
                thresh = cv2.bitwise_and(thresh, cv2.bitwise_not(bright_mask))
                
                # Морфологические операции
                kernel_open = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
                kernel_close = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15))
                thresh = cv2.morphologyEx(thresh, cv2.MORPH_OPEN, kernel_open)
                thresh = cv2.morphologyEx(thresh, cv2.MORPH_CLOSE, kernel_close)
                
                # Поиск контуров
                contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
                found_contour = None
                for cnt in contours:
                    area = cv2.contourArea(cnt)
                    if min_area_val <= area <= max_area_val:
                        perimeter = cv2.arcLength(cnt, True)
                        circularity_check = 4 * np.pi * area / (perimeter * perimeter) if perimeter > 0 else 0
                        if circularity_check >= circularity_val:
                            found_contour = cnt
                            break
                
                # Расчет центра с помощью медианы
                if found_contour is not None:
                    points = found_contour.reshape(-1, 2)
                    cx_median = np.median(points[:, 0])
                    cy_median = np.median(points[:, 1])
                    cv2.circle(result_img, (int(cx_median), int(cy_median)), 5, (0, 0, 255), -1)
                    cv2.drawContours(result_img, [found_contour], -1, (0, 255, 0), 2)
                
                # Заканчиваем измерение времени
                processing_time = (time.time() - start_time) * 1000
                
                # Вывод информации
                if cx_median is not None:
                    print(f"Обработка: {processing_time:.2f} мс | Центр: ({cx_median:.1f}, {cy_median:.1f})")
                else:
                    print(f"Обработка: {processing_time:.2f} мс | Контур не найден")
            else:
                processing_time = (time.time() - start_time) * 1000
                print(f"Обработка: {processing_time:.2f} мс | Обрезанное изображение пустое")
            
            # Создаем новую копию для отображения круга
            image_with_mask = image.copy()
            cv2.circle(image_with_mask, (cx_val, cy_val), radius_val, (0, 255, 0), 2)
            cv2.imshow('Original with Mask', image_with_mask)
            
            # Отображаем остальные окна
            cv2.imshow('Circle Mask', mask)
            cv2.imshow('Cropped Image', image_cropped)
            cv2.imshow('CLAHE', blue_clahe)
            cv2.imshow('Threshold', thresh)
            cv2.imshow('Result', result_img)
            
        except Exception as e:
            print(f"⚠️ Ошибка обработки: {str(e)}")
    
    # Создаем слайдеры
    cv2.createTrackbar('clipLimit', 'Settings', int(clip_limit * 10), 20, update)
    cv2.createTrackbar('tileSize', 'Settings', tile_size, 16, update)
    cv2.createTrackbar('minArea', 'Settings', min_area, 50000, update)
    cv2.createTrackbar('maxArea', 'Settings', max_area, 50000, update)
    cv2.createTrackbar('circularity', 'Settings', circularity, 100, update)
    cv2.createTrackbar('brightThreshold', 'Settings', bright_threshold, 255, update)
    cv2.createTrackbar('cx', 'Settings', cx, width, update)
    cv2.createTrackbar('cy', 'Settings', cy, height, update)
    cv2.createTrackbar('radius', 'Settings', radius, min(width, height)//2, update)
    cv2.createTrackbar('blockSize', 'Settings', blockSize, 31, update)  # Нечетное число 3-31
    cv2.createTrackbar('C', 'Settings', C, 10, update)  # Корректирующая константа 0-10
    
    # Первичная обработка
    update()
    
    # Ожидание закрытия окон
    print("\n❗ Нажмите ESC или 'q' для выхода")
    while True:
        key = cv2.waitKey(1)
        if key == 27 or key == ord('q'):  # ESC или q
            break
    
    cv2.destroyAllWindows()
    print("✅ Программа завершена корректно")

if __name__ == "__main__":
    main()