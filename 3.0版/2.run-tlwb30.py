#Turing Complete二进制成就脚本3.0版
#author:zzz
#time:20260806

import pyautogui
import tkinter as tk
from tkinter import Entry, Button, Label

# ---------- 窗口与坐标设置 ----------
win = pyautogui.getWindowsWithTitle('Turing Complete')[0]
win.activate()
win.maximize()

width, height = win.size
duration = 0

########具体位置数值使用test-pos.py文件测试后修改
START_POS =  (int(width * 0.50), int(height * 0.450))
OPT_Y = int(height * 0.82)
OPT_X_START = int(width * 0.26)
OPT_SPACING = int(width * 0.058)
OPT_POS = [(OPT_X_START + i * OPT_SPACING, OPT_Y) for i in range(8)]
SUBMIT_POS = (int(width * 0.50), int(height * 0.930))

# ---------- 自动点击开始 ----------
pyautogui.moveTo(START_POS, duration=duration)
pyautogui.click()

# ---------- GUI ----------
def process_input():
    num_str = entry.get()
    if num_str == '':
        return
    num = int(num_str)
    bin_str = format(num, '08b')
    for i, bit in enumerate(bin_str):
        if bit == '1':
            pyautogui.moveTo(OPT_POS[i], duration=duration)
            pyautogui.click()
    # 点击提交
    pyautogui.moveTo(SUBMIT_POS, duration=duration)
    pyautogui.click()
    # 清空输入框
    entry.delete(0, tk.END)
    # 强制焦点回到输入框（延迟 150ms，确保游戏处理完点击）
    root.after(150, lambda: entry.focus_force())

root = tk.Tk()
root.title("数字输入 (Turing Complete)")
root.attributes('-topmost', True)
root.geometry("300x120")

Label(root, text="请输入数字（0~255）：").pack(pady=5)
entry = Entry(root)
entry.pack(pady=5)
entry.bind('<Return>', lambda e: process_input())
Button(root, text="提交", command=process_input).pack(pady=5)

# 初始聚焦
entry.focus_force()

root.mainloop()