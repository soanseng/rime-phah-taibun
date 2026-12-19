---
title: LKK 漢羅第一：規句連拍mā照 LKK 寫
date: 2026-12-19
tags: [輸入法, 技術分享]
summary: 寫台文 1.0.2 起，自動漢羅連拍規句mā照李江却台語文教基金會（LKK）ê用字寫羅馬字：「我beh去tshit-thô」、「新ê冊」。講按怎改、siánn-mih無變，kah為啥物m̄改字典、改輸出。
order: 53
---

## 「新的」ài寫「新ê」

拍 `sin e`，本底第一个候選是「新的」。M̄-koh「的」是華語ê寫法，台語tsit个助詞，LKK 漢羅寫做羅馬字 **ê**。

Tsit-má寫台文ê用字順序定好--矣：

1. **LKK 漢羅第一**。寫台文是有立場ê輸入法，預設就照 LKK 寫。
2. **教典寫法第二**。LKK 無規定ê，tsiah照教育部台語辭典kah大多數ê用法。

## 有啥物無仝

1.0.2 進前，LKK 寫羅馬字ê詞kan-na tī**單獨拍**ê時，羅馬字候選（★）排第一；規句連拍猶是出漢字。Tsit-má規句mā照 LKK 寫：

|拍|1.0.1|1.0.2|
|---|---|---|
|`gua beh khi tshit tho`|我欲去𨑨迌|我beh去tshit-thô|
|`sin e tsheh`|新的冊|新ê冊|
|`gua m bian khi`|我毋免去|我毋免去|
|`be` 讀第七聲（賣）|賣|賣|

後兩逝是刁故意無變ê：

- **教典ê詞無拆**。「毋免」是教典ê一个詞，內底ê「毋」mā是 LKK 寫 m̄ ê字，m̄-koh規个詞留漢字，bē變做「m̄免」。Tsit款詞有 1,387 个（漢字kah讀音成對算），對教典詞目自動揣出來。
- **同音無仝詞，無影響**。「賣」kah「袂 bē」仝音，m̄-koh是兩个詞，「賣」bē變做 bē。

Tsit句想beh用漢字：1.0.3 起，第一候選是 LKK 寫法（我beh去tshit-thô），**第二候選就是規句漢字**（我欲去𨑨迌），揀伊就好，免切模式。

想beh逐句lóng漢字，按 `F4` 切去**手動漢羅**，koh家己用 `\` 標tó一个詞寫羅馬字。

## 用字表

LKK ê用字表內底，寫羅馬字ê詞有兩百外个。阮一个一个對，kā伊對應ê**仝一个詞**ê漢字寫法列出來（欲 → beh、𨑨迌 → tshit-thô、的 → ê），囥tī `scripts/lkk_roman_words.tsv`。

對ê時陣上愛注意ê是**同音無仝詞**：thóng kah「統」、tân kah「陳」，音仝，m̄-koh m̄是仝一个詞，lóng無列。有四个詞（jîm、jio̍k、ka、pi）揣無仝詞ê漢字，mā無列。

## 為啥物無改字典

上直接ê做法是改字典：kā「新的」改寫「新ê」，權重khah懸。阮試過，結果組句煞亂去。

寫台文組句用「搭配表」（octagram）判斷字kah字敢會做伙。搭配表ê鍵kan-na收 ASCII kah常用漢字，ê、m̄ tsit款羅馬字收bē入去。字典若寫「新ê」，搭配表就bē記得「新ê」後壁定定接啥物，組句煞失去根據：

- 搭配表ê詞交界對 310 萬減到 284 萬。
- 真引擎測試有 15 項退步，「我暗時才轉來」組做「偌仔毋是tsiahtńg--lâi」。

所以最後ê做法是**字典kah搭配表lóng無動**，組句照舊用漢字算，算好tsiah tī輸出ê Lua 濾鏡（filter）kā LKK ê詞換做羅馬字。組句揀ê字無變：阮用手動漢羅（出漢字）重放語料，分數kah 1.0.1 仝款。

## 各平台

- 電腦（Windows、macOS、Linux）：裝 [1.0.2](https://github.com/soanseng/rime-phah-taibun/releases/tag/v1.0.2)，升級步驟kah [升級到 1.0](/articles/upgrade-1-0/)仝款。
- Android：寫台文 Trime [v1.0.1](https://github.com/soanseng/rime-trime-taigi/releases/tag/v1.0.1) 內附 1.0.2。
- [網頁試拍](/try/)已經更新。

用字若有你感覺無妥當ê，歡迎去 GitHub 開 issue。
