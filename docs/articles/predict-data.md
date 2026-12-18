---
title: 預測詞庫按怎做：詞→後一个詞，kah一个 Debian ê darts 陷阱
date: 2026-12-18
tags: [技術分享, 輸入法, 語料資料]
summary: 寫台文ê預測詞庫 phah_taibun_predict.db 是用組句搭配表仝一批語料算出來ê。講算法、剪枝、檔案格式，kah一个Debian上會「載入成功、查無半條」ê陷阱。
order: 7
---

## 預測ê資料長按怎

librime-predict 是 Rime ê官方外掛。伊ê做法比組句搭配表koh簡單：

- 你送出一个詞，外掛提「tsit个詞」去查表。
- 表是 `詞 → [後一个詞...]`，查tio̍h就列做候選。
- 空白，無送出歷史ê時，查 `$`（句頭）。

查表是**完全仝款tsiah算**（exact match），m̄是看尾字。所以表ê key ài kah你送出ê字一模一樣，Tse就是為啥物ài用字典ê寫法來算。

## 按怎算

`scripts/build_predict.py` 用組句搭配表仝一支管線：

1. **九份語料**：iCorpus、國教院整理文字檔（訓練部分）、教育部台語辭典例句、國校仔課本、900 例句、NMTL、楊允言 2009、白話字文獻館、《讀文章蓋趣味》。台日大辭典、甘字典是非商用，無用。
2. **對齊koh換寫法**：kah搭配表仝款，漢字kah分詞羅馬字照音節數對齊，換做字典ê寫法。字典拍bē出來ê詞，就拆做單字，拆bē開就斷開。
3. **算相鄰ê詞**：無標點ê一段做一个 run，run 內底相連ê兩个詞算一擺，頭一个詞算 `$` ê後一个。
4. **剪枝**：後一个詞出現bē到 2 擺ê提掉；逐个詞留權重上kuân ê前 8 个。
5. **寫成 `.db`**：輸出 `詞<Tab>後一个詞<Tab>次數`，交hōo librime-predict ê `build_predict` 工具做二進位檔。

結果是 16,911 个詞、60,758 組、789 KiB。

國教院 held-out ê句（拍字基準用ê，ID 雜湊十分之一）bē入統計。

### 看幾个實例

| 詞 | 排頭前ê後一个詞（括號是次數） |
|---|---|
| 欲 | 去（408）、來（286）、予（253）、做（210）、按怎（185） |
| 去 | 做（414）、看（316）、予（262）、到（212）、矣（212） |
| 恁 | 的（109）、厝（62）、著（60）、是（48）、兜（44） |

看就知影，tse是「語料內底定定做伙出現」，m̄是句法分析。

## 一个陷阱：Debian ê darts

`.db` 是 mmap 二進位檔，內底有兩樣物件：

- 一个 **Darts 雙陣列**，key（詞）對應到候選ê位置。
- 一个 **marisa 字串表**，囥候選ê字。

問題tī雙陣列。Rime 家己附ê `darts.h` 是 **darts-clone**，每个 unit 4 bytes。Debian／Ubuntu ê `darts` 套件裝tī `/usr/include/darts.h` ê，是另外一套原版 Darts，每个 unit 8 bytes。兩套類別名kah方法仝款，所以程式碼對佗一份攏編會過。

檔案內底記ê大小是 unit 數，載入ê時陣m̄驗。結果是：用Debian ê darts 編出來ê外掛，載入 `predict.db` 「成功」，逐擺查詢攏落空，無半句錯誤訊息。

這个陷阱是 kenspc 做華語預測詞庫ê時發現ê，Debian 13 上ê實測報告tī [rime/home 討論串 #2174](https://github.com/orgs/rime/discussions/2174)。

阮ê做法：

- 寫台文ê `.db` 是用 darts-clone ê標頭建--ê，kah官方發行版仝格式。
- Linux 安裝腳本tī Debian／Ubuntu 家己編外掛ê時，**共 Rime ê `darts.h` 排tī `/usr/include` 頭前**（`-I ../darts -I /usr/include`），避開 Debian ê darts 套件。安裝腳本ê測試mā有check tsit个順序。

## 另外一个陷阱：Enter

librime-predict 預設，預測選單開著ê時，Enter 送出頭一个預測。寫台文ê拍法是：拍好一个詞，隨手按 Enter 換行，結果插一个無想beh ê字。

阮用真引擎量著tsit件代誌：送出「台灣」，開預測，按 Enter，commit 出來是「人」。

改法是tī `phah_taibun_input.lua`：偵測到選單是預測（segment 有 `prediction` tag）koh無輸入，就kā預測收起來，Enter 交予應用程式。

收起來ê方式mā有講究。若直接 `context:clear()`，predictor ē看tio̍h「剛才送出--過ê詞」koh預測一擺，Enter 就koh送出頭一个。改做程式送一个 Escape，predictor 家己ê Escape 處理ē記「Tse是刪除」，就bē koh預測。

## 網頁版：引擎kah前端攏愛改

網頁試拍用ê引擎是 My RIME（wasm）。伊本底無 librime-predict，所以阮重新編譯，加兩項：

- `librime-predict` 編入 wasm。
- My RIME ê `api.cpp` 干焦tī「有預編輯字串」ê時才回報候選。預測選單無預編輯，所以愛改做「有候選就回報」。

前端（`docs/try/index.html`）mā愛知影：預測選單ê選字鍵無作用，改做空白送出頭一个、點選別个。

## 猶未做ê

- **無學習**：`.db` 是固定ê，你選過啥物預測，bē影響後擺ê排序。
- **看一个詞**：預測干焦看頭前彼个詞，無看前兩个。
- **語料有偏**：語料有真濟教會文獻kah文學作品，預測有這種色水。

## 參考

- librime-predict：<https://github.com/rime/librime-predict>
- 組句搭配表：[有伊kah無伊差tī佗](/articles/octagram/)
- 國教院語料引用：Liao, Y.-F. (2022). TAT_MOE Corpus [2022]. Ministry of Education. (Available online at https://tggl.naer.edu.tw. Retrieved on 2026-12-15)。論文：Taiwanese Across Taiwan Corpus And Its Applications。原始檔照申請條款無公開，專案kan-na出貨統計結果。
