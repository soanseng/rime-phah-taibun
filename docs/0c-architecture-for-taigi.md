# 靈犀注音 0C 的架構，用在台語輸入可以加強什麼

- 日期：2026-12-21　基準：`main` @ `e2f84af`（寫台文 1.0.4）
- 範圍：**只談台語**（`phah_taibun` 方案）。華語注音不在本文範圍。
- 來源：[0c-biggo/0c-ime](https://github.com/0c-biggo/0c-ime)（淺層 clone，讀 `core/native/README.md`、`data/README.md`、`models/README.md`、`platforms/neural/qsel/README.md`、`CHANGELOG.md`）、[D512 技術報告繁中版](https://0c.biggo.com/research/d512/reading/)、[選字技術](https://0c.biggo.com/technology/)、HF [`Funmula/0c-sequence-d512`](https://huggingface.co/Funmula/0c-sequence-d512)。
- 標記：〔推論〕＝我的判斷，沒驗證。〔待量測〕＝要先量才能決策。沒標的是讀原始碼或實測得到的事實。

---

## 0. 結論

1. **0C 的架構是「統計引擎出 N-best，小型 Transformer 用前文重排，差距夠大才換，逾時就退回統計」。** 統計引擎單獨 76.9%，加重排 86.0%（6,000 例封存測試，一半是困難同音短詞）。這個分層正好對應寫台文現在的結構：`script_translator` ＋ octagram 就是統計層。
2. **最直接對應台語的是「聲調可省略」。** 0C 把「沒打聲調」當成一個合法的輸入值（tone id 0），整個模型針對它訓練；0C 實測 RIME 省調整句全對 72–78%，0C 84%（50 句，華語）。寫台文的主要用法就是省調輸入，而台語調類比華語多。這是神經重排最可能有收益的地方〔推論〕。
3. **台語沒有足夠資料從零訓練。** 我們所有句子語料合計約 7.0M 音節；0C 的預訓練語料是 12.45 億漢字，差約 180 倍。0C 自己的曝光量實驗顯示：訓練量只有約 906 萬個輸出單位（它的 1 倍）時，純神經模型**輸給**統計引擎。我們的總量和那個 1 倍在同一個數量級。所以台語只能走「融合＋門檻」，不能取代統計引擎，而且要想辦法借華語權重或做資料擴充。
4. **在訓練任何模型之前，先做三個便宜的實驗**（§6 第 0、1 階段）：
   - 量 N-best 涵蓋率：正確答案在 librime 前 8 名的比例。低於某個數字，重排救不了。
   - 把評測改成 0C 的「修正／錯誤覆寫」兩個數字，並加困難同音短詞分層。
   - 試開 `translator/contextual_suggestions`，讓 octagram 看上一句。這是零程式碼的前文模型。
5. **自建引擎（Rust 等）現在不划算，結論和先前一致，但理由改成台語的：** 方案價值在多種輸出模式（漢羅、全羅 × TL/POJ）、漢羅規則、24 個 Lua 模組與資料，桌面使用者也跑 librime。只有重排被「候選涵蓋率」或「有成本的讀音格」擋住時才重新評估。
6. **授權限制：** 0C 程式碼是 AGPL-3.0，我們是 MIT，不能抄；只能參考設計。D512 權重是 MIT，但只會華語。**我們若自己訓練模型，只能用可再散佈的語料**，不然模型不能出貨（`scripts/build_grammar.py` 開頭就是這麼處理非商用來源：「NC sources … are not read: the .gram ships everywhere」）。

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

1. **借華語權重。** 台語漢字與華語漢字重疊很高，D512（MIT）已學過漢字上下文。但是：
   - HF 上只有 ONNX，沒有 PyTorch checkpoint，也沒有訓練程式。要微調得先把 ONNX 權重轉回可訓練格式〔可行性未驗證〕。
   - 它的讀音表是 416 個注音基底；台語要換成 TL 音節基底與聲調 id，等於換掉輸入嵌入層。
   - 詞彙分布不同（台語詞序、助詞、漢羅混寫）。借權重的收益未知〔待量測〕。
2. **擴充語料。** 台語羅馬字文本（教會公報、台文通訊、台語維基）可能有；授權逐一確認。語料能否再散佈決定模型能否出貨（§0 第 6 點）。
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

---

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
