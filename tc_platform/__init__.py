from .wayland import get_window


def __getattr__(name):
    if name == "pyautogui":
        from .compat import pyautogui

        return pyautogui
    if name == "capture_window":
        from .portal import capture_window

        return capture_window
    if name in {
        "find_question_number_box",
        "find_start_button_center",
        "find_submit_button_center",
        "find_switch_centers",
        "find_switch_states",
    }:
        from . import vision

        return getattr(vision, name)
    raise AttributeError(name)


__all__ = ["capture_window", "get_window", "pyautogui"]
