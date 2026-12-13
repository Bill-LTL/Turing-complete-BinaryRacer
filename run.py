import time

from PIL import Image

from tc_platform import capture_window, find_start_button_center, find_switch_states
from tc_platform import get_window, pyautogui
from tc_platform.ocr import recognize_number
from tc_platform.vision import find_question_number_box, find_submit_button_center


win = get_window()
window_identity = (
    win.pid,
    win.client_x,
    win.client_y,
    win.client_width,
    win.client_height,
)


def ensure_window_unchanged():
    current = get_window()
    current_identity = (
        current.pid,
        current.client_x,
        current.client_y,
        current.client_width,
        current.client_height,
    )
    if current_identity != window_identity:
        raise RuntimeError("遊戲視窗已移動、縮放或重新啟動；請重新啟動自動化程式。")


def desktop_position(frame, position):
    return (
        round(win.client_x + position[0] * win.client_width / frame.shape[1]),
        round(win.client_y + position[1] * win.client_height / frame.shape[0]),
    )


def click_frame_position(frame, position, duration=0):
    ensure_window_unchanged()
    pyautogui.moveTo(desktop_position(frame, position), duration=duration)
    pyautogui.click()


def read_question(frame):
    left, top, right, bottom = find_question_number_box(frame)
    number_image = Image.fromarray(frame[top:bottom, left:right, ::-1].copy())
    return recognize_number(number_image)


def capture_question():
    deadline = time.monotonic() + 2
    while True:
        ensure_window_unchanged()
        frame = capture_window()
        try:
            return frame, read_question(frame)
        except LookupError:
            if time.monotonic() >= deadline:
                raise
            time.sleep(0.1)


initial_frame = capture_window()
try:
    switch_states = find_switch_states(initial_frame)
    switch_centers = tuple(switch[:2] for switch in switch_states)
    try:
        start_center = find_start_button_center(initial_frame)
    except LookupError:
        find_question_number_box(initial_frame)
        start_center = None
except (TypeError, LookupError) as exc:
    raise RuntimeError(f"無法安全定位遊戲畫面或控制項：{exc}") from exc

if start_center is not None:
    click_frame_position(initial_frame, start_center, duration=0.1)
    time.sleep(0.25)

answers = []
while True:
    try:
        frame, number = capture_question()
        if len(answers) >= 1 and number == 0 and answers[-1] == 0:
            print("連續兩題為 0，遊戲回合結束。")
            break
        submit_center = find_submit_button_center(frame)
        current_switches = find_switch_states(frame)
    except (TypeError, LookupError) as exc:
        raise RuntimeError(f"無法安全辨識題目或提交按鈕：{exc}") from exc
    except (TimeoutError, ValueError, RuntimeError) as exc:
        raise RuntimeError(f"本機 Tesseract 數字辨識失敗：{exc}") from exc

    binary = format(number, "08b")
    print(f"題目 {number}，輸入 {binary}", flush=True)
    answers.append(number)
    for bit, (_, _, is_on), center in zip(binary, current_switches, switch_centers):
        if (bit == "1") != is_on:
            click_frame_position(frame, center, duration=0.03)
    click_frame_position(frame, submit_center, duration=0.03)
    time.sleep(0.4)
