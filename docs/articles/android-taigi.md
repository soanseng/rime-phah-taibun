---
title: 手機（Android）按怎拍台語：寫台文 Trime 安裝教學
date: 2026-12-18
tags: [教學, 輸入法]
summary: Android 手機通用寫台文拍台語。Tsit 篇講客製 APK「寫台文 Trime」ê安裝步驟，koh講官方同文 Trime ke一鍵包ê做法、Obtainium 自動更新，kah幾个常遇著ê問題。
order: 3
---

## Android 有兩條路

寫台文是 Rime 方案，Android ài靠 Rime 前端來用。有兩條路通行：

1. **客製 APK「寫台文 Trime」**：最省事，寫台文、注音kah嘸蝦米lóng已經裝好勢。
2. **官方同文 Trime（iah是 fcitx5-android）ke一鍵包**：家己部署，khah有彈性。

講明白：Android 這邊是社群維護ê部署，m̄是官方支援等級。

## 路一：寫台文 Trime（建議）

[rime-trime-taigi](https://github.com/soanseng/rime-trime-taigi) 是同文（Trime）ê客製版。伊ê特色：

- 寫台文、注音、嘸蝦米預先裝好，裝了就ē-tàng用，免找檔案、免重新部署
- 介面是繁體台灣用字
- 點候選字就直接送出
- 長按中文鍵ē跳出「寫台文面板」：上頁、下頁、刪音節、TL/POJ 切換、漢羅/全羅切換、方案選單
- 兩種鍵盤主題：「數字列」（40 鍵，數字列直接拍聲調）kah「精簡」（26 鍵）

### 安裝步驟

1. 去 [Releases](https://github.com/soanseng/rime-trime-taigi/releases/latest) 下載 APK。大部分手機是 `arm64-v8a`，電腦模擬器用 `x86_64`。
2. 點開 APK，系統ē問是m̄是允許「安裝未知應用程式」，允許了後安裝。
3. 去系統設定 → 語言與輸入法，啟用「寫台文 Trime」，kā伊設做預設輸入法。
4. 直接拍 `gua beh khi tshit tho`，ē出現「我beh去tshit-thô」。

Tsit 个 APK kah官方同文 Trime ē-tàng並存，兩个lóng裝無問題。

### 自動更新

Tsit 个 APK kan-na發佈tī GitHub Releases，F-Droid kah Google Play lóng無上架。想beh自動追蹤更新，用 [Obtainium](https://github.com/ImranR98/Obtainium)：

1. 先裝 Obtainium。
2. 新增 App，來源網址填 `https://github.com/soanseng/rime-trime-taigi`。
3. 有新版本，Obtainium ē提醒你更新。

## 路二：官方同文 Trime ke一鍵包

若你已經tī用官方ê同文 Trime，m̄免koh裝客製版：

1. 裝同文 Trime（F-Droid iah是 GitHub Releases ê APK），tī系統設定啟用。
2. 去[寫台文 Releases](https://github.com/soanseng/rime-phah-taibun/releases) 下載 `PhahTaiBun-Trime.zip`。內容是寫台文（漢羅kah Telex）、注音，kah `~` 注音反查需要ê相依檔案。
3. 解壓到 Rime 使用者資料夾，同文ê路徑通常是 `Android/data/com.osfans.trime/files/rime`。
4. 轉去 App 揀「重新部署」。第一擺部署ē編譯約 5 MB ê主字典，可能ài幾分鐘，m̄ thang kā App 滑掉。
5. 揀方案「寫台文(台)」。

ài注意：Android 11 以後，濟濟檔案總管進bē去 `Android/data`，ài用電腦 USB 連線，iah是用同文內建ê檔案管理。Android 輸入法**m̄是**按 `F4` 切方案，是tī App 內底ê方案清單揀。

## 一直拍bē出--來？

- 確認有kā輸入法切做「寫台文 Trime」iah是同文，m̄是別个輸入法。
- 部署中途m̄通退出 App。
- 一鍵包解壓ê位置ài tī Rime 使用者資料夾ê**根目錄**。

完整步驟看[Android 部署說明](/manual/android/)。無想beh裝，mā ē-tàng先用手機ê瀏覽器試[網頁試拍](/try/)。
