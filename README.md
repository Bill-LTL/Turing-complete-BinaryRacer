# 图灵完备-二进制速算家

#### 介绍
B站视频：https://www.bilibili.com/video/BV1yZ421m7xp
成功视频：https://www.bilibili.com/video/BV13u4m1A7Fr

感谢 小渊xyz、_cocca、bili_83052421245、惕疑、太阳真的菜等几位B站大佬！

#### 使用说明

1. 所有文件全部下载
2. 看视频

# 2026.08.11更新3.1版
详见B站图文

## 上游来源与本次移植

本项目基于 [上游 Turing-Complete 项目](https://gitee.com/z1z2z3123/Turing-Complete) 修改。上游 README 中列出的项目说明、视频链接及致谢属于原项目内容，本次移植继续保留。项目许可证为仓库中的木兰宽松许可证第 2 版（Mulan PSL v2）；再分发时请一并保留许可证及原有版权、商标、专利和免责声明信息。

本分支的 Arch Linux / KDE Wayland 移植由 Copilot AI assistant 协助实现。移植内容和验证情况见 [MIGRATION-CHANGES.md](MIGRATION-CHANGES.md)。这项移植说明不表示原项目或其原作者由本次贡献者创作或拥有。

## Arch Linux / KDE Plasma Wayland

`run.py` 使用 `tc_platform` 提供的 KWin 視窗資訊、xdg-desktop-portal 截圖/輸入及 OpenCV 圖片辨識相容層。它不使用 PyGetWindow、MSS、X11 輸入注入或 journal 日誌解析。

### 安裝

```bash
sudo pacman -S python python-dbus python-gobject pipewire xdg-desktop-portal xdg-desktop-portal-kde tesseract tesseract-data-eng
python -m venv --system-site-packages .venv
.venv/bin/pip install -r requirements.txt
```

PipeWire 的 GStreamer `pipewiresrc` 外掛需能由 `gst-inspect-1.0 pipewiresrc` 找到。使用系統 Python 綁定的虛擬環境必須加 `--system-site-packages`，讓 Python 可匯入 Arch 的 `dbus-python`、PyGObject 和 GStreamer 綁定。

### 執行

```bash
# 如遊戲不在預設名稱/標題下，可設定完整路徑或標題：
# export TURING_COMPLETE_EXECUTABLE='/path/to/Turing Complete.x86_64'
# export TURING_COMPLETE_TITLE='Turing Complete'
.venv/bin/python run.py
```

執行前請先啟動原生 Linux 遊戲，並停在「二進制速算」主畫面或該遊戲題目畫面；程式會依畫面偵測開始鍵、八個位元開關、題目數字與提交鍵，不會操作 Steam 主選單或自動選關。若無法唯一辨識控制項，程式會停止而不繼續點擊。

執行流程會操作遊戲並提交答案；請只在你希望程式自動答題時啟動。若遇到關卡總結/繼續視窗，目前需手動處理後再重跑。

遊戲需以原生 Linux 版本執行。範例截圖 API：

```python
from tc_platform import capture_window, get_window

window = get_window()
frame = capture_window()  # OpenCV BGR numpy.ndarray
```

### Wayland 授權與限制

- KWin 腳本由程式啟動時載入一次，透過 D-Bus 回報 PID、標題、視窗/客戶區幾何、全螢幕狀態、螢幕尺寸和游標位置；視窗新增、移除、移動及尺寸改變會更新狀態。
- 截圖和輸入皆透過 KDE xdg-desktop-portal 及 PipeWire，使用彼此獨立的 ScreenCast 視窗串流與 RemoteDesktop 輸入工作階段。首次使用需在 KDE 分享對話框選取 **Turing Complete 視窗**並授權鍵盤/滑鼠；滑鼠以 Portal 相對位移介面移動，不會要求授權全螢幕串流或使用未授權注入。
- ScreenCast 與 RemoteDesktop 分別要求永久授權，並將兩個 Portal restore token 以使用者限定權限保存在 state 目錄；若 KDE 拒絕持久授權、撤銷權限或視窗來源失效，Portal 會再次詢問。此環境的 ScreenCast v6 / RemoteDesktop v2 支援 restore token；較舊的 Portal 版本可能每次執行都需要授權。
- 遊戲關閉、重開或視窗來源中斷時，舊 PipeWire 串流會結束；再次擷取會重建工作階段，必要時由 Portal 重新要求選取視窗。系統安全政策要求時仍需使用者確認。
- `run.py` 會在辨識/輸入前檢查遊戲 PID 與客戶區幾何；執行中若視窗移動、縮放或遊戲重新啟動，會停止並要求重跑，避免使用過期按鈕座標。
- 專案座標使用 KWin 的桌面邏輯座標；圖像辨識區域以桌面座標傳入，結果位置及滑鼠位置亦回傳/使用桌面座標。視窗串流的像素與邏輯尺寸不同時，轉換會依串流尺寸及 KWin 視窗幾何處理。
- 數字 OCR 使用本機 Tesseract（`eng` 模型與數字白名單）；截圖不會傳到百度或其他外部服務。

### 技術介面

- [KWin Scripting API](https://develop.kde.org/docs/plasma/kwin/api/)
- [xdg-desktop-portal ScreenCast](https://flatpak.github.io/xdg-desktop-portal/docs/doc-org.freedesktop.portal.ScreenCast.html)
- [xdg-desktop-portal RemoteDesktop](https://flatpak.github.io/xdg-desktop-portal/docs/doc-org.freedesktop.portal.RemoteDesktop.html)

### 回復

本移植在獨立 Git worktree 進行。若要回復程式碼，先檢查 `git status --short`，再於此 worktree 還原 `run.py` 和 `README.md`，並移除本次新增的 `requirements.txt`、`tc_platform/` 及 `tests/`；不要對原始專案目錄執行清除或強制重設。執行後建立的 Portal 權限可在 KDE 系統設定的應用程式權限/螢幕分享設定中撤銷；本程式儲存的 restore token 位於 `$XDG_STATE_HOME/turing-complete-wayland/portal.json`（預設 `~/.local/state/...`）。