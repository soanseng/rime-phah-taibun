---
title: 有 Transformer kah無 Transformer：差tī佗、檔案偌大、你用佗一種
date: 2026-12-23
tags: [輸入法, 技術分享]
summary: 靈犀注音 0C ê模型包 239 MB，寫台文ê重排模型 4.6 MB。Tsit篇比較兩種版本ê檔案大細，講 1.2 版 Windows、Linux 按怎裝、Android ê狀況，kah macOS 為siánn-mih iáu無。
order: 60
---

## 先講結論

- 寫台文ê**基本版無 Transformer**，Windows、macOS、Linux、Android lóng仝款，規句全對 55%。
- **Transformer 版**是ke一个細模型（電腦版 1.2.3 起 3.0 MB），規句全對 63.8%。
- 1.2 版起，**Windows kah Linux 有 Transformer 版**；Android 版kah網頁試拍 1.2.2 起內附。macOS 是實驗版。

基本版就有大部分ê進步：36% 到 55% lóng是伊ê功勞，Transformer koh ke 3.5 个百分點（測試集 7 个）。所以裝基本版mā m̄免煩惱。

## 你beh裝佗一个

| 你用ê | 基本版 | Transformer 版 |
|---|---|---|
| Windows | `PhahTaiBunSetup.exe`（26 MB） | `PhahTaiBunSetup-Transformer.exe`（32 MB） |
| Linux | `./install.sh` | 仝一支 `./install.sh`，librime 1.17 以上ē問你beh裝無 |
| Android「寫台文 Trime」 | 無分 | 1.2.2 起內附 |
| [網頁試拍](/try/) | 無分 | 內附（1.7 MB 細模型） |
| 瀏覽器擴充功能 | 無分 | 下一版內附 |
| macOS | 安裝指令 | 實驗版 |

### Windows

兩个安裝檔lóng tī [GitHub 下載頁](https://github.com/soanseng/rime-phah-taibun/releases/latest)。Transformer 版做三項代誌：

1. 小狼毫若舊過 0.18，先升做內附ê 0.18.0。
2. kā小狼毫ê `rime.dll` 換做有重排ê版本。原本ê彼份留備份。
3. 裝模型kah方案。

解除安裝ê時，ē kā原本ê `rime.dll` 換轉去。小狼毫家己更新了後，新ê `rime.dll` 無重排，重走一擺安裝檔就好；iáu未重裝進前，寫台文ē照基本版ê方式出字。

限制：干焦 x64 ê電腦。裝ê時ē跳系統管理員權限ê確認。引擎是阮家己用公開ê原始碼編ê，無官方簽章。

### Linux

librime 1.17 以上，安裝腳本ē問「欲裝 Transformer 版無」。揀要，ē tī你ê電腦編一个細外掛；揀m̄愛，iah是引擎siunn舊，就裝基本版。阮tī Debian 13（backports，librime 1.18）kah Arch（1.19）ê容器內底，裝起來實際拍過。

系統升級 librime 了後，外掛ài重編：重走一擺 `./install.sh`。

### macOS

正式版鼠鬚管 1.1.2 用ê是 librime 1.16，重排ài 1.17 以上。所以tse是**實驗版**，ài裝[鼠鬚管開發版](https://github.com/rime/squirrel/releases/tag/latest)（librime 1.19.0），裝了登出閣登入。指令看[使用說明](/manual/user-guide/#有-transformer-和沒有-transformer)。

維護者無 Mac。阮干焦tī GitHub ê Mac 機器（Apple 晶片kah Intel）頂裝起來拍字驗過，iáu無人tī實體 Mac 用輸入法拍過。試了有問題，請[回報](https://github.com/soanseng/rime-phah-taibun/issues)。

## 檔案大細

![模型檔案大細](/articles/img/model-size.svg)

0C 0.9.4 ê電腦安裝檔有 236 到 245 MiB，模型已經包tī內底，下載頁無分兩種。分開ê是 GitHub：

| 0C 0.9.4 tī GitHub | 大細 |
|---|---|
| 原始碼kah統計字典（無模型） | 39 MiB |
| 模型包（選字、補標點） | 228 MiB |

裝好了後，0C ê設定內底ē-tàng切做「基本排序」，就無用 Transformer。根據伊家己ê測試，無 Transformer 是 76.9%，有是 86.0%。（考題無仝，**bē使提來kah寫台文ê 55% 比**。）

寫台文ê情形：

| 寫台文 | 大細 | 佗位有 |
|---|---|---|
| 主字典 | 5.5 MB | 逐个版本 |
| 搭配表 | 9.2 MB（舊版 12.7 MB） | 逐个版本 |
| Transformer 模型 | 4.6 MB | Transformer 版 |
| 網頁用ê細模型 | 1.7 MB | 網頁試拍 |

阮ê模型kan-na 440 萬參數，0C ê選字模型是 3,261 萬，koh有另外一个補標點ê模型。阮ê細，m̄是因為khah gâu，是台語語料少，大模型mā訓練bē起來。

## 網頁版leh

[網頁試拍](/try/) 1.2.2 起mā有 Transformer，tī你ê瀏覽器內底算，拍ê字bē傳出去。瀏覽器ài有支援 WebAssembly SIMD：Chrome 91、Firefox 89、Safari 16.4 以上。

網頁koh愛顧下載量，所以字典kah搭配表lóng是細本ê。換新排序ê時，規句全對 30.6% 起到 45.8%（彼時iáu無 Transformer），搭配表顛倒縮細，3.6 MB 變 1.9 MB。

模型mā換khah細ê：1.7 MB，是kā 4.8 MB 彼个做老師訓練出來ê。用網頁ê字典考，規句全對：

| 網頁版 | 開發集 | 測試集 |
|---|---|---|
| 無 Transformer | 51.2% | 49.1% |
| 1.7 MB 細模型 | 59.3% | 58.4% |

若用著感覺拍字ē黏，iah是揀m̄-tio̍h字，歡迎去 [GitHub](https://github.com/soanseng/rime-phah-taibun/issues) 講。

技術細節看[4.6 MB ê Transformer](/articles/transformer-rerank/)；總整理看[揀字變準](/articles/ranking-2026-12/)。
