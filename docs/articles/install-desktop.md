---
title: 電腦裝台語輸入法：Windows、macOS、Linux 安裝步驟
date: 2026-12-18
tags: [教學, 輸入法]
summary: 寫台文是 Rime 台語輸入法方案。Tsit 篇講 Windows 安裝包、macOS 指令、Linux 指令ê安裝步驟，koh講裝好了後按怎切換做寫台文，kah按 F4 無反應ê時按怎處理。
order: 4
---

## 先知影：寫台文tī Rime 內底

寫台文**m̄是**系統輸入法清單內底獨立ê項目。伊是 Rime 輸入法ê一个方案，所以安裝了後ài做兩層切換：

1. 系統輸入法先切去 Rime ê前端（Windows ê小狼毫、macOS ê鼠鬚管、Linux ê fcitx5-rime iah是 ibus-rime）
2. 進入 Rime 了後，tsiah選「寫台文(台)」這个方案

## Windows

1. 去 [GitHub Releases](https://github.com/soanseng/rime-phah-taibun/releases) 下載 `PhahTaiBunSetup.exe`。
2. 雙擊安裝。若是電腦iáu-bē裝小狼毫（Weasel），安裝包ē自動kā小狼毫 0.17.4 裝起來，中途ē跳一擺系統管理員權限ê確認。
3. 安裝完成，工作列ê語言圖示揀【小狼毫】。
4. 小狼毫選單點「重新部署」。
5. 按 `F4` iah是 `` Ctrl+` `` 開 Rime 方案選單，揀「寫台文(台)」。

安裝包ē保留你本底ê Rime 輸入法、自訂詞庫kah `rime.lua`，m̄是kā伊覆蓋掉。若是安裝失敗，看 `%LOCALAPPDATA%\Phah Tai-bun\install.log`。

## macOS

macOS 先裝[鼠鬚管（Squirrel）](https://github.com/rime/squirrel/releases)，了後開終端機（Terminal）執行：

```bash
curl -fsSL https://raw.githubusercontent.com/soanseng/rime-phah-taibun/main/scripts/install_macos.sh | bash
```

選單列ê輸入法揀【鼠鬚管】（圖示是「ㄓ」），重新部署，了後按 `F4` 揀「寫台文(台)」。

macOS 版是 best-effort ê支援，維護者無實機測試過，若有問題歡迎tī GitHub 回報。

## Linux

Linux 先裝 fcitx5-rime iah是 ibus-rime，了後：

```bash
git clone https://github.com/soanseng/rime-phah-taibun.git
cd rime-phah-taibun
./install.sh
```

`install.sh` ē自動偵測你用 fcitx5 iah是 ibus。

## 按 F4 無反應？

`F4` kan-na tī已經進入小狼毫iah是鼠鬚管ê時 tsiah有效。無反應就先看：

- 工作列iah是選單列是m̄是真正ê Rime 前端。Windows ê微軟注音kah小狼毫lóng可能顯示「中」，ài看清楚。
- 筆電可能ài按 `Fn+F4`。
- 改試 `` Ctrl+` ``，`` ` `` tī數字 `1` ê左爿。

## 第一句話

Rime 揀好「寫台文(台)」了後，試拍：

```
gua beh khi tshit tho
```

候選區ē出現「我beh去tshit-thô」，附拼音註解，按空白鍵送出。聲調免拍，白話字kah台羅lóng ē-thang。

若是無想beh裝，ē-tàng先去[網頁試拍](/try/)試看覓。完整ê操作看[使用說明](/manual/user-guide/)，iah是[一分鐘快速上手](/manual/quickstart-card/)。
