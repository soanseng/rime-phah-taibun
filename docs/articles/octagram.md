---
title: 組句搭配表 octagram：有伊kah無伊差tī佗
date: 2026-12-17
tags: [技術分享, 輸入法, 語料資料]
summary: 連拍一句台語，輸入法按怎知影是「暗時」m̄是「暗示」？介紹 Rime ê librime-octagram 外掛、寫台文按怎用國教院語料做搭配表，kah有無搭配表實際差偌濟。
order: 4
---

> **更新（2026-12-22）**：寫台文改用新的排序模型。字典權重是語料詞ê機率，搭配表記「接做伙比各自出現加偌捷」，逐詞扣固定分數；第一候選整句全對（開發集）ùi 36% 起到 55%。本文ê「ln(次數)」、`max_homophones: 7`、檔案大細kah網頁版數字是舊版ê。新做法看[研究筆記](/guide.html#/research)。

## 連拍一句，輸入法ài家己揀字

寫台文ē-tàng免拍聲調、一句連suà拍。拍 `kin-a-jit-am-si`，引擎ài家己kā音節切做詞，koh ài對逐个詞ê同音字內底揀一个。

問題tī `am-si`。免拍調ê時，tsit兩个音節有「暗示 àm-sī」kah「暗時 àm-sî」。以早引擎kan-na看字典ê權重：暗示是 18,495，暗時是 11,144，所以暗示永遠贏。頭前寫「今仔日」iah是「伊kā我」，結果lóng仝款，出來ê是「今仔日暗示」。

人看就知影是「今仔日暗時」，因為「日」後壁接「暗時」是真自然ê講法。Beh hōo輸入法mā看ē出--來，ài hōo伊一張「siánn-mih字tiānn-tiānn kah siánn-mih字做伙出現」ê表。Tse就是搭配表。

## librime-octagram 是siánn-mih

[librime-octagram](https://github.com/lotem/librime-octagram) 是 Rime 官方ê外掛，作者是 Rime ê開發者佛振（lotem）。本底是為著華語做--ê，配一份用文章統計出來ê華語搭配表。

伊ê做法真簡單：

- 引擎組句ê時，逐擺beh kā一个詞接落去，就查「頭前已經組好ê尾 1–3 字＋tsit个詞ê頭」，上長 4 字。
- Tsit組字tī語料bat出現，就加分，加 ln(出現次數)。出現愈濟擺，加愈濟，m̄-koh是對數，bē無限加。
- 揣無，就扣一个固定ê分數（`collocation_penalty`）。

搭配表是一个 `.gram` 檔，內底是 darts-clone 雙陣列（double array）ê字串樹，查起來真緊，引擎組句ê時bē感覺ē慢。

外掛本身m̄知台語，伊kan-na ē曉查表。所以重點是：表ài用台語ê語料做，koh ài kah寫台文ê字典用仝一套寫法。

## 寫台文ê搭配表按怎做

![組句搭配表按怎揀tio̍h「暗時」](/octagram.svg)

搭配表 `phah_taibun.gram` 是 `scripts/build_grammar.py` 做--ê，步驟án-ne：

1. **揣有漢字koh有分詞羅馬字ê語料**：iCorpus 新聞、國教院整理文字檔、教育部台語辭典例句、國校仔課本、900 例句、NMTL 台語文學、楊允言 2009 語料、白話字文獻館、《讀文章蓋趣味》。台日大辭典、甘字典是非商用授權，無用。
2. **照音節數對齊**：羅馬字已經用連字號分好詞，照音節數kā漢字切開，就知影詞ê界線tī佗。
3. **寫法換做字典ê**：搭配表比ê是字面，語料寫「個」、字典寫「个」，就查bē tio̍h，所以ài先換。字典拍bē出來ê詞，就拆做字典有ê單字；拆bē開ê（對齊錯誤），就斷開m̄算。
4. **算次數**：逐个詞ê交界，記「前文尾 1–3 字＋後一个詞ê頭」出現幾擺。總共 310 萬組，檔案 12 MB。

Koh有兩項ài特別設定：

- **同音詞lóng ài提來比**：Rime 預設仝一个拼音kan-na提權重上kuân ê詞來組句，「暗時」根本無機會。方案設 `max_homophones: 7`，hōo搭配表有物件thang揀。
- **擴充字無收**：2026 年 7 月以前ê librime-octagram，ASCII kah U+4000–U+9FFF 以外ê字，編碼有錯。有 𪜶、ê tsit款字ê搭配，換一个版本可能查bē tio̍h，iah是撞tio̍h別組，所以先lóng無收。

## 國教院ê語料為siánn-mih重要

國家教育研究院ê「國教院整理文字檔」，來自教育部閩南語語音語料庫建置計畫（計畫主持人廖元甫教授）：57 位作者寫ê台語原生文章，約 30 萬字。國教院kā重複ê提掉，整理做 26,046 句，逐句lóng有漢字句kah臺羅句。

Tsit份語料對搭配表有三个用途：

- **是原生ê台語文章**：M̄是對華語翻過來ê，寫ê人家己用台語想、用台語寫。詞kah詞按怎接，khah接近台語本底ê講法。
- **臺羅已經分好詞**：臺羅句用空白分詞、連字號連音節。照音節數對齊，有 21,658 句（83%）對會齊，ē-tàng直接提tio̍h詞ê界線。
- **hōo阮有一枝尺thang量**：照句ê編號抽十分之一出--來，tsit寡句bē入搭配表，專門用來考輸入法。內底koh分開發集kah測試集：參數tī開發集調（`collocation_penalty` 對預設ê -12 調做 -4），測試集從來無看、無調參，kan-na量一擺。

第三點上要緊。無tsit枝尺，改一个參數，kan-na ē-tàng拍幾句仔看感覺。有tsit枝尺，逐擺改lóng有數字，知影是變好iah是變bái。

Ài老實講：搭配表是九份語料做伙做--ê，阮無單獨量過「提掉國教院語料」ē差偌濟。國教院語料上大ê貢獻，是hōo阮ē-tàng量、ē-tàng調。

## 有伊kah無伊：實際差偌濟

![有搭配表kah無搭配表ê對照動畫](/articles/img/octagram-compare.svg)

仝款拍 `kin-a-jit-am-si`：無搭配表，權重khah kuân ê「暗示」贏；有搭配表，「日暗時」tī語料出現 18 擺，「暗時」加分了後贏。長條是示意，m̄是實際ê分數。

考法：國教院 held-out ê句，免拍調、一句連suà拍，看第一个候選是m̄是規句全對。

| 指標 | 測試集：無搭配表 | 測試集：有搭配表 |
|---|---|---|
| TL 拍，漢字全對 | 19.2% | 31.8% |
| POJ 拍，漢字全對 | 17.8% | 31.2% |
| TL 拍，全羅讀音全對 | 24.5% | 37.0% |
| POJ 拍，全羅讀音全對 | 22.7% | 36.2% |

規句全對是真嚴ê標準，一句十幾字錯一字就算m̄-tio̍h。搭配表hōo tsit个比率加 12 到 14 个百分點，是本底ê 1.5 到 1.7 倍。

TL kah POJ lóng有進步，因為搭配表比ê是漢字，kah你用佗一套拼音無關係。

### 網頁試拍ê實例

仝一个網頁引擎，有搭配表kah kā搭配表提掉，拍仝款ê字：

| 拍 | 有搭配表 | 無搭配表 |
|---|---|---|
| `kin-a-jit-am-si` | 今仔日暗時 | 今仔日暗示 |
| `gua-am-si-tsiah-tng-lai` | 偌仔毋是食轉來 | 我暗示食轉來 |
| `am-si-beh-khi-tsiah-png` | 暗是欲去食飯 | 暗示欲去食飯 |

（表內是引擎原本出ê字，無改做漢羅。）

第一句搭配表揀tio̍h。後兩句雖然有改變，m̄-koh兩爿lóng m̄-tio̍h。桌面版ê搭配表khah大，tsit兩句ē出「我暗時才轉來」「暗時欲去食飯」，lóng tio̍h。

### mā ē變bái

搭配表是照語料ê字面算ê，語料按怎寫，伊就按怎揀：

- `to-an-ne` 本底出「就按呢」，tsit-má出「都按呢」。
- 文法筆記ê例句「那行那看」，tsit-má出「哪行哪看」。語料內底「哪」khah濟，搭配表就揀「哪」。

Tsit款ē變ê所在，阮lóng有記錄。真引擎ê測試逐擺lóng ē比，若有變就ē知，bē靜靜仔變。

## 網頁版用khah細ê表

網頁試拍kah瀏覽器擴充功能，逐擺開lóng ài下載。12 MB siunn大，所以網頁用khah細ê版本：

- 照網頁精簡字典統計，出現 2 擺以上才收，檔案約 3.6 MB。
- 同音詞比 3 个就好。
- 句尾ê證據khah重（`rear_penalty: -8`）。

Tī開發集 150 句試算，網頁版約 29%，桌面版仝款 150 句約 36%。下載量kan-na桌面版ê三分之一左右。

## beh按怎用

- **Windows（小狼毫）、macOS（鼠鬚管）、Android（Trime）**：官方ê librime 已經內建 octagram，裝寫台文就有。
- **Linux**：安裝腳本揣無外掛，ē問你beh安裝無。Debian／Ubuntu 是 `librime-plugin-octagram`，Fedora 是 `librime-octagram`，Arch ê librime 本身就有。
- **無外掛**：寫台文照常ē使，kan-na組句ê時無看前後文，就是以早ê做法。

## 參考

- librime-octagram：<https://github.com/lotem/librime-octagram>
- 寫台文研究與資料來源：[組句搭配表](/guide.html#/research)
- 國教院語料引用：Liao, Y.-F. (2022). TAT_MOE Corpus [2022]. Ministry of Education. (Available online at https://tggl.naer.edu.tw. Retrieved on 2026-12-15)。論文：Taiwanese Across Taiwan Corpus And Its Applications。原始檔照申請條款無公開，專案kan-na出貨統計結果。
