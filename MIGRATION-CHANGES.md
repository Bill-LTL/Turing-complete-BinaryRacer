# Arch Linux / KDE Wayland 移植與執行說明

> 移植實作：Copilot AI assistant 協助完成
> 上游專案：https://gitee.com/z1z2z3123/Turing-Complete
> 狀態：本文件與移植程式碼位於獨立分支。
> 適用專案：Turing Complete「二進制速算」自動化程式。

## 上游來源與署名

本工作是基於上游 Turing-Complete 專案的移植修改，不是對原始專案或其內容的原創主張。上游 README 所列的說明、影片連結及致謝應與專案一併保留；原專案的作者及權利仍依上游資料與其授權為準。本次由 Copilot AI assistant 協助實作 Wayland 平台支援及本機 OCR。

上游倉庫附有木蘭寬鬆许可证第 2 版（Mulan PSL v2）。再分發時請保留 [LICENSE](LICENSE) 副本，並遵守其中關於保留軟體版權、商標、專利及免責聲明的要求。修改規模不會改變原始程式碼及其作者的權利歸屬。

## 給不熟悉 Python 的使用者：如何執行

這些命令都在一般終端機執行，不需要編輯 Python 程式碼。請先保持 Turing Complete 原生 Linux 版開啟，畫面在「二進制速算」主畫面或該遊戲題目內。

### 第一次設定

在終端機逐行貼上：

```bash
cd /mnt/disk/CODE/github/Turing-Complete.worktrees/turing-complete-arch-linux-kde-wayland-1-windows
sudo pacman -S python python-dbus python-gobject pipewire xdg-desktop-portal xdg-desktop-portal-kde tesseract tesseract-data-eng
python -m venv --system-site-packages .venv
.venv/bin/pip install -r requirements.txt
```

系統已安裝的套件 pacman 會略過。若 KDE 首次顯示螢幕分享或鍵鼠授權對話框，請選擇 **Turing Complete** 並允許分享/控制；授權由 KDE Portal 管理，程式不會繞過 Wayland 權限。

### 每次啟動

```bash
cd /mnt/disk/CODE/github/Turing-Complete.worktrees/turing-complete-arch-linux-kde-wayland-1-windows
.venv/bin/python -B -u run.py
```

按 `Ctrl+C` 可中止正在執行的程式。程式會移動游標、切換遊戲位元開關並按提交；請只在要自動答題時啟動。**不需要百度帳號、百度 Token 或網路 OCR**；數字影像只送交本機 Tesseract 處理。

若遊戲已在一個題目中，程式會直接辨識該題繼續；若在此小遊戲的開始畫面，程式會點擊偵測到的橘色「開始」鍵。程式不負責從 Steam 首頁選遊戲或自動進入「二進制速算」。

## 變更規模

- **修改 2 個既有檔案**：`run.py`、`README.md`。
- **新增 10 個檔案**：1 個依賴清單、7 個 `tc_platform/` 平台/辨識模組、2 個測試檔。
- 合計 **12 個專案檔案**；移植程式碼已提交為 `7801681`，本文件署名更新另行提交。
- Wayland 移植實作由 Copilot AI assistant 協助完成；上游原始程式碼及原專案權利仍屬上游權利人。原始專案目錄未被直接改寫。

## 完整檔案清單

### 修改

| 檔案 | 改動內容 |
|---|---|
| `run.py` | 移除百度 OCR、HTTP/API Token 與臨時 PNG 傳送；改用本機 Tesseract；呼叫 Wayland 平台層；偵測開始鍵、八個開關、題目和提交鍵；以每個開關目前的紅/綠狀態切換成答案；視窗移動/尺寸改變時停止。 |
| `README.md` | 增加 Arch/KDE 安裝與執行說明、Portal 授權、離線 OCR 說明及目前操作限制。 |

### 新增

