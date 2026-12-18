---
title: 寫台文 1.0 正式版：會曉講，就會曉拍
date: 2026-12-19
tags: [輸入法, 教學]
summary: 寫台文出 1.0 正式版矣。Tsit篇講 1.0 ê重點：揀字較準、全羅袂吞字、揀過ê詞會記、Telex 補齊韻母、安裝較穩，koh有各平台ē-tàng按怎開始用。
order: 52
---

## 1.0 是啥物意思

寫台文是為tio̍h「ē-hiáu講台語，m̄-koh bē-hiáu拍」ê人做ê輸入法。拼音免揀台羅iah是白話字，聲調ē-tàng省略，候選頭前lóng有漢字kah拼音註解。

到 0.21 為止，功能大部分lóng有--矣。M̄-koh beh號做「正式版」，阮認為koh ài過一關：**平常拍字bē-sái出錯**。所以 1.0 進前，阮kā規个輸入法、網站、安裝程式lóng-tsóng檢查一遍，揣著ê問題修好--矣，tsiah發 1.0。

## 拍字有啥物無仝

### 揀字khah準

候選頭前ê ◆ ★ 標記（LKK 推薦用字、教育部推薦用字）本底是一字一字比對，koh ē比對羅馬字內底ê一部份。結果 `kau3siu7` 第一个suah是 `kàu-siū`，「教授」排到第三。

1.0 改做**規个詞仝款tsiah標**，標記mā bē koh kā khah短ê候選搬去khah長ê詞頭前。常用 400 个雙音節詞無拍聲調來試，想beh ê詞排第一ê，對 301 个變做 383 个。

### 全羅模式bē吞字

全羅模式揀tio̍h kan-na涵蓋一部份ê候選，本底後壁拍ê拼音ē無--去。1.0 改做揀好前半，後半繼續組字，koh按一擺空白tsiah送出。長句後壁接標點，mā bē koh輸出漢字。

### 揀過ê詞ē記

Rime 本身ē記你揀過ê詞，m̄-koh進前hōo寫台文ê候選處理擋--著，揀幾擺lóng bē記。1.0 修好矣：揀過ê詞ē慢慢仔排khah頭前。`Tab`／`Shift+Tab` mā ē-tàng一个音節一个音節徙。

### Telex 補齊

Telex 方案本底少 `iann`、`uann` 兩个韻母，拍 `khuann`（看）、`suann`（山）、`kiann`（驚）按空白ē送出英文字母。Tsia ê音節佔字典 2.7%，1.0 補齊矣。

### 其他

- `?` 萬用查字、`;` 查字模式，mā ē-tàng直接用選字鍵揀。
- 輕聲候選ài聲調tio̍h tsiah ē出現，bē koh出「注--矣」tsit款無意義ê詞。
- 拍字後壁接 `@` bē koh變做原文。
- `vvjit` 日期tī白話字模式出白話字。

## 安裝

|平台|按怎裝|
|---|---|
|Windows|下載 `PhahTaiBunSetup.exe`（無小狼毫ē sūn-suà裝）|
|macOS|鼠鬚管裝好，koh tī終端機貼一行指令|
|Linux|`git clone` 了後行 `./install.sh`|
|Android|寫台文 Trime APK|
|網頁|免安裝，[網頁試拍](/try/)|

詳細步驟看[升級到 1.0](/articles/upgrade-1-0/)kah[使用說明](/manual/user-guide/)。

## 多謝

詞典、語料、用字規範來自真濟人ê心血：教育部台語辭典、ChhoeTaigi、李江却台語文教基金ē、iCorpus、國教院語料、台語台新詞辭庫……逐个來源kah授權列tī [GitHub](https://github.com/soanseng/rime-phah-taibun) ê `LICENSE`。

用了有問題，歡迎去 GitHub 開 issue 講hōo阮知。
