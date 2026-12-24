# Windows 安裝器

這個目錄提供給發佈者使用，目標是產生一般使用者可雙擊的 `PhahTaiBunSetup.exe`。

## 使用方式

1. 在 Windows 安裝 [Inno Setup](https://jrsoftware.org/isinfo.php)。
2. 從 repo 根目錄執行：

   ```powershell
   # 版本要跟 pyproject.toml 一致（release.yml 會用 tag 去對）；沒設就用 .iss 內的預設值
   $env:PHAH_TAIBUN_VERSION = "1.2.2"
   iscc packaging/windows/phah-taibun.iss
   ```

3. 產物會在 `packaging/windows/Output/PhahTaiBunSetup.exe`。

## 兩个安裝包

`.github/workflows/windows.yml`（release.yml 呼叫）建兩个，並佇 runner 頂裝起來用裝好的 `rime.dll` 真拍字驗：

- `PhahTaiBunSetup.exe`：基本版。
- `PhahTaiBunSetup-Transformer.exe`（`iscc /DTRANSFORMER`）：另外內附 librime 1.18.0＋lua、octagram、predict、重排外掛合做一个的 `rime.dll`，`engine.ps1` 以系統管理員換入小狼毫 0.18（原檔備份，解除安裝換轉）。

## 使用者體驗

- 使用者下載 `.exe` 後雙擊安裝。
- 安裝器本身安裝到使用者的 LocalAppData，不要求系統管理員權限。
- 安裝器會呼叫既有 `install_windows.ps1 -ProjectRoot`，使用安裝包內建的 schema、Lua、icon 檔案。
- 仍使用小狼毫 Weasel / Rime 作為輸入法核心。
- 若使用者尚未安裝 Weasel，安裝程式會先靜默安裝內建的小狼毫（需要一次 Windows 權限確認），再安裝寫台文。
- 安裝位置固定在 `%LOCALAPPDATA%\Phah Tai-bun`（安裝精靈不提供改路徑）。
- 安裝器附專案 `LICENSE`（`{app}\licenses\LICENSE-PhahTaiBun.txt`）與小狼毫的 GPL 授權檔、原始碼說明。
- 從「設定 → 應用程式」解除安裝會移除放進 `%APPDATA%\Rime` 的寫台文方案檔、Lua 腳本與編譯快取；你自己的詞庫 `phah_taibun.custom.dict.yaml`、`phah_taibun.phrase.dict.yaml` 與 `default.custom.yaml` 不動。要把寫台文從方案清單拿掉，編輯 `default.custom.yaml` 刪掉 `phah_taibun*` 三筆，再「重新部署」。
- 安裝過程會保留 `phah_taibun.custom.dict.yaml`、`phah_taibun.phrase.dict.yaml`，不會覆蓋使用者自訂詞庫。
- 既有 `rime.lua` 和 `default.custom.yaml` 會先備份再合併寫台文設定。

## 目前限制

- 未簽章的 `.exe` 可能觸發 Windows SmartScreen。
- 系統輸入法清單仍會顯示小狼毫；進入小狼毫後選「寫台文(台)」。
- 這不是品牌版 Weasel fork。