| 檔案 | 改動內容 |
|---|---|
| `requirements.txt` | 列出 NumPy、OpenCV、Pillow Python 依賴；Tesseract 與 KDE 元件由 pacman 安裝。 |
| `tc_platform/__init__.py` | 提供平台 API 匯出。 |
| `tc_platform/kwin.js` | KWin 常駐腳本，透過 D-Bus 傳回視窗、幾何、PID、全螢幕與游標資料。 |
| `tc_platform/wayland.py` | 啟動/管理 KWin 腳本、動態識別遊戲視窗、讀取視窗與螢幕邏輯座標。 |
| `tc_platform/portal.py` | KDE ScreenCast / RemoteDesktop Portal 工作階段、PipeWire/GStreamer BGR 截圖、授權 token 保存及鍵鼠事件。 |
| `tc_platform/compat.py` | 供原有流程使用的 PyAutoGUI 相容表面、OpenCV 模板辨識、座標轉換與輸入包裝。 |
| `tc_platform/vision.py` | 以形狀/顏色辨識八個開關、橘色開始/提交按鈕及橘色題目數字框；辨識不唯一時停止。 |
| `tc_platform/ocr.py` | 將題目數字影像送給本機 Tesseract，驗證數字格式與 0–255 範圍。 |
| `tests/test_compat.py` | 覆蓋平台橋接、相容層、控制項偵測及座標測試。 |
| `tests/test_ocr.py` | 覆蓋本機 OCR 的成功、錯誤、超時與輸入驗證。 |

## 設計摘要

- **視窗資訊**：透過 KWin 6 Scripting D-Bus API 查詢視窗，使用程序資訊/標題動態識別，沒有固定 PID。
- **截圖**：使用 KDE ScreenCast Portal 只分享遊戲視窗，再由 PipeWire/GStreamer 取得 OpenCV BGR 影像。第一次授權及 token 撤銷由 KDE 管理。
- **鍵鼠**：使用 KDE RemoteDesktop Portal。滑鼠點擊、相對移動與按鍵事件受桌面授權控管；沒有使用 XTest 或其他繞過 Wayland 的注入方式。
- **圖像與定位**：OpenCV 處理模板及遊戲控制項；多螢幕點位會從遊戲影格座標轉換為 KWin 桌面邏輯座標。
- **OCR**：Tesseract 使用 `eng` 模型和數字白名單，完全在本機處理，不呼叫百度或傳送題目截圖。
- **授權資料**：Portal restore token 存於 `$XDG_STATE_HOME/turing-complete-wayland/portal.json`（通常是 `~/.local/state/...`），目錄及檔案權限受限。

## 驗證紀錄

- 遊戲實際視窗：1920×1080，KWin 有回報正確 PID、標題與幾何。
- Portal 實際截圖：成功取得 1920×1080 遊戲影格；ScreenCast 權限可在新程序恢復。
- RemoteDesktop 實測：游標相對移動、復位及 Shift 按下/釋放成功；權限可在新程序恢復。安全測試沒有點擊遊戲。
- Tesseract 實測：合成數字 0、7、128、255 均辨識正確；真實遊戲題目 1、0、91 等畫面亦曾辨識成功。
- 單元測試：最近一次完整測試 **23 項通過**。
- 實際遊戲：已確認自動化能進入小遊戲、答題並出現「關卡完成」總結視窗。
- `git diff --check` 已執行；提交前仍應重新執行。

## 已知限制與提交前注意

1. Tesseract 對特定題目影像曾輸出雜訊（例如 `5 43`）；程式會拒絕不合法讀值並停止，不會把該字串當答案點擊。不同字體、解析度或遊戲狀態可能影響辨識率。
2. 目前程式尚未自動辨識及處理「關卡總結／繼續」視窗。遇到該視窗時需手動按「繼續」，之後再次執行；不能假設一個程序可無人值守完成所有關卡。
3. 不要在程式執行時移動/縮放/重啟遊戲視窗；程式偵測到變化會停止。
4. 確認 `git status --short` 中不含 token、暫存截圖或 `__pycache__` 後，再檢視差異。提交時保留上游來源與 LICENSE，不要將整個上游專案描述成由移植者原創。

## 提交 GitHub 前

```bash
cd /mnt/disk/CODE/github/Turing-Complete.worktrees/turing-complete-arch-linux-kde-wayland-1-windows
.venv/bin/python -B -m unittest discover -s tests -v
git -c core.whitespace=cr-at-eol diff --check
git status --short
git diff -- README.md run.py
```

新增檔案可用 `git diff --no-index /dev/null <檔案>` 個別檢視，或在 IDE Source Control 檢視所有變更。確認內容後再 `git add` 與 commit；本文檔記錄移植內容和上游署名方式。

## 如何回到原始版本

這次修改是在隔離 worktree 中完成，原始專案目錄 `/mnt/disk/CODE/github/Turing-Complete/` 沒有被這些修改覆蓋。要直接使用未移植版本，可在檔案管理器或終端機開啟該原始目錄。不要在未確認 `git status` 和備份差異前執行 `git restore`，以免一併丟失自己在 worktree 裡的其他未提交內容。
