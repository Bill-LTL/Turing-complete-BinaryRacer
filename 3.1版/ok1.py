#Turing Complete二进制成就脚本3.1版
#author:zzz
#time:20260811
import pyautogui
import tkinter as tk
from tkinter import Entry, Button, Label
import time

# ---------- 窗口激活 ----------
win = pyautogui.getWindowsWithTitle('Turing Complete')[0]
win.activate()

# ---------- 模拟按键函数 ----------
def simulate_game_input(num):
    """模拟输入数字到游戏并提交"""
    # 切换到游戏窗口
    win.activate()
    time.sleep(0.1)
    
    # 转换为8位二进制
    bin_str = format(num, '08b')
    
    # 构建输入字符串：数字键 + 空格
    keys = ''.join([str(i+1) for i, bit in enumerate(bin_str) if bit == '1'])
    input_string = keys + ' ' if keys else ' '
    
    # 模拟输入
    pyautogui.typewrite(input_string, interval=0.05)
    time.sleep(0.1)
    
    # 切换回输入窗口
    entry.focus_force()

# ---------- GUI输入处理 ----------
def process_input():
    """处理GUI输入"""
    num = int(entry.get())
    simulate_game_input(num)
    entry.delete(0, tk.END)

# ---------- 创建GUI ----------
root = tk.Tk()
root.title("Turing Complete 二进制输入")
root.attributes('-topmost', True)
root.geometry("300x150")

Label(root, text="使用右侧小键盘输入数字(0-255)后按回车，不能用上方数字键盘").pack(pady=10)
entry = Entry(root, font=("Arial", 12), width=15)
entry.pack(pady=10)
entry.bind('<Return>', lambda e: process_input())
Button(root, text="按回车或点击提交", command=process_input).pack(pady=5)

entry.focus_force()
root.mainloop()