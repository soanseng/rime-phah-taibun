---
name: taigi-check
description: 檢查佮修正台語文（台灣閩南語；漢羅、台羅 TL、白話字 POJ）——拼寫、音節、連字符、教育部推薦用字／LKK 用字、華語直譯佮華語句式，嘛會當漢羅⇄羅馬字轉換。Use when writing, proofreading, or fixing Taiwanese Hokkien (台語/台文/Tâi-gí/Taigi) in Markdown, Word (DOCX), PPTX, social media posts, or agent-generated text, or converting between Han-Lo and romanization.
---

# 台文檢查（寫台文 taigi-check）

規則佮詞典佮 <https://taigi.anatomind.com/check/> 寫作檢查頁仝一份。
工具是 `scripts/taigi.mjs`（Node 20.19+／22.12+ 抑是 Bun；無外部相依）。
詞典含非商用授權（CC BY-NC-SA）來源，限非商業用途；逐來源授權見 repo（離線包內）的 `LICENSE`。
規則佮詞典：離線包（`site/` 資料夾）直接用包內的；若無，頭一擺執行會對網站下載（約 10 MB）到 `~/.cache/taigi-check/`，一工上濟更新一擺；`--refresh` 強制更新。

## 指令

```bash
T=<this skill dir>/scripts/taigi.mjs
node $T check FILE            # 列問題：FILE:行:欄 [分類] 說明 → 建議
node $T check FILE --json     # JSON：line, col, start, end, cat, text, msg, fix?
node $T fix FILE --cats spelling,hanji          # 輸出套用建議的全文（--write 寫回）
echo '我欲去食飯' | node $T roman               # 漢羅 → 台羅＋白話字
echo 'Guá beh khì tsia̍h-pn̄g' | node $T han     # 羅馬字 → 漢羅（實驗性）
```

**寫法 `--style`**：照使用者講的揀；無講就照文件本底的寫法，猶是無法度判斷才用預設 hanji。

| 使用者講 | `--style` | 檢查標準 |
|---|---|---|
| 漢字、教育部用字（預設） | `hanji` | 教育部推薦用字 |
| 漢羅、混寫、LKK、李江却 | `hanlo` | LKK 漢羅用字（虛詞等寫羅馬字） |
| 全羅、台羅、TL | `tl` | 羅馬字統一台羅；漢字建議改做台羅 |
| 白話字、POJ、教會羅馬字 | `poj` | 羅馬字統一白話字；漢字建議改做白話字 |

其他選項：`--md`（`.md` 自動：略過程式碼、網址、HTML）；`--mode moe|lkk`、`--target tl|poj` 會當單獨蓋過 style 的預設。

分類（`cat`）：style 寫法（全羅）、spelling 拼寫、syllable 音節、hyphen 連字符、hanji 用字、calque 華語直譯／輕聲、
hoabun 華語用字、grammar 華語句式、legacy 舊式寫法（提醒，毋是錯）。
全羅的 `style` 建議用詞典預設讀音，說明內底有列多音字的其他讀音：照上下文揀，莫一律用預設。

## 做法

1. **Markdown／純文字**：`check` 看清單 → 判斷 → 用 edit 逐條改，抑是 `fix --cats …` 套用。
2. **PPTX**（愛有 `officecli`）：
   - `officecli view deck.pptx text` 提文字（逐張投影片），寫入暫存檔或 stdin 予 `check`。
   - 修改用 `officecli set deck.pptx '/slide[N]' --find '<原文>' --replace '<改好>'`：保留字型格式。
     find 字串愛夠長、會當唯一對著（包含前後幾字），莫干焦一个字（「要」會共全張投影片的「要」攏換掉）。
   - 改了後閣 `view text` ＋ `check` 一擺確認。
3. **Word（.docx）**（愛有 `officecli`）：
   - `officecli view doc.docx text` 逐段提文字（`[/body/p[...]] 內文`），檢查文字部分。
   - 修改用 `officecli set doc.docx /body --find '<原文>' --replace '<改好>'`，仝款愛用夠長、唯一的 find 字串。
   - 表格、頁首頁尾 `view text` 可能無列出：使用者有提著就用 `officecli get`／`query` 揣。
4. **社群發文**（FB、IG、Threads、X…）：直接 `check` 文字（stdin 抑是 MCP `taigi_check`）。
   網址、email、@帳號自動略過；`#hashtag` 照常檢查，英文抑是大小寫混合的 hashtag（#TaiGi）出現 `syllable` 就略過。
   發文較短，建議逐條列予使用者揀，莫靜靜仔全部套用。
5. **家己生成台文**（文章、簡報、Word、發文草稿攏仝款）：寫好先 `check`，修到無 spelling／syllable／hanji 問題才交出去；
   `grammar`／`calque`／`hoabun` 留落來的，佇回覆內底講明是刁故意的。

## 台語能力小考（使用者想知影你的台語有偌好）

使用者講「考你的台語」「先測台語能力」，抑是想知影會當偌信任你寫的台文：

1. `node $T quiz`（每種 5 題；`--n 10` 加題；`--seed X` 固定題目，會當佮別个 agent 比）。
2. **用你家己的智識作答**：毋通用 `check`／`fix`／`roman`／`han`，毋通讀快取抑是 `site/` 的資料檔，若無分數就無意義。
3. 答案寫入暫存檔 `{"quiz_id":"…","answers":{"h1":"…","r1":"…","c1":"…"}}`，`node $T quiz --score 檔案` 改分。
4. 共總分、兩種有評分的題、「建議」原文報予使用者，莫家己美化；了後寫台文就照建議用工具（例：標音低分就一律用 `roman`）。
5. `h` 華語→台語**無評分**：共逐題你的答案、教典參考答案佮規則提示列予使用者判斷。
   毋通講你的台語翻譯「可信」「大致無問題」：規則看袂出意思著毋著。

三種題：`r` 漢字→台羅（音節正確率）、`c` 台羅→漢字（字正確率）有評分，總分是這兩項平均；`h` 華語→台語漢字干焦列參考。標準答案是教典例句。

## 判斷原則

- `spelling`、`hyphen`、`hanji` 的 `fix` 是機械替換，大部分會當直接採用；`legacy` 干焦提醒，毋免改。
- `grammar`、`calque`、`hoabun` 是華語痕跡的提醒，有時陣有 `fix`，愛看上下文：引用、專有名詞、刁故意寫華語的，莫改。
- `syllable` 會共英文詞（see、and、API）當做拍毋著的音節：英文、程式名、人名就略過。
- 毋通家己改寫法：使用者文件已經用漢羅抑是全羅，就照伊的標準揀 `--style`。
- `han` 轉出來的同音詞（例：si 是/時/死）愛檢查；`roman` 出現 `⟨字⟩` 表示詞典查無，愛人工標讀音。
- 回報使用者：改幾條、略過啥物（佮理由）。

## MCP

仝款的功能嘛有 stdio MCP server：`node scripts/mcp.mjs`（工具 `taigi_check`（參數 `style` 仝頂面）、`taigi_convert`、`taigi_quiz`／`taigi_quiz_score`）。
