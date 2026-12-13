import cv2
import numpy as np


def find_switch_states(image):
    if not isinstance(image, np.ndarray) or image.ndim != 3 or image.shape[2] != 3:
        raise TypeError("Switch detection requires a three-channel BGR image.")

    height, width = image.shape[:2]
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    red = cv2.inRange(hsv, np.array((0, 100, 80)), np.array((12, 255, 255)))
    red |= cv2.inRange(hsv, np.array((168, 100, 80)), np.array((179, 255, 255)))
    green = cv2.inRange(hsv, np.array((35, 100, 80)), np.array((90, 255, 255)))
    red[: round(height * 0.55)] = 0
    green[: round(height * 0.55)] = 0
    mask = cv2.bitwise_or(red, green)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))

    candidates = []
    for contour in cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]:
        x, y, box_width, box_height = cv2.boundingRect(contour)
        aspect = box_width / box_height
        if (
            0.025 * width <= box_width <= 0.07 * width
            and 0.04 * height <= box_height <= 0.12 * height
            and 0.75 <= aspect <= 1.25
            and cv2.contourArea(contour) >= box_width * box_height * 0.35
        ):
            red_area = cv2.countNonZero(red[y : y + box_height, x : x + box_width])
            green_area = cv2.countNonZero(green[y : y + box_height, x : x + box_width])
            candidates.append(
                (x + box_width // 2, y + box_height // 2, green_area > red_area)
            )

    candidates.sort()
    if len(candidates) != 8:
        raise LookupError(
            f"Expected 8 visible bit switches; found {len(candidates)}."
        )

    gaps = np.diff([center[0] for center in candidates])
    median_gap = float(np.median(gaps))
    if median_gap <= 0 or np.max(np.abs(gaps - median_gap)) > max(6, median_gap * 0.12):
        raise LookupError("The visible bit switches are not evenly spaced.")
    return tuple(candidates)


def find_switch_centers(image):
    return tuple(switch[:2] for switch in find_switch_states(image))


def find_start_button_center(image):
    if not isinstance(image, np.ndarray) or image.ndim != 3 or image.shape[2] != 3:
        raise TypeError("Start-button detection requires a three-channel BGR image.")

    height, width = image.shape[:2]
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    orange = cv2.inRange(hsv, np.array((8, 100, 100)), np.array((30, 255, 255)))
    x_start, x_end = round(width * 0.25), round(width * 0.75)
    y_start, y_end = round(height * 0.15), round(height * 0.75)
    search = orange[y_start:y_end, x_start:x_end]
    search = cv2.morphologyEx(search, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))

    candidates = []
    for contour in cv2.findContours(
        search, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
    )[0]:
        x, y, box_width, box_height = cv2.boundingRect(contour)
        aspect = box_width / box_height
        if (
            0.02 * width <= box_width <= 0.15 * width
            and 0.025 * height <= box_height <= 0.1 * height
            and 0.8 <= aspect <= 2.0
            and cv2.contourArea(contour) >= width * height * 0.0002
            and cv2.contourArea(contour) / (box_width * box_height) >= 0.7
        ):
            candidates.append(
                (x_start + x + box_width // 2, y_start + y + box_height // 2)
            )

    if len(candidates) != 1:
        raise LookupError(
            f"Expected one orange start button near the screen center; "
            f"found {len(candidates)}."
        )
    return candidates[0]


def find_question_number_box(image):
    if not isinstance(image, np.ndarray) or image.ndim != 3 or image.shape[2] != 3:
        raise TypeError("Question-number detection requires a three-channel BGR image.")

    height, width = image.shape[:2]
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    orange = cv2.inRange(hsv, np.array((8, 100, 100)), np.array((30, 255, 255)))
    x_start, x_end = round(width * 0.3), round(width * 0.7)
    y_start, y_end = round(height * 0.25), round(height * 0.65)
    search = orange[y_start:y_end, x_start:x_end]
    contours = cv2.findContours(search, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]
    digits = []
    for contour in contours:
        x, y, box_width, box_height = cv2.boundingRect(contour)
        if (
            0.012 * width <= box_width <= 0.08 * width
            and 0.025 * height <= box_height <= 0.08 * height
            and cv2.contourArea(contour) >= 20
            and cv2.contourArea(contour) / (box_width * box_height) < 0.85
        ):
            digits.append((x + x_start, y + y_start, box_width, box_height))

    if not digits:
        raise LookupError("No orange question number was detected.")
    digits.sort()
    lines = []
    for digit in digits:
        if lines and abs(digit[1] - lines[-1][-1][1]) <= max(
            digit[3], lines[-1][-1][3]
        ) // 2:
            lines[-1].append(digit)
        else:
            lines.append([digit])
    digit_line = max(lines, key=lambda line: sum(item[2] * item[3] for item in line))
    digit_line.sort()
    if len(digit_line) > 3:
        raise LookupError("The orange question number contains too many digits.")

    first_x = min(item[0] for item in digit_line)
    first_y = min(item[1] for item in digit_line)
    last_x = max(item[0] + item[2] for item in digit_line)
    last_y = max(item[1] + item[3] for item in digit_line)
    margin = max(3, round(height * 0.005))
    return (
        max(0, first_x - margin),
        max(0, first_y - margin),
        min(width, last_x + margin),
        min(height, last_y + margin),
    )


def find_submit_button_center(image):
    if not isinstance(image, np.ndarray) or image.ndim != 3 or image.shape[2] != 3:
        raise TypeError("Submit-button detection requires a three-channel BGR image.")

    height, width = image.shape[:2]
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    orange = cv2.inRange(hsv, np.array((8, 100, 100)), np.array((30, 255, 255)))
    x_start, x_end = round(width * 0.25), round(width * 0.75)
    y_start = round(height * 0.75)
    search = orange[y_start:, x_start:x_end]
    search = cv2.morphologyEx(search, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))

    candidates = []
    for contour in cv2.findContours(
        search, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
    )[0]:
        x, y, box_width, box_height = cv2.boundingRect(contour)
        area = cv2.contourArea(contour)
        if (
            0.02 * width <= box_width <= 0.15 * width
            and 0.025 * height <= box_height <= 0.1 * height
            and 0.8 <= box_width / box_height <= 2.0
            and area >= width * height * 0.0005
            and area / (box_width * box_height) >= 0.7
        ):
            candidates.append(
                (x_start + x + box_width // 2, y_start + y + box_height // 2)
            )

    if len(candidates) != 1:
        raise LookupError(
            f"Expected one orange submit button near the bottom center; "
            f"found {len(candidates)}."
        )
    return candidates[0]
