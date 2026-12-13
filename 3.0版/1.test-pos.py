##具体位置数值测试：
# 1.“开始”停留2秒，自动点击
# 2.“提交”停留2秒
# 3.每个数字按键位置停留1秒，
# 定位第一个128-off的位置，后续为等差数列，间隔大了OPT_SPACING就改小点，



import time
import pyautogui
import tkinter as tk
from tkinter import Entry, Button, Label

# ---------- 窗口与坐标设置 ----------
# 获取游戏窗口（请确保窗口标题为 "Turing Complete"）
win = pyautogui.getWindowsWithTitle('Turing Complete')[0]
win.activate()                     # 激活窗口
win.maximize()                     # 最大化

width, height = win.size           # 窗口宽高
duration = 0                       # 点击延时（0 表示瞬间）

# 按钮坐标（基于窗口比例的相对位置，请根据实际界面微调）
START_POS =  (int(width * 0.50), int(height * 0.450))      # 开始按钮
OPT_Y = int(height * 0.82)                               # 数字开关的纵坐标（固定）
OPT_X_START = int(width * 0.26)                          # 第一个开关横坐标
OPT_SPACING = int(width * 0.058)                          # 相邻开关间距
OPT_POS = [(OPT_X_START + i * OPT_SPACING, OPT_Y) for i in range(8)]  # 8个开关位置（左→右，高→低位）
SUBMIT_POS = (int(width * 0.50), int(height * 0.930))     # 提交按钮


# ---------- 开始 ----------
pyautogui.moveTo(START_POS, duration=duration)
time.sleep(2)
pyautogui.click()

# ---------- 提交 ----------
pyautogui.moveTo(SUBMIT_POS , duration=duration)
time.sleep(2)

# ---------- 数字 ----------
for i in range(8):
    pyautogui.moveTo(OPT_POS[i], duration=duration)
    time.sleep(1)