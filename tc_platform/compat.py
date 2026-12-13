import time
from collections import namedtuple

import cv2
import numpy as np
from PIL import Image

from .portal import get_session
from .wayland import get_provider


Box = namedtuple("Box", "left top width height")


class _PyAutoGUICompat:
    def getWindowsWithTitle(self, title):
        provider = get_provider()
        window = provider.get_window(title)
        return [_WindowCompat(window)] if window is not None else []

    def locateOnScreen(self, image, confidence=0.999, region=None, grayscale=False):
        template = cv2.imread(str(image), cv2.IMREAD_UNCHANGED)
        if template is None:
            raise FileNotFoundError(f"Unable to load image template: {image}")
        if template.ndim == 3 and template.shape[2] == 4:
            template = cv2.cvtColor(template, cv2.COLOR_BGRA2BGR)

        frame = get_session().capture_frame()
        screen = frame.image
        scale_x = frame.logical_width / screen.shape[1]
        scale_y = frame.logical_height / screen.shape[0]
        left, top, right, bottom = 0, 0, screen.shape[1], screen.shape[0]
        if region is not None:
            rx, ry, rw, rh = map(int, region)
            left = max(0, round((rx - frame.origin_x) / scale_x))
            top = max(0, round((ry - frame.origin_y) / scale_y))
            right = min(screen.shape[1], round((rx + rw - frame.origin_x) / scale_x))
            bottom = min(screen.shape[0], round((ry + rh - frame.origin_y) / scale_y))
        if right <= left or bottom <= top:
            return None

        haystack = screen[top:bottom, left:right]
        needle = template
        if grayscale:
            if haystack.ndim == 3:
                haystack = cv2.cvtColor(haystack, cv2.COLOR_BGR2GRAY)
            if needle.ndim == 3:
                needle = cv2.cvtColor(needle, cv2.COLOR_BGR2GRAY)
        elif haystack.ndim == 2 and needle.ndim == 3:
            needle = cv2.cvtColor(needle, cv2.COLOR_BGR2GRAY)
        elif haystack.ndim == 3 and needle.ndim == 2:
            haystack = cv2.cvtColor(haystack, cv2.COLOR_BGR2GRAY)
        if needle.shape[0] > haystack.shape[0] or needle.shape[1] > haystack.shape[1]:
            return None

        scores = cv2.matchTemplate(haystack, needle, cv2.TM_CCOEFF_NORMED)
        _, max_score, _, max_location = cv2.minMaxLoc(scores)
        if max_score < confidence:
            return None
        return Box(
            round(frame.origin_x + (left + max_location[0]) * scale_x),
            round(frame.origin_y + (top + max_location[1]) * scale_y),
            round(template.shape[1] * scale_x),
            round(template.shape[0] * scale_y),
        )

    @staticmethod
    def center(box):
        if box is None:
            raise ValueError("Cannot calculate the center of a missing image match.")
        return box.left + box.width // 2, box.top + box.height // 2

    @staticmethod
    def screenshot():
        frame = get_session().capture_frame()
        screen = get_provider().screen
        canvas = np.zeros((screen.height, screen.width, 3), dtype=np.uint8)
        logical_image = cv2.resize(
            frame.image,
            (frame.logical_width, frame.logical_height),
            interpolation=cv2.INTER_AREA
            if frame.image.shape[1] > frame.logical_width
            else cv2.INTER_LINEAR,
        )
        x0 = max(0, frame.origin_x - screen.x)
        y0 = max(0, frame.origin_y - screen.y)
        x1 = min(screen.width, x0 + logical_image.shape[1])
        y1 = min(screen.height, y0 + logical_image.shape[0])
        if x1 > x0 and y1 > y0:
            canvas[y0:y1, x0:x1] = logical_image[: y1 - y0, : x1 - x0]
        return Image.fromarray(cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB))

    @staticmethod
    def moveTo(position, y=None, duration=0):
        x, target_y = (position, y) if y is not None else position
        session = get_session()
        start = session._pointer
        steps = max(1, round(float(duration) * 60))
        for step in range(1, steps + 1):
            ratio = step / steps
            session.move_to(
                start[0] + (float(x) - start[0]) * ratio,
                start[1] + (float(target_y) - start[1]) * ratio,
            )
            if duration > 0:
                time.sleep(duration / steps)

    @staticmethod
    def click(x=None, y=None, clicks=1, interval=0, button="left"):
        session = get_session()
        if x is not None:
            _PyAutoGUICompat.moveTo(x, y)
        for index in range(clicks):
            session.click(button)
            if index + 1 < clicks and interval > 0:
                time.sleep(interval)

    @staticmethod
    def keyDown(key):
        get_session().key_down(key)

    @staticmethod
    def keyUp(key):
        get_session().key_up(key)

    @staticmethod
    def press(key, presses=1, interval=0):
        session = get_session()
        for index in range(presses):
            session.key_down(key)
            session.key_up(key)
            if index + 1 < presses and interval > 0:
                time.sleep(interval)

    @staticmethod
    def typewrite(message, interval=0):
        session = get_session()
        text = str(message)
        for index, key in enumerate(text):
            session.key_down(key)
            session.key_up(key)
            if index + 1 < len(text) and interval > 0:
                time.sleep(interval)


class _WindowCompat:
    def __init__(self, window):
        self._window = window
        self.title = window.title
        self.left = window.x
        self.top = window.y
        self.width = window.width
        self.height = window.height
        self.size = window.size
        self.pid = window.pid


pyautogui = _PyAutoGUICompat()
