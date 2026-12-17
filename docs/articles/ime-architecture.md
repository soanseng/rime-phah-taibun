---
title: 寫台文按怎組起來：對一个按鍵到一个字
date: 2026-12-17
tags: [技術分享, 輸入法]
summary: 寫台文無家己寫引擎，是用 Rime 加方案、字典kah 23 个 Lua 模組組起來。Tsit篇對一个按鍵行到送出，講逐層leh做siánn-mih，koh講仝一套按怎用tī電腦、手機、網頁。
order: 3
---

## 無家己寫引擎

寫台文是 [Rime（中州韻）](https://rime.im/) 輸入法引擎ê一个「方案」。引擎是 Rime ê，阮做ê是三項物件：

- **方案**（`phah_taibun.schema.yaml`）：規定按鍵按怎處理、拼音按怎對、候選按怎排。
- **字典**（`phah_taibun.dict.yaml`）：21.6 萬詞，逐詞有漢字、台羅讀音、權重。
- **Lua 模組**：23 个，逐个做一項代誌，親像漢羅轉換、推薦用字、學習。

決定無家己寫引擎，是因為 Rime 已經tī Linux、Windows、macOS、Android lóng有人維護。阮ê工課就ē-tàng囥tī台語本身：字典、拼音、排序。

## 一个按鍵行過ê路

![寫台文一个按鍵到一个字ê流程](/articles/img/architecture.svg)

實際拍一句看māi：拍 `kin-a-jit-am-si`，逐層看tio̍h ê物件。

![拍 kin-a-jit-am-si，逐層看tio̍h ê物件（動畫）](/articles/img/keystroke-flow.svg)

### 處理按鍵

頭一關是 processor。寫台文家己ê `phah_taibun_input` 先看：大寫字母、Tab 揀字、Ctrl+Shift+P／L／M 切換白話字、全羅、漢羅。賰ê tsiah交hōo Rime 內建ê處理器。

### 拼字規則：TL kah POJ lóng ē使

字典內底kan-na存台羅 TL，聲調用數字，親像 `a2 bo5`。白話字是 speller 用規則對應出來ê：

- `ts` mā ē使拍 `ch`，`tsh` mā ē使拍 `chh`。
- `ua`／`oa`、`ue`／`oe`、`ing`／`eng`、`ik`／`ek`、`oo`／`ou`，兩款lóng認。
- 聲調ē-tàng省：有拍就照拍--ê，無拍就lóng提來比。
- 腔口ê差：`j` mā ē使拍 `l`，尾 `h` ē-tàng省。

因為仝一个詞kan-na存一擺，TL kah POJ 揣tio̍h ê是仝一个詞、仝一个權重，bē因為你用佗一套就有無仝ê結果。

免調連拍有一个陷阱：`siataibun` ē-tàng切做 `sia|tai|bun`，mā ē-tàng切做 `si|a|tai|bun`。阮用兩步ê abbrev 規則：免調ê形式ài經過一个拍bē出來ê中間形，逐步降一寡信心，hōo完整ê音節贏。

### 查字典、組句

translator 對字典揣詞。若是整句ê詞字典無，script_translator ē家己kā音節切做詞、組做一句。

組句kan-na看權重ê時，`am-si` 永遠是「暗示」。所以阮加[搭配表 octagram](/articles/octagram/)：同音詞lóng提來比，前後字bat做伙出現就加分。

### 篩選、排序：16 个 filter

候選出來了後，koh ài經過 16 个篩選器。順序真要緊，因為後一个看tio̍h ê是前一个處理過ê結果。幾个重要--ê：

- **輕聲**：照規則加 `--` ê變體，排tī本來ê詞後壁。
- **免調單字**：拍 `lim`，整个音節ê「林」先，m̄ hōo `li`＋`m` 切碎。
- **漢羅／全羅**：照你ê設定換做漢羅iah是全羅，koh加拼音註解。
- **推薦用字**：教育部推薦用字、LKK 用字加 ◆★，koh小可仔徙khah頭前。
- **學習**：你揀過ê詞，下擺khah頭前。
- **同字異音提示**：「作」有 tsok kah tsoh，註解ē提醒另外一个讀音kah例詞。

### 送出

揀好了後，`phah_taibun_commit` 處理送出。全羅模式免調拍--ê，送出ê時ē補聲調kah詞內ê連字號，親像拍 `tai-gi` 送出 `Tâi-gí`。

## 仝一套，四个所在用

方案、字典、Lua lóng仝一套，換ê kan-na是外殼：

| 所在 | 引擎 | 字典 |
|---|---|---|
| 電腦（Linux、Windows、macOS） | 系統ê Rime（fcitx5／ibus、小狼毫、鼠鬚管） | 完整 21.6 萬詞 |
| Android | Trime | 完整 |
| 網頁試拍 | My RIME，Rime 編譯做 WebAssembly | 精簡版，約 4.5 萬詞 |
| 瀏覽器擴充功能 | kah網頁試拍仝一个 WebAssembly | 精簡版 |

網頁逐擺開lóng ài下載，所以字典kah搭配表lóng用khah細ê版本。其他規則、Lua 模組lóng仝款，網頁試拍拍ē出來ê，裝好ê寫台文mā拍ē出--來。

## 一寡心得

- **測試ài用真引擎**：Lua 模組ē-tàng用假ê Rime 物件測，m̄-koh組句、切音節只有真ê librime tsiah知。阮有一套真引擎ê測試，ē編譯一个小程式、部署規个字典，用真ê按鍵拍字、看候選。
- **Lua 模組ài家己 require 資料**：Rime 有兩款載入 Lua ê方式。有一擺推薦用字ê ◆★ 規批無去，因為模組讀ê是舊方式tsiah有ê全域變數，新方式無報錯，靜靜仔失效。Tsit-má規定逐个模組lóng家己 `require`。
- **改一項，量一項**：排序ê代誌靠感覺bē準。逐擺改權重iah是規則，lóng用固定ê句去拍，看規句對幾句，數字bē使退步。
