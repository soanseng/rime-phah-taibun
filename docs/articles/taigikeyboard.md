---
title: 佮 TaigiKeyboard 比較：Rime 方案 kah 全平台 App
date: 2026-12-17
tags: [輸入法, 技術分享]
summary: TaigiKeyboard 台語齒盤是另外一套開源台語輸入法，iPhone、Android、桌機、瀏覽器lóng有正式版，做kah真用心，阮真推薦。Tsit篇讀伊ê原始碼，講兩套ê架構差tī佗、寫台文做Rime方案ê特色，koh列阮ē-sái學ê所在。
order: 7
---

## 先講結論：阮推薦 TaigiKeyboard

[TaigiKeyboard 台語齒盤](https://taigikeyboard.tw)（[原始碼](https://github.com/taigikeyboard/taigikeyboard)）是另外一套開源ê台語輸入法。伊tī App Store、Google Play lóng有，桌機有 macOS、Windows、Linux，koh有 ChromeOS kah 瀏覽器擴充功能。裝好就ē-sái拍，m̄免設定 Rime。

所以：

- **你無用 Rime**，iah是**主要用手機拍字**：用 TaigiKeyboard 上直接。
- **你已經用 Rime 拍別種字**（親像嘸蝦米、注音、倉頡）：用寫台文，m̄免koh ke裝一个輸入法。

阮去讀伊 2026-12-17 ê原始碼kah文件（`549ca7f`）。伊ê設計文件寫kah真詳細，逐條行為lóng有測試，看ē出來是真用心teh做。

## 兩種架構

**TaigiKeyboard 是家己ê引擎。** 伊用 Rust 寫一个共用ê引擎，逐个平台koh用原生ê方式包一層：iPhone 用 Swift、Android 用 Kotlin、Windows 用 TSF、Linux 有 Fcitx5 kah IBus 兩種，網頁kah擴充功能用 WebAssembly。好處是逐个平台lóng是一个完整ê App，安裝簡單，手機鍵盤mā ē-sái家己設計。

**寫台文是 Rime ê一个方案。** Rime 是一个輸入法引擎，本身ē-sái裝真濟「方案」。寫台文kan-na是方案檔（YAML 設定、字典、Lua 模組），引擎kah各平台ê前端是 Rime 社群teh維持：Windows 小狼毫、macOS 鼠鬚管、Linux fcitx5-rime／ibus-rime、Android 同文 Trime。

## Rime 方案ê好處：一个輸入法拍幾若種話

我家己平常用 Rime 拍嘸蝦米。Beh寫台文ê時，按 `F4` 切去寫台文；寫了koh切tńg來嘸蝦米。系統ê輸入法清單內底kan-na一个 Rime，m̄免tī幾若个輸入法之間切來切去。

安裝腳本mā ē-sái kā嘸蝦米kah寫台文做伙裝；Android ê一鍵包mā有「寫台文＋注音」kah「koh加嘸蝦米」兩種。

另外一个好處是ē-sái家己改。Rime ê設定是 YAML，功能ē-sái用 Lua ke。寫台文ê注音反查、萬用查字、符號選單、漢羅轉換lóng是 Lua 模組，你mā ē-sái家己koh ke。

代價是安裝khah麻煩：ài先裝 Rime，Android koh ài手動kā檔案囥--入去。Tse就是阮推薦手機使用者用 TaigiKeyboard ê原因。

## 功能對照

| | 寫台文 | TaigiKeyboard |
|---|---|---|
| 形式 | Rime 方案 | 獨立輸入法 App |
| 平台 | Windows、macOS、Linux、Android | iPhone、iPad、Android、macOS、Windows、Linux、ChromeOS、瀏覽器 |
| kah 嘸蝦米、注音共用 | ē-sái，仝一个 Rime 內底切換 | ài另外裝 |
| 拼音 | 台羅、白話字，ē-sái混拍 | 台羅、白話字、方音符號 |
| 聲調 | ē-sái省略、ē-sái kan-na拍聲母 | ē-sái省略、ē-sái kan-na拍聲母 |
| 漢羅 | 照 LKK 用字規範自動決定 | 照辭典寫法；ē-sái開「羅馬字mā做候選」家己揀 |
| 華語反查 | 有，用注音拍華語轉台語 | 無 |
| 後一个詞ê預測 | 無 | 有（手機） |
| 「漢字 (羅馬字)」輸出 | 無 | 有 |
| 家己改功能 | YAML、Lua | ài改原始碼重新編譯 |

兩套lóng是開源，字典lóng有非商用ê來源（台日大辭典），所以lóng bē使提去賣。

## 阮ē-sái學ê所在

讀伊ê原始碼，阮看tio̍h幾个值得學ê做法：

1. **使用者資料ê備份。** TaigiKeyboard ē-sái kā家己ê詞kah學習紀錄匯出做一个檔案，匯入ê時是「合併」，m̄是「取代」。Rime 本底有「同步用戶資料」，m̄-koh阮ê使用說明lóng無寫。Tse上簡單，先補。
2. **「漢字 (羅馬字)」ê輸出。** 伊ē-sái送出 `台語 (tâi-gí)`。寫教材、學習單、hōo初學者看ê文章真好用。寫台文ê候選有標讀音，m̄-koh送出去了後讀音就無--去。阮考慮ke做第三種輸出模式。
3. **逐个鍵ê速度。** 伊規定引擎處理一个鍵ài tī 20 毫秒內（p95）。寫台文有 23 个 Lua 模組，iáu m̄-bat量過，舊ê Android 手機上驚慢。阮beh用真ê Rime 引擎量，記一个基準。
4. **行為清單ê檢查。** 伊ê文件逐條行為lóng ài有測試對應，CI ē檢查。阮mā有一份行為清單，m̄-koh測試改名了後清單bē知，beh ke一个測試kā伊釘tiâu。
5. **安裝說明。** 伊逐个平台lóng寫系統版本、步驟、已知問題。阮ê Android 手動部署上需要tse。

Mā有阮已經做kah仝款ê：字典 build ê時檢查白話字轉換、固定查詢ê最少筆數、逐版ê詞條差異，koh有「詞ê身份 = (漢字, 讀音)」ê原則。兩套家己想，結果做kah仝款，tse mā證明tsia ê做法有影需要。

## 阮無beh學ê

- **原生 App kah 商店上架**、**方音符號**：TaigiKeyboard 已經做kah真好，阮直接推薦伊。
- **家己寫引擎**：寫台文ê價值就是 Rime：kah嘸蝦米、注音tī仝一个輸入法，koh ē-sái用 Lua 擴充。

詳細ê比較表tī[使用說明](/guide.html#/user-guide?id=寫台文與-taigikeyboard-台語齒盤)。
