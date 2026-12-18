---
title: 升級到 1.0：各平台按怎裝，啥物會保留
date: 2026-12-19
tags: [教學, 輸入法]
summary: 對舊版升級到寫台文 1.0，Windows、macOS、Linux、Android 各有一款裝法。Tsit篇整理安裝步驟、升級了後啥物會保留、啥物設定每擺會重設，koh有 Windows 跳安全警告ê時按怎處理。
order: 51
---

## 先講結論

- **舊ê詞庫ē保留**：你揀過ê詞、家己ê設定檔（`default.custom.yaml`）升級bē hōo蓋掉。
- **F4 選單切ê模式ē記**：台羅／白話字、漢羅／全羅、手動漢羅，關掉koh開猶原是你上尾揀ê。
- **Emoji kah預測下一个詞每擺開lóng是開--ê**：關掉kan-na tsit擺有效。
- **`Ctrl+Shift+P`／`L`／`M` 切ê bē記**：想beh固定，請用 F4 選單切。

## Windows

1. 去 [Releases](https://github.com/soanseng/rime-phah-taibun/releases/latest) 下載 `PhahTaiBunSetup.exe`。
2. 雙擊安裝。電腦若無小狼毫，ē sūn-suà裝，中間ē跳一擺系統管理員權限確認。
3. 安裝程式無數位簽章，Windows 可能ē跳「Windows 已保護您的電腦」。tshi̍h「其他資訊」，koh tshi̍h「仍要執行」就ē-sái。

ē-hiáu用 PowerShell ê人mā ē-tàng貼：

```powershell
irm https://raw.githubusercontent.com/soanseng/rime-phah-taibun/main/install_windows.ps1 | iex
```

Tsit行指令ē先查上新ê版本，koh改行hit个版本家己ê安裝腳本，確定腳本kah檔案是仝一版。

想beh移除，用 Windows「新增或移除程式」就ē-sái；你ê詞庫kah `default.custom.yaml` ē留--咧。

## macOS

先裝[鼠鬚管 Squirrel](https://rime.im/download/)，koh tī終端機貼：

```bash
curl -fsSL https://raw.githubusercontent.com/soanseng/rime-phah-taibun/main/scripts/install_macos.sh | bash
```

維護者手頭無 Mac，macOS 版是照文件寫ê，無實機試過。有問題請講hōo阮知。

## Linux

```bash
git clone https://github.com/soanseng/rime-phah-taibun.git
cd rime-phah-taibun
./install.sh
```

安裝程式ē家己揣 fcitx5 iah是 ibus。若是 librime-lua 無裝，ē出紅字提醒，koh列出你ê發行版ài裝ê套件名。Rime 資料夾無tī慣勢ê所在（像 Flatpak），ē-tàng用 `RIME_DIR=` 指定。

1.0 修好一个khah早ê問題：Linux／macOS 安裝時若有ke注音iah是嘸蝦米，`default.custom.yaml` ē濫出第二个 `patch:`，害寫台文對方案清單消失。若你進前拄tio̍h tsit个問題，重裝 1.0 就好--矣。

## Android

用寫台文 Trime APK 上簡單：去 [rime-trime-taigi Releases](https://github.com/soanseng/rime-trime-taigi/releases) 下載上新ê APK，安裝了後tī系統設定開「寫台文 Trime」輸入法。

已經用 Trime iah是 fcitx5-android ê人，mā ē-tàng下載 `PhahTaiBun-Trime.zip` 家己部署，步驟看[Android 說明](/manual/android/)。

## 網頁kah瀏覽器擴充功能

免安裝ê[網頁試拍](/try/)仝款是 1.0。若你進前開過，看tio̍h「啟動失敗」，按 `Ctrl+Shift+R` 強制重新整理一擺就好；1.0 起引擎檔ê網址有版本號碼，bē koh有tsit个問題。
