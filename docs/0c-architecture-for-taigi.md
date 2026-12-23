# 靈犀注音 0C 的架構，用在台語輸入可以加強什麼

- 日期：2026-12-21　基準：`main` @ `e2f84af`（寫台文 1.0.4）
- 範圍：**只談台語**（`phah_taibun` 方案）。華語注音不在本文範圍。
- 來源：[0c-biggo/0c-ime](https://github.com/0c-biggo/0c-ime)（淺層 clone，讀 `core/native/README.md`、`data/README.md`、`models/README.md`、`platforms/neural/qsel/README.md`、`CHANGELOG.md`）、[D512 技術報告繁中版](https://0c.biggo.com/research/d512/reading/)、[選字技術](https://0c.biggo.com/technology/)、HF [`Funmula/0c-sequence-d512`](https://huggingface.co/Funmula/0c-sequence-d512)。
- 延伸來源（§8，同日補）：[陽明交大 SARC 人工智慧語音研發中心](https://sites.google.com/nycu.edu.tw/sarc/home)（Corpora、Literatures、Demonstrations、TAT_S2ST_Benchmark 頁）、Hugging Face API（`models?search=`／`datasets?search=` 查 taigi、hokkien、taiwanese、nan-tw、formospeech）、各 dataset／model card。
- 標記：〔推論〕＝我的判斷，沒驗證。〔待量測〕＝要先量才能決策。〔待確認〕＝授權或內容沒查到原文。沒標的是讀原始碼、網頁原文或實測得到的事實。

---

## 0. 結論

1. **0C 的架構是「統計引擎出 N-best，小型 Transformer 用前文重排，差距夠大才換，逾時就退回統計」。** 統計引擎單獨 76.9%，加重排 86.0%（6,000 例封存測試，一半是困難同音短詞）。這個分層正好對應寫台文現在的結構：`script_translator` ＋ octagram 就是統計層。
2. **最直接對應台語的是「聲調可省略」。** 0C 把「沒打聲調」當成一個合法的輸入值（tone id 0），整個模型針對它訓練；0C 實測 RIME 省調整句全對 72–78%，0C 84%（50 句，華語）。寫台文的主要用法就是省調輸入，而台語調類比華語多。這是神經重排最可能有收益的地方〔推論〕。
3. **台語沒有足夠資料從零訓練。** 我們所有句子語料合計約 7.0M 音節；0C 的預訓練語料是 12.45 億漢字，差約 180 倍。0C 自己的曝光量實驗顯示：訓練量只有約 906 萬個輸出單位（它的 1 倍）時，純神經模型**輸給**統計引擎。我們的總量和那個 1 倍在同一個數量級。所以台語只能走「融合＋門檻」，不能取代統計引擎，而且要想辦法借華語權重或做資料擴充。
4. **在訓練任何模型之前，先做三個便宜的實驗**（§6 第 0、1 階段）：
   - 量 N-best 涵蓋率：正確答案在 librime 前 8 名的比例。低於某個數字，重排救不了。
   - 把評測改成 0C 的「修正／錯誤覆寫」兩個數字，並加困難同音短詞分層。
   - 試開 `translator/contextual_suggestions`，讓 octagram 看上一句。這是零程式碼的前文模型。
5. **自建引擎（Rust 等）現在不划算，結論和先前一致，但理由改成台語的：** 方案價值在多種輸出模式（漢羅、全羅 × TL/POJ）、漢羅規則、25 個 Lua 模組與資料，桌面使用者也跑 librime。只有重排被「候選涵蓋率」或「有成本的讀音格」擋住時才重新評估。
6. **授權限制：** 0C 程式碼是 AGPL-3.0，我們是 MIT，不能抄；只能參考設計。D512 權重是 MIT，但只會華語。**我們若自己訓練模型，只能用可再散佈的語料**，不然模型不能出貨（`scripts/build_grammar.py` 開頭就是這麼處理非商用來源：「NC sources … are not read: the .gram ships everywhere」）。
7. **延伸來源（§8）：** 現成的台語 LLM（SARC-Taigi-LLM 12B／27B、Taigi-Llama-2 7B／13B）太大，不能放進輸入法。授權也擋住「蒸餾成小模型再出貨」這條路。它們的用途是**離線參考**：量「前文訊號對台語有沒有用」的一個實測點（不是上限，換模型或提示可能不同）。可出貨的新語料大宗：LLM 合成的 300 萬句全漢字（CC BY 4.0，有品質問題，要先抽樣量）。台語維基 POJ（CC BY-SA）〔待確認〕：CC BY-SA 對模型權重的效力沒有定論，格式也只有羅馬字。另外多一個評測集：TAT_S2ST（漢羅＋數字調台羅，CC BY-NC，只能評測）。

---

## 1. 0C 的架構（只列和台語有關的部分）

```mermaid
flowchart TD
    K["按鍵"] --> L["詞圖：每個位置多個讀音假設，各有成本"]
    L --> V["統計解碼 unigram/bigram 內插＋Viterbi，beam 8"]
    D["已確認前文 ≤64 字"] -.-> V
    D -.-> T
    V --> N["N-best 前 8 條整句"]
    N --> T{"Transformer 重排<br/>log P(候選 | 前文, 讀音)"}
    T -->|"s_E + w·ℓθ，差距 > τ 才換"| P["個人學習"]
    T -.->|"逾時 100 ms／字表外／模型缺"| F["統計首選"]
    F --> P
```

| 元件 | 0C 的做法（出處） | 對台語的意義 |
|---|---|---|
| 讀音假設 | 每個輸入位置是「讀音＋成本」的列：許氏同鍵 0.7、模糊音 1.2、省調展開五聲成本 0（`core/native/README.md`） | 台語的省調、腔口差異、文白異讀都可以放進同一種結構。librime 的 `fuzz`／`abbrev` 只有固定懲罰（見 §3.2） |
| 統計層前文 | 組字開頭用已確認前文的末詞，權重 0.1 | 對應 octagram 的 `contextual_suggestions`（§3.2） |
| 神經重排 | 因果 decoder 8 層、寬 512、32.6M 參數，輸入 `[BOS] 前文 [SEP] 讀音×n [OUT] 候選`，輸出 log P；只對統計層前 8 名評分 | 見 §2、§4 |
| 融合 | `fused = s_E + w·ℓ`，`w`、`τ` 在校準集用網格搜尋。公開版 w=2、τ=0，**換引擎要重校準** | 我們的引擎分數尺度是 librime 的，要自己校準 |
| 聲調選填 | 字表有「聲調未知」= id 0；訓練含「完整聲調／部分聲調／全無」三種任務；輕聲字尾（ㄅㄚ、ㄇㄚ…10 個）另外同時評分輕聲版本，取較高者，懲罰 4.0 | 台語：省調輸入、輕聲（`--`）字尾可以照辦 |
| 失敗退回 | 逾時 100 ms 丟棄遲到結果；字表外字元整案退回統計首選；supervisor 重啟：一般失敗冷卻 3 秒，缺檔 10 分鐘，每小時最多重啟 30 次 | 任何台語重排外掛都要有同樣的退路，因為桌面使用者可能沒有外掛 |
| 評測 | 事前凍結；「修正」與「錯誤覆寫」分開計；困難同音短例分層；文件群組 bootstrap | §5 |

D512 的訓練配方（報告第 4 章）可以直接當台語模型的藍本：從零預訓練，兩個任務各半損失（純文字續寫；前文＋讀音→文字），80% 例子有前文，目標長度 2–4 字與 5–32 字各半；排序微調用 listwise softmax 加 0.1 倍字元交叉熵，只要 512 步；融合係數訓練時固定 0.1，上線前再校準。

---

## 2. 台語可以加強的地方（依預期收益排序）

### 2.1 省調輸入的整句選字（最大）〔推論〕

寫台文的賣點之一就是聲調可省略（`AGENTS.md`：「POJ/TL 雙拼音系統模糊輸入（不用選系統、聲調可省略）」）。省調時同一串按鍵對應很多詞，需要前後文才選得對。

現況證據：`tests/fixtures/naer_typing_baseline.json` 的國教院 held-out（TL 無調連打，漢字）：

| 指標 | TL | POJ |
|---|---|---|
| 整句漢字首選全對 `*_han` | 36.2% | 35.8% |
| 全羅輸出整句讀音全對 `*_roman` | 42.2% | 41.8% |
| 詞界斷詞 F1 `*_seg` | 49.5% | 47.4% |

（eligible 1,771 句，held-out 2,568 句。）**這些不能和 0C 的 86% 比：** 0C 是「目標片段」全對，一半是 2–4 字詞；我們是整句全對，句子平均長得多。要比必須用同一個切法（§5）。

### 2.2 用前一句決定同音詞

兩條路：

- **零成本：** `translator/contextual_suggestions: true` 讓 octagram 用上屏文字當前文（§3.2）。台語方案目前沒開。
- **神經：** 0C 的消融實驗（報告 5.4）：拿掉前文，困難短例的增益幾乎消失，錯誤覆寫增加一倍。前文才是短詞選字的主要依據。

### 2.3 讀音也是要選的（文白異讀、同字多音）

0C 只選字；台語輸出同時包含讀音（全羅、漢羅註解），讀音錯了也算錯（`*_roman` 指標）。實測確認：整句候選的實際讀音可以從引擎拿到，包含省調時引擎代選的聲調（§3.3）。所以重排模型可以把「字＋讀音」當成一個單位評分，這比 0C 多一個維度。`phah_taibun_homograph.lua` 目前用查表提示文白，這是規則，沒有前後文。

### 2.4 漢羅還是羅馬字的選擇

台語輸出有漢羅（依 LKK 用字規範）與全羅兩種。目前用 `hanlo_rules.yaml` 的規則決定每個詞寫漢字或羅馬字。0C 沒有對應功能。可行的做法是把「這個詞寫漢字還是羅馬字」當成另一個候選維度，由同一個重排器評分〔推論，優先度低：規則已經涵蓋大部分，且規範性資料來源不是語料機率〕。

### 2.5 輕聲

0C 對 10 個語氣助詞的末尾音節同時用輕聲版與原調版評分，取高者。台語已有 `lighttone_rules.json`（111 條）與 `phah_taibun_lighttone.lua`。若做重排，輕聲（`--`）可以當成「讀音特徵」進模型，不需要另外規則〔推論〕。

### 2.6 資料品質工具

0C 的詞庫維護做法，寫台文已有對應物，可以補強：

| 0C | 寫台文現有 | 可借的 |
|---|---|---|
| `rejected.tsv`：審過、不收的讀音，匯入時不會再加回來 | `scripts/orthography_overrides.tsv`、`naer_lexicon_review.tsv` | 讓「審過拒絕」的詞條機器可讀，匯入時自動過濾；`roadmap.md` 的「字典已知怪詞條」清單可以直接進這份 |
| `corrections.tsv`：不能成詞的錯音 | `repair_bare_syllables.py`、`audit_syllable_mismatch.py` | 同左 |
| `reachability.tsv`：使用者回報「打不出來」的詞，永不刪除 | 無 | 加一份，每次重建字典都跑，等於回歸測試 |
| `grade`（primary／common／attested），罕見讀音降權：`-attested-mass 3e-06` | 無明確分級 | 防止罕用讀音搶走常用字首位。0C 在 0.2.16 與 0.2.17 兩次因此踩雷（CC-CEDICT 的冷僻讀音推翻常用詞） |
| 單音節省調排序用「含詞內用量的字頻」 | `phah_taibun_toneless.lua` 無調整詞優先 | 比較兩種單字排序法〔待量測〕 |

### 2.7 個人學習的踩雷清單

0C 的 `CHANGELOG.md` 記錄的教訓，寫台文的 `phah_taibun_learn.lua`（記（漢字,讀音）成對次數、有界加成＋衰減）值得逐項對照：

- 學習計數被記到詞的「最常見讀音」→ 改成按實際讀音分層（0.2.17）。台語多音字多，風險更高。
- 罕見讀音因為常用字被學習而搶走首位 → 加上限（0.2.16）。
- 只有英文的送出（例如密碼）不學習，另有 Shift＋Delete 忘記（0.2.14）。
- 手選才建立跨日偏好；同一個自動修正被拒絕兩次就不再套用；片語第二次出現才晉升。

### 2.8 數字前後的用字

0C 從語料統計「數字前後常見的字」（216 巷、共 3 項、3 比 2），外殼只送「游標前是不是數字」一個位元。台語有量詞與數字搭配（一 kiánn、三 tè）〔推論，量詞表資料未找〕。可以用 lua filter 做，資料從現有語料統計。

---

## 3. 實際確認過的 librime 事實

讀的版本：`rime-trime-taigi` 的 `app/src/main/jni/librime`（`56737cd2`）、`librime-octagram`（`bd12863`）、`librime-lua`。

### 3.1 候選來源

`ScriptTranslation::MakeSentences` 可以一次產生多個整句（`gear/script_translator.cc:725`，用 `max_sentences_`、`sentence_cutoff_threshold_`）。這是取 N-best 的入口。〔 `max_sentences` 在 schema 的設定名稱與實際上限，待試〕

### 3.2 前文與修正

- `GetPrecedingText`：組字起點為 0 時取 `commit_history().latest_text()`（`gear/script_translator.cc:325`）。**受 `translator/contextual_suggestions` 控制，預設 false**（`gear/translator_commons.cc:121`）。`assets/shared/*.yaml` 與 `schema/*.yaml` 都沒設。→ 目前上屏後下一句不看前一句。
- `commit_history` 是 librime 自己的紀錄：只記它上屏的字與可印 ASCII 鍵，收到 BackSpace 或 Enter 全清。它**不是**輸入框游標前的文字。
- octagram 查詢取前文最後 `collocation_max_length - 1` 個字（預設 4，所以最多 3 字）。
- `speller/algebra` 的懲罰是常數：`fuzz` 與 `abbrev` 各 log(0.5)，`derive`／`xform` 無懲罰（`algo/calculus.cc:14-16`）。內建鄰鍵修正 `enable_correction` 一律 log(0.01)（`algo/syllabifier.cc:29`），使用 QWERTY 鄰鍵表（`dict/corrector.cc:19`）。
- 注意：`rime-phah-taibun-correction` worktree 內已有一份未提交的 `exp_correction.py`，在量 `enable_correction` 對台語打字的影響（NAER held-out，含注入鄰鍵錯字）。**我沒有跑它，也不知道結果；不要重做，直接接手。**

### 3.3 逐字讀音（真引擎實測）

整句候選的 `entry.code` 是引擎實際選用的音節序列。用 `tests/test_real_rime.py::_build_and_run` 加一個傾印 filter（附錄 A）在系統 librime＋lua＋octagram 上實測同一句：

| 輸入 | 整句候選 | `Memory:decode(entry.code)` | `spans().vertices` |
|---|---|---|---|
| `tse-tsu-iau-si-tsiu-tsing-tso-sing-e`（無調） | 債主猶是酒精造成的 | `tse3,tsu2,iau2,si7,tsiu2,tsing1,tso7,sing5,e5` | `0,4,8,12,15,20,26,30,35,36` |
| `tse1-tsu2-iau3-si7-tsiu2-tsing1-tso7-sing5-e5`（有調） | 這主猶是酒精造成的 | `tse1,tsu2,iau3,si7,…` | `0,5,10,15,19,25,32,37,43,45` |

- 省調時引擎代選的聲調（`tse3`、`iau2`）可以取到。
- 整句候選的 `comment` 是空字串（單詞候選才有 `[tse3 tsu2]`），所以取讀音要用 `entry.code`＋`decode`。
- 同一句省調時選成「債主猶是…」，有調時是「這主猶是…」：前後文才選得對的例子。〔單一例子〕
- **限制：** 用的是系統 librime，不是 Trime 內建版本；只看前 4 名；`raw` 類候選取不到 phrase，要略過。

---

## 4. 資料與模型：台語做得到嗎

### 4.1 量級比較

| | 0C | 寫台文（`data/*sentences*.txt`） |
|---|---|---|
| 預訓練文字 | 12.45 億漢字（新聞 9.3 億、財經論壇 3.1 億） | 約 7.0M 音節（nmtl 2.24M、pojbh 2.18M、ungian 1.84M、icorpus 0.70M、kipsutian 0.06M、900leku 0.01M、kok4hau7 0.003M；**未去重、含非商用來源、含羅馬字單邊檔**） |
| 規模比 | 1 | 約 1/180 |
| 0C 的「1 倍曝光」 | 約 906 萬輸出單位；此時純神經 62.6–63.2% **< 統計引擎 65.7%** | 同一個數量級 |
| 排序微調資料 | 短例 4,072＋長例 16,033，微調 512 步 | 可由 `naer_typing_bench` 同型的資料產生〔待量測〕 |

結論：從零預訓練不夠。曝光量曲線顯示約 4 倍以上才超過統計引擎，128 倍時領先 11 個百分點。

### 4.2 可能的出路（都需要實驗）

1. **借華語權重。** 台語漢字與華語漢字重疊很高，D512（MIT）已學過漢字上下文（現成的台語 LLM 見 §8.1、§8.4）。但是：
   - HF 上只有 ONNX，沒有 PyTorch checkpoint，也沒有訓練程式。要微調得先把 ONNX 權重轉回可訓練格式〔可行性未驗證〕。
   - 它的讀音表是 416 個注音基底；台語要換成 TL 音節基底與聲調 id，等於換掉輸入嵌入層。
   - 詞彙分布不同（台語詞序、助詞、漢羅混寫）。借權重的收益未知〔待量測〕。
2. **擴充語料。** 逐來源整理在 §8.2、§8.3。語料能否再散佈決定模型能否出貨（§0 第 6 點）。
3. **只做小模型＋嚴格融合門檻。** D384（19.8M 參數）在 0C 的實驗是可用規模。台語先試更小的，成功標準看 §5 的錯誤覆寫。
4. **合成資料。** 用現有詞典＋語法例句生成。品質風險高〔推論〕，優先度最低。

### 4.3 N-best 涵蓋率是上限

0C 的重排只在統計層前 8 名內選。若正確答案不在前 8 名，再好的模型也救不了。寫台文的候選來自 librime 單一路徑（整詞優先、`max_homophones: 7`、`collocation_penalty -4`），台語省調時組合數遠大於華語，涵蓋率可能偏低。**第 1 階段要先量這個數字。**

---

## 5. 評測：先改，再談模型

現有：`scripts/naer_typing_bench.py`（held-out 以 ID 雜湊分出，TL／POJ 各一份，漢字／漢羅／全羅／斷詞四種分數），基線 `tests/fixtures/naer_typing_baseline.json`。底子很好，缺的是 0C 學到的三件事：

1. **修正與錯誤覆寫分開計。** 對任何排序改動，計算「原本對、改後錯」和「原本錯、改後對」的句數。淨增益 = 修正 − 錯誤覆寫。使用者對錯誤覆寫特別有感，0C 第一輪校準用「錯誤覆寫不得超過基準的 90%」當條件。
2. **按難度分層。** 0C 的測試一半是「困難同音短詞」：同一個無調讀音在至少兩個文件群組對應至少兩個不同詞。自然短詞引擎本來就 97.6%，改善全部出現在困難短詞，只看總分會看不見。台語版可以用同一定義（讀音＝無調 TL 音節序列）。
3. **N-best 涵蓋率。** 同一份 held-out 在引擎取前 1／4／8／16 名各量一次「正確答案是否在內」。這決定重排的天花板。

資料來源要求：用 held-out（已有 `is_holdout`，語料統計不會看到它們），調參用另外切的 dev，不要在 test 上調 `w`、`τ`。0C 的做法是事前凍結規格與評分程式，只評一次；我們至少要把 dev／test 分開並寫進基線檔。

回歸案例：0C 的 `reachability.tsv`（使用者回報打不出來的詞永不刪）和 `field_cases.tsv`（含 `layer` 欄：讀音／學習／排序／解碼／字形／修正）。寫台文目前的 `test_real_rime*.py` 可以直接接。

---

## 6. 路線圖

每階段的成功標準沒達到，就不進下一階段。

### 第 0 階段：評測升級（資料與腳本，無模型）

- `naer_typing_bench` 加「修正／錯誤覆寫」與「困難同音短詞」分層；基線檔記錄 dev／test 切分。
- 加 `reachability` 回歸。
- 成功標準：一行指令輸出新格式報告；數字可重現；現行排序的基線已入庫。

### 第 1 階段：零程式碼／低成本實驗（量，不訓練）

- **N-best 涵蓋率**：用 §3.1 的 `max_sentences`＋§3.3 的傾印 filter，對 held-out 量前 1／4／8／16。
- `translator/contextual_suggestions: true`：量淨增益與錯誤覆寫。測試要含「連續兩句」的情境，單句 benchmark 看不出來。
- `enable_correction`：接手 `rime-phah-taibun-correction` 的實驗。
- 數字／量詞前後的 lua filter 小實驗〔視 §2.8 資料而定〕。
- 成功標準：每個實驗有淨增益區間（文件群組 bootstrap）；若涵蓋率前 8 名低於約 85%〔門檻是我的猜測，要看第 0 階段數字再訂〕，先改候選來源，不訓練模型。

### 第 2 階段：模型可行性（小規模離線，不進產品）

- 在離線腳本裡用 held-out 的 N-best 做「模型重排」模擬，不碰 librime。
- 先試最便宜的神經訊號：用語料訓練一個很小的前文字元語言模型，當作 octagram 之外的另一個分數，用 `w`、`τ` 融合，看能不能讓困難同音短詞的淨增益為正。
- 評估 §4.2 的借權重與擴充語料。
- **先取一個離線參考點（§8.4 第 1 點）：** 用 SARC-Taigi-LLM-12b 或 Taigi-Llama-2-7B 對 N-best 打分，量「該模型、該提示格式下」融合後的淨增益。這只是一個實測參考點，不是上限；不能單憑它決定訓不訓練自己的模型。
- 第二份評測集：TAT_S2ST dev／test（§8.1），檢查改進是否只對國教院一種文體有效。
- 成功標準：dev 上淨增益區間下界 > 0，且錯誤覆寫 ≤ 修正數的 1/3〔比例是我的猜測〕。**沒達到就停在這裡**，把資源放回資料（§2.6、§2.7）。

### 第 3 階段：librime 外掛（條件式）

- 一個 `Filter` 外掛：取涵蓋全部輸入的前 N 名，非同步評分，逾時沿用統計首選，字表外字元整案退回。
- 模型檔另外下載並核對 SHA-256。
- 平台限制：桌面使用者用的是發行版自帶的 librime（Debian 的 `librime-plugin-lua`／`octagram` 是獨立套件；Weasel、Squirrel 是各自的打包），外掛不會自動可用。**重排只能先在 `rime-trime-taigi` 自己的 APK 與網頁試拍提供**〔推論〕，其他平台維持統計路徑，這也是 0C 設計「模型缺就退回」的原因。
- 隱私：密碼欄、無痕不送前文、不評分。

### 第 4 階段（條件式）：自建解碼器

只有以下任一條成立才評估：

1. 第 1 階段證明候選涵蓋率是瓶頸，而 librime 的 `max_sentences` 無法改善。
2. 台語需要有成本的讀音格（省調展開、腔口差異、文白），且 `fuzz`／`abbrev` 的常數懲罰在評測裡造成大宗錯誤。
3. 要做觸控鄰鍵或九宮格，且 Trime 端展開與 librime 外掛都經原型證實不可行。

其中第 3 點是否成立，librime 內是否做得到，目前**未驗證**（`enable_correction` 已有等權重鄰鍵修正，是起點）。

---

## 7. 風險與未驗證

| # | 問題 | 怎麼確認 |
|---|---|---|
| 1 | N-best 涵蓋率（前 8 名含正解的比例） | 第 1 階段 |
| 2 | `contextual_suggestions` 對台語的實際效果；`commit_history` 的來源限制是否可由 Trime 補上輸入框前文 | 第 1 階段；讀 `librime_jni` |
| 3 | Trime 內建 librime 上 §3.3 的傾印是否同樣可行；`max_sentences` 設定名稱與上限 | 在 Trime debug build 上重跑附錄 A |
| 4 | 台語語料去重後的實際 token 數、各來源可再散佈性 | 逐來源審；`build_grammar.py` 已有 NC 排除邏輯可參考 |
| 5 | D512 ONNX 權重能否轉成可微調格式、借權重是否有用 | 小實驗 |
| 6 | `.gram` 與模型的總體積預算（目前 `.gram` 12.7 MB、predict db 0.8 MB） | 量 |
| 7 | 網頁試拍（`docs/try/`）能否跑 ONNX Runtime Web〔推論，未查〕 | 另開評估 |
| 8 | IMA 台語文學語料的「不得用於 AI 文字生成」：維護者判斷統計式候選排序（octagram、詞頻）不算，可用。17 個 repo 條款已逐一讀過（§8.2.1），全部相同。剩餘風險：(a) 條款要求標示作者，商用要通知並取得同意，**而本專案 MIT 出貨的 `.gram` 下游可商用**，這一點條款沒涵蓋，要問 IMA 或排除出貨檔；(b) **自訓的神經重排模型**會被視為 AI 模型，這個判斷不一定涵蓋它，訓練前要再確認 | 逐 repo 讀 README 條款；出貨時在授權表標示出處；神經模型訓練前寫信問 IMA |
| 9 | `tw-hokkien-seed-text` 合成句的用字與 LKK／教典的符合率 | 抽 1,000 句跑 `taigi-check`（§8.4 第 3 點） |
| 10 | HF `formospeech/tat_moe` 的句子和我們的 `data/naer` 是否同一批；TAT_S2ST 與 NAER held-out 是否重疊 | 比對文字雜湊 |
| 11 | 台語維基去掉機器人條目後的實際音節數 | 下載 dump 後量 |
| 12 | `aigrant/…POJ-Collection` 與現有 nmtl／iCorpus 的重疊，及底層文本授權 | 比對文字雜湊；查 card 與各文本出處 |

---

## 8. 延伸訓練源：SARC 與 Hugging Face

查詢日期：2026-12-21。下載數、筆數會變動。

SARC 是陽明交大廖元甫教授的實驗室。廖教授也是國教院 TAT_MOE 語料的計畫主持人，我們的 `data/naer` 和打字基準就是用這份語料（`AGENTS.md` 授權表）。

### 8.1 SARC 網站上的資源

| 資源 | 內容 | 授權 | 對寫台文 |
|---|---|---|---|
| TAT-Vol1～2、TAT-MOE（[Corpora 頁](https://sites.google.com/nycu.edu.tw/sarc/tw-nlai/corpora)） | 朗讀語音，附漢字＋台羅。TAT 各 100 小時 × 6 支麥克風，TAT-MOE 200 小時 × 6 | 經[中華民國計算語言學學會](https://www.aclclp.org.tw/use_mat.php#tat)申請；TAT-MOE 經 [tggl.naer.edu.tw](https://tggl.naer.edu.tw) | 已在用（TAT_MOE 文字檔）。HF 上有 gated 版 `formospeech/tat_moe`（訓練 72,909、驗證 10,763、測試 12,567 段）、`formospeech/tat_asr`（41,185／5,234／5,432）。段數是錄音段，不是不同句子〔待確認去重後句數〕 |
| [TAT_S2ST_Benchmark](https://sites.google.com/nycu.edu.tw/sarc/tat_s2st_benchmark) | Meta 和 SARC 做的台英語音翻譯評測集，取自 TAT-Vol1 的 dev 與 test。每筆有 `src_text_hanlo_tai`（漢羅）、`src_text_tailo`、`src_text_tailo_number_tone`、英文 | **CC BY-NC 4.0** | **只能評測，不能訓練出貨模型。** 欄位正好是我們打字基準需要的格式（漢羅＋數字調 TL），可以當第二份 held-out。它來自 TAT-Vol1，和 NAER（TAT_MOE）是不同錄音計畫〔重疊待確認，§7 #10〕 |
| [SARC-Taigi-LLM-12b／27b](https://huggingface.co/Speech-AI-Research-Center/SARC-Taigi-LLM-27b)（Highlights、Demonstrations 頁） | Gemma-3-it 的 QLoRA adapter。第 1 階段繼續預訓練：教典＋IMA 台語文學語料（§8.2）。第 2 階段 SFT：台語版 Alpaca＋科技大擂台訓練題。另有 GGUF 版 | `gemma`（Gemma Terms of Use） | 科技大擂台 2020 決賽 1,000 題閱讀測驗：12b 0.803 → 0.896，27b 0.862 → 0.926。這證明「借大模型權重＋少量台語繼續預訓練」有效，但 12B 以上太大，不能進輸入法。用途見 §8.4 |
| Demonstrations 頁的線上服務 | 台語斷詞（beta）、詞性標註（alpha，「not yet usable」）、華台客機器翻譯、台文剖析器（依教典分十大類詞性）。網址自 2026-01-01 改成 `*.ivoice.tw` | 頁面寫明「雛形系統、以現況提供、無保證、無後續支援」 | 不能當管線依賴。斷詞器可以手動拿來和我們的全羅詞界（`*_seg`）對照少量例子〔待量測〕 |
| [Literatures 頁](https://sites.google.com/nycu.edu.tw/sarc/tw-nlai/literatures) | 第 2 篇：Lai et al., “Construction of Large Language Models for Taigi and Hakka Using Transfer Learning”, O-COCOSDA 2024；第 4 篇：Liao et al., “Taiwanese across Taiwan corpus and its applications”, O-COCOSDA 2022（就是我們引用的 TAT_MOE 論文） | — | 第 2 篇和 §4.2 第 1 點「借權重」是同一個方向，值得讀它的資料量與遷移設定〔論文未讀〕 |

Demonstrations 頁也寫了台語 LLM 的早期版本：「用 IMA 語料跟教典例句，使用 LoRA 訓練……因為訓練語料太少，當然還有很多問題跟限制」。這和 §4.1 的結論一致：台語文字語料是瓶頸。

### 8.2 Hugging Face 上的台語文字資源

| 名稱 | 內容與規模 | 授權 | 能出貨？ | 用途 |
|---|---|---|---|---|
| [`IMA-Taiwan/ima-taiwanese-corpus-merged`](https://huggingface.co/datasets/IMA-Taiwan/ima-taiwanese-corpus-merged)＋16 個 `taigi-literature-*` | 台語漢字小說段落，每位作者一個 repo（例：胡長松 `ots` 5,260 段）。總集版「一次申請、持續更新」 | gated（人工審核）。`ots` 的條款：非商用 AI LLM 訓練與學術可用；商用要先通知並取得同意；**「may not be used for AI text generation」** | 維護者判斷可用（2026-12-21）：候選排序是演算法，不是 AI 文字生成。條件見 §7 #8 | SARC-Taigi-LLM 的主要語料。文學語體，和我們已有的 NMTL 相近。可用於 octagram 搭配表、詞頻等統計；神經重排模型是否仍算「AI」沒有被這個判斷涵蓋 |
| ↳ 各 repo 條款 | 見 §8.2.1：17 個 repo 條款全部相同 | | | |
| [`lianghsun/tw-hokkien-seed-text`](https://huggingface.co/datasets/lianghsun/tw-hokkien-seed-text) | **LLM 合成**的台語全漢字句約 300 萬條，每條 50–80 字（約 1.5–2.4 億字）。附領域、場景、腔口標籤 | CC BY 4.0，gated | 是（要標示出處） | 量最大的可出貨來源，比我們現有約 7.0M 音節多 20 倍以上。風險：合成文字，card 自己寫「用字選擇可能與特定地區慣用寫法有出入」，不適合代表真實台語。只能當預訓練暖身，不能進 octagram 或詞頻（§8.4 第 3 點） |
| [`Bohanlu/Taigi-Llama-2-*`](https://huggingface.co/Bohanlu/Taigi-Llama-2-7B)（7B／13B，Base、Translator、Chat） | 繁中 Llama-2 加 78 MB 台語網路語料（POJ、漢羅、漢字）繼續預訓練。Translator 可做 漢字／漢羅／POJ／華語／英語互譯（[論文 arXiv:2403.12024](https://arxiv.org/abs/2403.12024)） | 模型 CC BY-NC-SA 4.0；資料 CC BY-NC 4.0 | 否 | 離線參考（§8.4 第 1 點）。另有評測集 `Bohanlu/iCorpus-100`（iCorpus 平行句 100 句）與 `TAIDE-14-tasks-Hokkien`（140 題，CC BY-NC） |
| [`atenglens/taiwanese_english_translation`](https://huggingface.co/datasets/atenglens/taiwanese_english_translation) | 聖經逐節台英對照，台語是「National Taiwanese Bible Quan Luo」全羅本 | card 沒寫〔待確認〕 | 待確認 | 全羅文本，可練「讀音序列」模型（§8.4 第 4 點）。聖經語體偏古 |
| `formospeech/yttd_taigi_trs`、`ntnu-speech-ai/yttd_taigi_trs` | 台語 YouTube 影片逐字稿（1 萬到 10 萬筆） | gated，card 沒寫授權〔待確認〕 | 待確認 | 少數**口語**文字來源，現有語料大多是書面語。內容格式待看 |
| `sarahwei/Taiwanese-Minnan-Example-Sentences`、`-Sutiau` | 教育部辭典例句與詞條的再包裝 | CC BY-NC-SA 4.0 | 否 | 不需要。我們直接用教典原檔（`KipSutianDataMirror`） |
| `TaigiSpeech/TaigiSpeech` | 長照、智慧家庭的語音指令意圖資料（1K–10K 筆） | CC BY 4.0 | 是 | 量小、領域窄，價值低 |
| [`aigrant/Taiwanese-Chinese_characters-POJ-Collection`](https://huggingface.co/datasets/aigrant/Taiwanese-Chinese_characters-POJ-Collection) | `src/` 44 個 JSON，共約 100 MB（HF API 列檔）。檔名是民間文學集、小說等（`台南縣民間文學集.json`、`出外人生.json`…）。抽看 1 檔：每句有 `segmentation`（詞切分，`先生/拜揖`）與 `pos`（詞性標記） | card 標 MIT；底下文本的原作者授權沒寫〔待確認〕 | 待確認 | **有詞切分標註**，可當全羅詞界（`*_seg` 49.5%）的外部金標，或 `build_wordlist.py` 詞界證據的對照。先比對是否和我們已有的 nmtl／iCorpus 重複〔待量測〕 |

#### 8.2.1 IMA 17 個 repo 的條款（2026-12-21 逐一讀 README 與 API）

`IMA-Taiwan/taigi-literature-<代碼>`，全部 `gated: manual`、card `license: cc`，Licensing 段落逐字相同：「Creative Commons (CC) by name；welcome for use in non-commercial AI LLM training projects and academic projects；Commercial projects may use it upon notification and approval；All usage must be restricted, and it may not be used for AI text generation。」只有 `manlajo` 的措辭略不同（“academic research”），意思一樣。

| 代碼 | 作者／內容 | 筆數（段） |
|---|---|---|
| `ots` | 胡長松，小說 | 5,260 |
| `kkh` | 高嘉徽，小說 | 125 |
| `ljk` | 林瑞崐，論文 | 579 |
| `abt` | 洪明道，小說 | 389 |
| `tks` | 陳金順，小說 | 2,591 |
| `olbt` | 王羅蜜多，小說 | 617 |
| `tsk` | 陳秀枝，詩 | 84 |
| `sslts` | 小城綾子，小說 | 443 |
| `manlajo` | Manlajo 的**翻譯**（魯賓遜漂流記、老人與海、俳句、笑話等） | 8,490 |
| `asts` | 洪淑昭，劇本、小說（有譯者欄） | 2,494 |
| `achiak` | 廖張皭，散文 | 609 |
| `ngkh` | 吳嘉芬，論文 | 980 |
| `ttshs` | 張青松，小說 | 240 |
| `pikh` | 方耀乾，文學作品 | 3,585 |
| `khg` | 康原，小說 | 377 |
| `lgs` | 賴玉絲，小說 | 190 |
| `llb` | 林央敏，小說 | 1,827 |
| 合計 | | **28,880 段** |

觀察：

1. **條款一致，所以一次判斷涵蓋 17 個。** 但「by name」要求標示作者，授權表要列 17 位作者與譯者。
2. **量不算小（2026-12-21 實測，修正先前「很小」的說法）：** 28,880 段含約 329 萬個漢字（另有約 10% 拉丁字母，漢羅混寫），比 NMTL 的 207 萬個漢字還多。與 NMTL 的重疊：用「去掉所有非漢字字元、取 12 字連續片段」的方法，IMA 約 298 萬個片段中只有 8 個出現在 NMTL。**這只是此正規化方法下的匹配率，不能證明沒有重複**：NMTL 是漢羅夾拉丁詞，IMA 若寫成全漢字，同一作品刪掉拉丁字後的漢字序列仍會不同；異體字、異寫、跨文字系統（羅馬字 vs 漢字）的重複都不會被抓到〔待量測：改用作者／書名比對，或把 NMTL 羅馬字轉漢字後再比〕。但它只有漢字（漢羅），**沒有逐詞切分的羅馬字**。`build_grammar.py` 靠「漢字＋逐詞切分羅馬字」對齊才能算詞界搭配（見該檔開頭 1–4 步），所以 IMA 不能直接餵搭配表；只能用字典自動轉讀音與切詞，而該檔對 `roman.json` 的註解已指出這會強化字典自己的切法。可行用途：漢字層級的字頻或字元 n-gram（給 §2.1 的省調神經／字元模型），或當 `*_han` 之外的漢羅評測文本。
3. **商用條件和 MIT 出貨衝突。** 條款允許「非商用 AI LLM 訓練與學術」，商用要通知並核准。我們的 `.gram` 隨 MIT 套件出貨，下游任何人可商用。要不是問 IMA 取得書面同意（含再散佈），就是這批語料只做離線評測或不出貨的實驗，不進 `build_grammar.py` 的出貨輸入。這和現有做法一致（NC 來源「are not read」）。
4. **`manlajo` 是翻譯作品**，原作者（海明威、笛福等）另有權利，條款只涵蓋譯者；出貨前更需要確認。

語音模型（Whisper、wav2vec2、TTS 等，數十個）跳過：輸入法用不到。有一個例外值得記：語音辨識的轉寫結果日後可以變成口語文字來源，但要先解決錯字污染〔推論，優先度低〕。

### 8.3 HF 以外、還沒用的文字來源

| 來源 | 規模 | 授權 | 註記 |
|---|---|---|---|
| [台語維基百科](https://zh-min-nan.wikipedia.org)（POJ 全羅） | 434,804 條目，搜尋索引 27.2M 詞（siteinfo API，2026-12-21） | CC BY-SA 4.0 | 很多是機器人產生的短條目（地名、物種），去重後的量待量（§7 #11）。只有羅馬字、沒有漢字，所以不能直接訓練「讀音→漢字」。CC BY-SA 下模型權重算不算衍生著作沒有定論〔推論〕 |
| Taiwanese-Corpus GitHub 組織還沒接的 repo | — | 大多沒標授權（GitHub API `license` 為空） | 名稱看起來有用的：`Pakhelke-1916_Taiwanese-Bible`（巴克禮聖經，POJ）、`Tai-Hua-Khah-Lan-Ku`（台華較難句對照）、`Ungian_2005_guliau-supin`、`internet_corpus`、`zh-min-nan-backups`。**內容都沒讀**，授權要逐一問 |
| ACLCLP 的 TAT-Vol1～2 文字 | TAT 轉寫 | 學會授權，通常不能再散佈〔待確認條款〕 | 只能評測或訓練不出貨的研究模型 |

### 8.4 對路線圖的影響

1. **大模型當離線參考，不當產品。** 0C 的重排器是 32.6M 參數，SARC-Taigi-LLM 是 12B／27B，差 400 倍以上。在第 2 階段，可以讓它對 held-out 的 N-best 打 log P，再用 §5 的「修正／錯誤覆寫」算淨增益。**這個數字只代表「該模型、該提示格式、該融合方式」的實測結果，不是上限**：換別的模型（含 Taigi-Llama-2）、換提示（前文怎麼放、漢字或漢羅）、或用更多資料微調，結果都可能不同。用法：至少試兩個模型，數字只用來判斷「前文訊號對台語有沒有用」；模型過小或不足的結論要等自己訓練的小模型也試過才下。只用來量，結果不出貨，所以 NC 或 Gemma 條款不擋〔推論，研究用途仍要看各條款〕。
2. **不能蒸餾後出貨。** Gemma Terms of Use 1.1(e) 的「Model Derivatives」明文包含「distillation methods that use … synthetic data Outputs by Gemma for training that model」。所以用 SARC-Taigi-LLM 的輸出訓練小模型，小模型也受 Gemma 條款約束，和 MIT 出貨衝突。Taigi-Llama-2 是 NC-SA，同樣不行。可出貨的小模型只能用 §8.2 標「是」的語料（台語維基仍〔待確認〕）加我們自己的可散佈語料訓練。
3. **合成語料要先過用字檢查。** `tw-hokkien-seed-text` 是唯一能讓量級接近 0C 的來源，約 0C 預訓練量的 1/5～1/8。但它是 LLM 寫的，用字錯誤會變成模型的先驗，和我們「LKK 第一、教典第二」的用字立場衝突（`AGENTS.md` 用字優先順序）。先抽 1,000 句，跑 `agent/taigi-check` 的 `check --style hanji`，量誤用率；再決定只做預訓練暖身，還是整份不用。**不能進 octagram、詞頻、predict**，這些會直接改變候選排序。
4. **全羅文本可以練讀音模型。** 台語維基與全羅聖經沒有漢字，但 §2.1（省調時補聲調）和 §2.3（讀音選擇）需要的正是「音節序列的上下文機率」。這可以做成一個只看 TL 音節的小模型（輸入無調音節，輸出聲調），完全不碰漢字。POJ 用 `scripts/tl_poj_convert.py` 轉成 TL〔推論：這條路對省調的幫助要量〕。
5. **評測集多兩份。** TAT_S2ST（漢羅＋數字調 TL）和 iCorpus-100 都只能評測。用途是檢查改進是否只對 NAER 一種文體有效。要寫進基線檔，並和 NAER held-out 做重疊比對（§7 #10）。
6. **對外聯絡。** SARC 同時是 NAER 語料、IMA 語料與 SARC-Taigi-LLM 的源頭。可以一次詢問：(a) IMA 語料用在神經重排模型（統計式排序已由維護者判斷可用）的授權；(b) Lai et al. 2024 的遷移設定與資料量；(c) 斷詞器有沒有離線版本。這三件都由維護者決定，不是技術問題。

## 9. 每鍵延遲實測（2026-12-21）

工具：`scripts/bench_keystroke.py`（`--per-filter` 逐個拿掉一個 filter）。同一字典與搭配表，系統 librime＋librime-lua＋octagram，8 核桌機，每按鍵量 `process_key`＋`get_context`，10 句（免調與有調）× 30 輪 = 10,050 個按鍵。

| 方案 | 平均 (ms) | p95 (ms) |
|---|---|---|
| 純 librime（拿掉全部 Lua） | 0.46 | 1.00 |
| ＋Lua processors | 0.51 | 1.11 |
| ＋Lua translator（`phah_taibun_menus`） | 0.93 | 1.66 |
| 全部（出貨設定） | **7.15** | **10.05** |

逐個拿掉 filter 後的平均（拿掉越多降越多＝該 filter 越貴；不可相加，因為 filter 吃的候選數會互相影響）：

| 拿掉 | 平均 (ms) | 降低 |
|---|---|---|
| `homograph` | 5.28 | 1.87 |
| `filter`（核心漢羅轉換） | 5.52 | 1.63 |
| `long_word` | 5.57 | 1.58 |
| `lighttone` | 6.10 | 1.05 |
| `recommend` | 6.40 | 0.75 |
| `roman_mode`、`lookup` | 6.70、6.73 | 約 0.45 |
| `emoji_slot`、`toneless`、`learn`、`reverse_format`、`origin` | 6.88–7.09 | ≤ 0.27 |

結論：解碼（librime C++）佔不到 7%；**約 6.2 ms 在 filter**，其中前五個佔大半。不是 Lua translator（約 0.4 ms）。限制：只量桌機，沒量手機（Trime）；只量 10 句；每項只跑一次。

### 9.1 結果：每鍵 7.0 → 3.8 ms（−46%），第一頁候選逐字不變

同一台桌機、同一份 10 句 × 8 輪（2,680 個按鍵）交錯 A/B：優化前 6.97／7.02 ms，優化後 3.71／3.83 ms。用 `BENCH_DUMP` 比對 335 個按鍵的第一頁候選（文字加註解），前後逐字相同；`tests/test_real_rime.py` 130 個真引擎測試、`tests/test_real_rime_articles.py` 讀文章棘輪、其餘約 1,100 個單元測試都過。

**真正的大頭：Lua 堆愈大，每鍵愈慢。** 實測：在 Lua 狀態裡多放 5 MB 的閒置表（沒有任何程式碼會讀它），每鍵多 7 ms，約每 MB +1.4 ms。librime-lua 內部會頻繁走過整個 Lua 堆（機制我沒查到原始碼，只由行為確認；`collectgarbage("stop")` 與調整 GC 參數都無效，所以不是一般的增量回收步）。這解釋了先前所有「單看 filter 程式碼找不到熱點」的矛盾：

- 把 `homograph` 的資料載入（3,600 行，拆成表約 0.9 MB）拿掉、其他一切不變，每鍵少 1.7 ms，即使 filter 本身一行都沒跑到。
- 逐個加入 filter 的端到端邊際成本（ms）：`lighttone` 0.19、`toneless` 0.45、`roman_mode` 0.07、`filter` 1.16、`lookup` 0、`recommend` 0.44、`learn` 0.18、`long_word` 0.85、`homograph` 1.83。其中 `filter`、`recommend`、`homograph` 的大部分是它們帶進來的資料表，不是程式碼。

撤回：先前報的「`long_word` 緩衝造成上游多處理 4 倍候選是主因」只對了一半（拉得多確實有成本，但不是大頭）；「filter 內部各函式每鍵 45 μs」來自不可靠的計時，已撤回；以輸入為鍵的記憶（memoization）看似讓 filter 自己的時間降了約 27%，但整體沒有可量測的改善，而且會讓堆愈用愈大（每個快取上限 20,000 筆，足以抵銷好處），已全部移除。

實際改動（皆保持輸出不變）：

| 改動 | 效果 |
|---|---|
| `homograph_hints.txt` 只保留原文一個字串，查到才拆該字的行，結果記憶（上限 4,096 筆）（`phah_taibun_data.lua`） | 6.4 → 4.8 ms |
| `phah_taibun_symbols`、`phah_taibun_emoji_menu`（資料約 1 MB）不再在 `rime.lua` 預載，改由 `phah_taibun_menus` 在第一次按 `` ` `` 才 `require` | 4.8 → 3.8 ms |
| 九個 filter 合成一個 `phah_taibun_chain`（`lua/phah_taibun_chain.lua`，在 Lua 內用 coroutine 串起，各 stage 的 `init`／`func` 一行未改） | 單獨看無可量測差異（6.5 vs 6.5–6.9），但去掉 8 次 C++↔Lua 邊界與每個 filter 每鍵的固定開銷，並讓之後資料搬動的效果不被這些開銷蓋住；順序與惰性由 `tests/test_lua_chain.py` 釘住 |
| `lighttone` 先檢查註解是否有第二個音節再拆字；`filter` 的 `utf8_len` 改用內建 `utf8.len`，少一次 `gsub` | 各約 0.1 ms，在雜訊邊緣 |

仍未做、可再追的方向（照預期效益）：

1. 其餘常駐資料：`hanlo_rules`（約 0.4 MB）、`phah_taibun_input` 載入的 `data` 模組內各表、`moe700`、LKK 表，改成單一字串＋按需拆解；每 100 KB 約 0.14 ms。
2. 全羅模式才用到的 `phah_taibun.wordlist`（約 3 MB）、`hoabun_map`（約 8.8 MB）：只在需要時載入；載入後每鍵就多 4–16 ms（以上面 1.4 ms/MB 估），值得量一次全羅模式。這兩項我只量了堆大小，沒量全羅模式的每鍵延遲。
3. 量 Trime（手機）上的堆大小與延遲；本次全部是桌機。
4. 縮小 `long_word` 的 50 筆緩衝：會改第一頁候選（見先前 §9.1 舊版：LKK 羅馬字單音節候選的排位），需要維護者決定。

## 10. 第 0～2 階段實測（2026-12-22）

本節數字取代 §5、§6 的推測。句資料是國教院 held-out（沒進詞頻與搭配表）；信賴區間是「連號 50 個 ID 為一群」的 bootstrap 95%。「修正／錯誤覆寫」＝改動後變對／變錯的題數。

### 10.0 結論

| 階段 | 判定 | 一句話 |
|---|---|---|
| 0 評測 | 完成 | `scripts/ranking_bench.py`；兩次輸出逐位元組相同 |
| 1 `contextual_suggestions` | **不通過** | 短詞變好，整句不顯著，2 個 real-engine 測試退步 |
| 1 `enable_correction` | **不通過** | 正確輸入變差 1 pp |
| 1 追加：語料機率候選模型 | 指標通過，**5 個測試退步**，需維護者決定 | 整句首選 36.1% → 54.6% |
| 2 字元三元模型重排 | 通過（剛好在線上） | 整句首選 +3.6 pp（test +4.1） |
| 2 詞三元模型重排 | 通過 | 整句首選 +2.5 pp（test +2.1） |
| 2 Taigi-Llama-2-7B 重排 | 通過 | 整句首選再 +17～19 pp（離線參考，不能出貨） |

第 3 階段（librime 外掛）與第 4 階段（自建解碼器）依目標排除，沒做。

### 10.1 第 0 階段：評測

```bash
uv run python scripts/ranking_bench.py report --input data/naer/apply-template.xlsx
uv run python scripts/ranking_bench.py compare --input … --patch '{…}' [--context] [--typos] [--schema-dir DIR]
```

- 三層：`clause`（整句免調一次打完）、`short`（困難同音短詞）、`word`（其他 2–4 音節詞）。
- dev／test 切分寫在 `tests/fixtures/ranking_baseline.json`：test 是 `naer_typing_bench` 的最後測試集 600 列；dev 是其餘 held-out。和訓練句全文相同的句剔除。
- 順手修掉一個 bug：filter 合併成 `phah_taibun_chain` 後，`learning_off_patch` 沒有關掉學習，NAER 棘輪一直開著學習在跑。已修，棘輪重跑通過（基線數字不變）。

### 10.2 第 1 階段

涵蓋率（正解在前 N 名，dev）：

| 層 | n | 出貨（librime 1.13）top1 | 出貨＋1.17 `max_sentences` top4／8／16 | 候選模型 1.17 top1／4／16 |
|---|---|---|---|---|
| clause | 1135 | 36.1% | 48.3／53.7／58.8% | 54.2／67.1／78.3% |
| short | 199 | 60.8% | 86.4／91.5／94.5% | 73.4／92.0／94.5% |
| word | 2752 | 85.2% | 92.9／94.2／94.4% | 91.2／94.6／95.8% |

- librime 1.13（Debian）沒有 `max_sentences`：整句只有 1 個候選。重排要 1.17（自建於 `~/.cache/phah-taibun/librime-new`）。
- 整句正解在前 8 名的比例，出貨模型只有 53.7%，低於 §6 猜的 85% 門檻。所以先改候選來源（下面的候選模型），再做重排。

設定實驗（dev，對出貨排序的淨增益，pp）：

| 設定 | clause | short | word |
|---|---|---|---|
| `contextual_suggestions`（兩爿都有前文） | −0.44 [−1.23, +0.36] | +7.04 [+2.54, +11.82] | +1.49 [+0.72, +2.21] |
| `enable_correction`，正確輸入 | −1.06 [−1.70, −0.46] | 0 | −0.36 [−0.60, −0.15] |
| `enable_correction`，每題注入一個鄰鍵錯字 | +0.62 [+0.18, +1.14] | +1.00 [0.00, +2.55] | +1.67 [+1.22, +2.16] |

- `contextual_suggestions` 單獨開：`test_lo_reading_keeps_hanzi_selectable`、`test_bare_syllable_poisoning_repaired` 失敗。
- `enable_correction`：有錯字時頭名仍只有 1～2%，好處太小，代價是正確輸入變差。不開。

#### 候選模型（`scripts/build_language_weights.py`）

診斷：出貨的字典權重很平（中位數約 7,000），搭配值是 ln(次數)，功能詞等於算兩次，單字接單字（我欲、佇咧）因 `weak_collocation_penalty` 幾乎沒算。只調 `grammar/*` 參數最多 +0.79 pp。

改法（librime、octagram 一行不改）：

1. 字典權重改成語料詞機率 P(詞)。
2. 搭配表值改成 `ln P(後詞開頭|前文) / P(後詞開頭)`，只收正值。
3. 每詞固定懲罰 −6.3（`collocation`／`non_collocation`／`weak_collocation_penalty` 三者同值），`max_homophones: 30`。
4. 語料用字先換成字典推薦用字；字對字的換法要有用例證據（新字在國教院訓練句出現次數 ≥ 舊字 10 倍），修掉「佮→甲」「母→拇」之類的誤換。
5. 照教育部用字寫的語料（國教院訓練部分、教典例句、課本、900 例句、讀文章）加重 12 倍。

結果（`--min-count 2`，搭配表 9.2 MB，出貨 12.7 MB；加 `contextual_suggestions`）：

| 層 | dev 淨增益 | test 淨增益（只跑一次） |
|---|---|---|
| clause | +18.50 [+15.70, +21.42]（36.1→54.6%） | +14.90 [+11.30, +18.79]（34.9→49.8%） |
| short | +12.56 [+6.06, +18.75] | +4.35 [**−2.88**, +11.86] |
| word | +6.00 [+4.88, +7.14] | +5.12 [+3.68, +6.62] |

退步（出貨前要逐個處理，所以**沒有改 `schema/`**）：完整版搭配表加 `contextual_suggestions` 時 `tests/test_real_rime.py` 有 5 個失敗：

- `test_homograph_candidate_names_its_other_reading`
- `test_bare_syllable_poisoning_repaired`（`ah` 首頁看不到 `鴨`）
- `test_mixed_hanlo_word_gets_full_width_period`（`á無` → `仔無`）
- `test_emoji_candidates_follow_the_first_word_candidates`（第 3 候選換字）
- `test_grammar_function_word_first_candidate[grammar_word_bo_beh_ka]`（`無欲共` → `無欲給`）

限制：

- 上面的失敗清單是用完整版（`min-count 1`）量的；`min-count 2` 版沒跑測試。
- 每鍵延遲 3.54 → 4.08 ms（完整版量測；`min-count 2` 版未量）。
- Trime、網頁試拍、Windows、macOS 都沒測。

重現：

```bash
uv run python scripts/build_language_weights.py --data-dir data --output-dir /tmp/cand --min-count 2
uv run python scripts/ranking_bench.py compare --input data/naer/apply-template.xlsx \
  --schema-dir /tmp/cand --context --patch '{"translator/contextual_suggestions":true}'
```

### 10.3 第 2 階段：重排

輸入是真引擎（librime 1.17＋候選模型）的前 32 名整句；只重排逐字對得上音節的全漢字候選。`w` 只在 dev 選。

| 模型 | w | dev 修正／覆寫 | dev 淨增益 | test 修正／覆寫 | test 淨增益 |
|---|---|---|---|---|---|
| 字元三元 | 0.4 | 61／20 | +3.61 [+2.04, +5.25]（54.2→57.8%） | 39／15 | +4.11 [+1.55, +6.62]（50.9→55.0%） |
| 詞三元 | 0.2 | 38／10 | +2.47 [+1.38, +3.62]（54.2→56.7%） | 19／7 | +2.06 [+0.37, +3.71] |
| Taigi-Llama-2-7B | 0.8 | 213／19 | +17.09 [+14.73, +19.57]（54.2→71.3%） | 121／11 | +18.84 [+15.23, +22.57]（50.9→69.7%） |

- 通過條件（dev）：淨增益下界 > 0，且錯誤覆寫 ≤ 修正的 1/3。字元模型 w=0.4 剛好在線上（20/61）；w=0.8 淨增益差不多但覆寫比例超過。test 上字元模型的比例是 15/39，超過 1/3：這個邊際判定不穩。
- **更正（2026-12-22 同日）：** 初版本表的詞三元數字（dev +0.97、test +1.88）無效。`build_candidate` 回傳的訓練句是 `Word` 字串，查表全部落空，模型退化成舊字典權重。初版也沒做指定的字元模型。修正後重跑；詞三元因此在 test 上算了第二次。
- **前文消融（dev，w=0.8）：** 拿掉前一句，LLM 淨增益 +17.09 → +14.89 pp。**大部分收益來自句內的語言知識，前一句只佔約 2 pp。** 這和 0C 的華語消融（前文是主要來源）不同；原因之一可能是這裡的整句本身就長。
- oracle（正解在候選內）dev 82.6%，LLM 71.3%。剩下的 11 pp 要更好的模型，另外 17 pp 要更好的候選。
- LLM 是 7B、CC BY-NC-SA，只能當量測工具：不能出貨、不能蒸餾。國教院的句是否在它的訓練語料裡，沒有查。
- `scripts/rerank_sim.py` 不加 `--nbest` 時用自己的解碼器模擬引擎，和真引擎差約 9 pp，只當粗估，上表不用它。

```bash
uv run python scripts/rerank_sim.py --data-dir data --nbest real-nbest.jsonl --model char --export llm-in.jsonl --weights 0.4
uv run python scripts/rerank_sim.py --data-dir data --nbest real-nbest.jsonl --model tri --weights 0.2
python scripts/score_llm.py --model Bohanlu/Taigi-Llama-2-7B llm-in.jsonl llm-scores.jsonl   # GPU 機器
uv run python scripts/rerank_sim.py --data-dir data --nbest real-nbest.jsonl --model scores:llm-scores.jsonl --weights 0.8
```

### 10.4 候選模型上線（2026-12-22）

維護者決定上線精簡版（`min-count 2`）。`build_all.py` Step 11c 產生；`schema/` 已換。

上線前修掉三個轉換造成的真錯（原 5 個失敗測試之中 2 個、加上修的過程新發現的）：

| 症狀 | 原因 | 修法 |
|---|---|---|
| `á無` 變 `仔無` | 語料沒見過的詞典詞權重只剩幾十，輸給高頻單字硬湊 | 抬到最佳拆法之上（長詞不敗） |
| `無欲共` 變 `無欲給` | 非推薦寫法的整詞 | 壓到拆法之下 |
| `矣未`→`猶未`、`按呢會使無`→`會使--無` | 取整數平手；輕聲詞條高過本詞 | 同讀音內保序取整；輕聲沿用本詞上限 |

其餘 3 個是名次依詞頻改變（`銅`、`鴨` 在第二頁、`子` 換成 `裡`），測試改成只驗原契約。

| librime 1.13 | 舊 | 新 |
|---|---|---|
| 整句首選 dev／test | 36.1／34.9% | 55.2／50.7% |
| 2–4 音節詞 dev | 85.2% | 90.8% |
| 無 octagram 整句 dev | 22.7% | 38.2% |
| 每鍵延遲（平均） | 3.45～3.62 ms | 3.79～3.80 ms |
| 搭配表 | 12.7 MB | 9.2 MB |

網頁試拍同步更新：整句 dev 30.6 → 45.8%，搭配表 3.6 → 1.9 MB。上文 §10.0～§10.2 的數字是上線前的量測，部分跑在 librime 1.17。

未量：Trime（手機）、Windows、macOS、瀏覽器內的延遲。

### 10.5 可出貨的重排模型（2026-12-22）

基準改成剛上線的排序（librime 1.17、真引擎前 32 名）：dev 首選 54.5%、test 50.9%；正解在候選內 dev 82.7%。兩個模型都只用可出貨語料訓練（`scripts/train_rank_lm.py`；47.8 萬句、318 萬字，國教院 held-out 不在內）。`w` 只在 dev 選，test 各跑一次。

| 模型 | 授權 | 參數 | dev 淨增益（前 32／8／4 名） | test 淨增益（前 32） |
|---|---|---|---|---|
| 字元三元（對照） | — | — | +3.3 | +4.3 |
| 字元 Transformer 4.4M | 自訓 | 4.4M | +4.0／3.9／3.7（w=0.4） | 未跑 |
| 字元 Transformer 12.5M | 自訓 | 12.5M | +5.0／4.8／4.2（w=0.4） | +7.4 [+4.9, +9.9] |
| Qwen2.5-0.5B 微調 | Apache-2.0 | 494M | +11.4／10.5／9.6（w=1.0） | +13.0 [+9.9, +16.1] |

CPU 延遲（spark 的 Cortex-X925，PyTorch int8，沒做前綴共用；每次重排一次，手機會更慢〔推論〕）：

| 模型 | 前 8 名，1／4 執行緒 |
|---|---|
| 字元 4.4M | 23／13 ms |
| 字元 12.5M | 40／23 ms |
| Qwen 0.5B | 526／297 ms |

結論：

- **可以做。** 可出貨模型在現行排序上再加 5～13 pp。Qwen 的收益不能直接用（太慢、約 500 MB），但它是 Apache-2.0，可以當老師蒸餾小模型，授權乾淨。
- **限制在執行期。** 重排需要多個整句候選（`max_sentences`，librime ≥1.17.0）。Debian 13（1.13.1）、Weasel 0.18.0（1.13.1）、Squirrel 1.1.2（1.16.0）都沒有。2026-12-23 查：Arch 1.19、Debian 13 backports 1.18、Ubuntu 26.10 1.17 已經有，但外掛只在自編的 1.17 上試過，沒有安裝腳本；目前只有 Trime APK（1.17）接好。
- **做法（建議順序）：**
  1. 蒸餾／改進小模型：用微調 Qwen 給訓練句的 N-best 打分，讓字元模型學排序（0C 的排序微調），目標是前 8 名 dev ≥ +8 pp。
  2. Trime：librime C++ filter 外掛，載入 int8 權重（自寫前向，不加 ONNX Runtime 依賴〔推論：4～6 層 decoder 可行〕），只重排前 8 名，超過 100 ms 就丟棄（0C 同作法）。
  3. 網頁版：引擎升到 1.17 後同一個外掛編成 wasm。
  4. 桌面：Arch、Debian backports 可以先試；Windows、macOS 等 Weasel、Squirrel 帶 1.17。

模型檔在 spark `~/taigi-rank/`（char-s、char-m、qwen）。

### 10.6 重排接進輸入法（2026-12-22～23）

- 外掛 `packaging/librime-phah-rank`（`phah_rank_filter`）：int8 字元 Transformer 4.4M、純 C++ 前向、KV 快取沿用前綴；和 PyTorch fp32 對 dev 候選比對，log P 平均差 0.08、98.7% 首選相同。`max_sentences: 32` 讓引擎多出整句，外掛重排前 8 名、只留 1 句；模型缺檔或超過 100 ms 照引擎順序。
- 真引擎（librime 1.17）：整句首選 dev 54.5 → 58.7%、test 50.9 → 57.9%；2–4 音節詞不退步。桌面單核每鍵平均 3.4 → 14.8 ms（p95 36 ms）。ARM Cortex-A725 上每次重排（前 8 名）約 36 ms。
- Android：`build_trime_package.py --apk-assets` 把模型和設定寫進方案；`rime-trime-taigi` 分支 `feat/sentence-rank` 掛外掛。API 28 模擬器打 `tsit-pun-kho-pun-u-tsap-ji-kho` 得「這本課本有十二課」（引擎原本是「一本…」）。模擬器比實機慢很多，100 ms 時限內算不完，驗證時把 `budget_ms` 設 0。
- 未驗證：實機延遲（時限是否夠用）、arm64 以外的 ABI 行為。

### 10.7 下一步（需維護者決定）

1. **實機試用 Trime `feat/sentence-rank`**，看 100 ms 時限在你的手機上是否夠（超時 logcat 會出現一次 `phah_rank: over ... budget`）。APK 增加模型 4.6 MB 和外掛。

### 10.8 1.2.0：Windows、Linux 的 Transformer 版（2026-12-23）

- Windows：`windows.yml` 用 MSVC 建 librime 1.18.0＋lua、octagram、predict、phah_rank 合一的 `rime.dll`（4.16 MB）。runner 實測：基本版裝起來 → Transformer 版把小狼毫 0.17.4 升到 0.18.0、換引擎，「一本課本」變「這本課本」、「因兜」變「𪜶兜」→ 解除安裝換回原檔。安裝檔 26.4／31.9 MB。
- 過程修掉的既有 bug：`Start-Process` 使 `/deploy` 尾端多空格，小狼毫開「選擇方案」視窗卡住。
- Linux：`install.sh` 在 librime ≥1.17 時編外掛；Debian 13 backports（1.18）、Arch（1.19）容器實測。
- macOS：Squirrel 1.1.2 是 librime 1.16，不支援。

## 附錄 A：傾印 filter（僅供驗證）

```lua
local M = {}
function M.init(env)
  env.mem = Memory(env.engine, env.engine.schema, "translator")
end
function M.func(input, env)
  for cand in input:iter() do
    local ok, line = pcall(function()
      local ph = cand:get_genuine():to_phrase() or error("not phrase")
      local syl = env.mem:decode(ph.entry.code)
      return cand:get_genuine().type .. "|" .. cand.text .. "|syl=" .. table.concat(syl, ",")
        .. "|verts=" .. table.concat(ph:spans().vertices, ",")
    end)
    -- 把 line 寫到檔案或 log
    yield(cand)
  end
end
return M
```

接法：測試 harness 的 `custom_patch` 傳 `{"patch": {"engine/filters/@before 0": "lua_filter@*dump"}}`，`extra_files={"lua/dump.lua": path}`。

## 附錄 B：0C 原始碼閱讀索引

| 主題 | 路徑（0c-ime repo） |
|---|---|
| 引擎總說明 | `core/native/README.md` |
| 解碼、讀音格 | `core/native/decode.h`、`decode.c`、`nbest.c` |
| 神經重排接點 | `core/native/rerank.h`、`rerank.c`、`neural.h` |
| 模糊音自動修正門檻 | `core/native/fuzzy.c` |
| 個人學習 | `core/native/personal.h`、`personal.c`、`learn.c` |
| 數字前後 | `core/native/predict.c`、`data/lm/number-context.tsv` |
| 詞庫維護 | `data/README.md`、`data/lexicon/{rejected,corrections,reachability}.tsv` |
| 模型與 manifest | `models/README.md`、`models/upstream/select/manifest.json` |
| 評測與回歸案例 | `cmd/0c-eval`、`cmd/0c-context-eval`、`testdata/cases/README.md` |
| 踩雷紀錄 | `CHANGELOG.md` 0.2.13–0.2.19 |
| 授權 | `legal/README.md`（程式碼 AGPL-3.0-only；詞庫 CC BY-SA 等；權重 MIT） |

## 附錄 C：§8 查詢指令

```bash
# HF 搜尋（換 search 關鍵字：taigi、hokkien、taiwanese、nan-tw）
curl -sf "https://huggingface.co/api/datasets?search=taigi&limit=40&sort=downloads" | jq -r '.[] | "\(.id)\t\(.downloads)"'
# 單一 dataset 的授權與 gated 狀態
curl -sf "https://huggingface.co/api/datasets/IMA-Taiwan/taigi-literature-ots" | jq '{license: .cardData.license, gated}'
# card 原文
curl -sfL "https://huggingface.co/datasets/lianghsun/tw-hokkien-seed-text/resolve/main/README.md"
# 台語維基規模
curl -sf "https://zh-min-nan.wikipedia.org/w/api.php?action=query&meta=siteinfo&siprop=statistics&format=json" | jq .query.statistics
```
