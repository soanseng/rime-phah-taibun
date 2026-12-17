# PLAN.md — rime-phah-taibun 拍台文 技術規劃

## 1. 專案定位

### 目標使用者
「會講台語但不太會打台文」的人。他們可能：
- 不確定拼音怎麼拼（POJ 和 TL 分不清楚）
- 不想花力氣打聲調
- 不知道哪些詞該寫漢字、哪些該寫羅馬字
- 想要一邊打字一邊學台語讀音

### 核心體驗
```
使用者打 gua beh khi tshit tho
→ 候選區顯示：我 beh 去 tshit-thô [guá beh khì tshit-thô]
→ 確認是想要的意思
→ 送出漢羅混寫：我 beh 去 tshit-thô
```

不需要打聲調、不需要分辨 POJ/TL、不需要知道漢羅規則，輸入法全部幫你處理。

## 2. Phase 0：準備階段 — 外部資源下載

所有外部資源下載到 `data/` 目錄下，此目錄列入 `.gitignore`，不進 repo。

### 2-0a. 下載腳本

**腳本**: `scripts/download_resources.sh`

一鍵下載 18 個資源（17 個 GitHub repo + 1 個 Google Sheets CSV），移除 `.git` 目錄（只取檔案不留歷史）。

```bash
chmod +x scripts/download_resources.sh
./scripts/download_resources.sh
```

下載清單（共 18 個資源）：

| # | repo | 用途簡述 |
|---|------|---------|
| 1 | ChhoeTaigi/ChhoeTaigiDatabase | 主字典：9 本辭典 CSV |
| 2 | glll4678/rime-taigi | 參考 schema 結構、方言碼 |
| 3 | ryanwuson/rime-liur | **Lua 模組移植來源**：查碼、符號、日期、說明、萬用字元 |
| 4 | YuRen-tw/rime-taigi-tps | 參考方音符號字典 |
| 5 | ButTaiwan/taigivs | 字咍字型 IVS（Phase 2） |
| 6 | Taiwanese-Corpus/hue7jip8 | 語料清單、詞頻路徑指引 |
| 8 | i3thuan5/khin1siann1-hun1sik4 | **詞頻書寫規範**，分詞邏輯參考 |
| 11 | LKK 用字表 (Google Sheets CSV) | **漢羅轉換規則核心**（自動從 pubhtml 下載 CSV） |
| 12 | Taiwanese-Corpus/Ungian_2009_KIPsupin | 楊允言詞頻資料（教育部字詞頻調查） |
| 13 | i3thuan5/tai5-uan5_gian5-gi2_kang1-ku7 | 意傳臺灣言語工具原始碼（音標轉換） |
| 14 | ChhoeTaigi/KipSutianDataMirror | 教育部台語辭典鏡像（ODS + 音檔），CC BY-ND 3.0 |
| 15 | i3thuan5/KeSi | POJ↔TL 轉換 Python 工具（MIT），輕量版 |
| 16 | Taiwanese-Corpus/icorpus_ka1_han3-ji7 | **iCorpus 臺華平行新聞語料**，可算真實詞頻 |
| 17 | Taiwanese-Corpus/nmtl_2006_dadwt | **台語漢羅及全羅文學 2,169 篇**，漢羅書寫慣例黃金參考 |
| 18 | Taiwanese-Corpus/moe_minkalaok | 閩南語卡拉OK正字字表，教育部用字規範參考 |
| 19 | Taiwanese-Corpus/Khin-hoan_2010_pojbh | 白話字文獻館（歷史 POJ 語料） |
| 20 | ChhoeTaigi/Kam-Ui-lim_1913_Kam-Ji-tian | 甘字典 CSV 原始版（CC BY-NC-SA） |

另需手動處理：
1. **意傳臺灣言語工具**：`uv add tai5-uan5_gian5-gi2_kang1-ku7`
2. **芫荽字體**（ChhoeTaigi/iansui）：建議安裝以獲得最佳台文顯示效果

### 2-0b. 各資源用途對照

| 目錄 | 來源 | 用途 | Phase |
|------|------|------|-------|
| `data/ChhoeTaigiDatabase/` | ChhoeTaigi/ChhoeTaigiDatabase | **主要字典來源**：9 本辭典 CSV，共 353K 筆 | 1 |
| `data/rime-taigi-glll4678/` | glll4678/rime-taigi | 參考現有 schema 結構（speller algebra、方言碼 EI/EE/OO）、字典格式 | 1 |
| `data/rime-liur/` | ryanwuson/rime-liur | **Lua 模組直接移植**：查碼→查讀音、符號選單、按鍵說明、日期時間。93.7% Lua，模組化設計清晰 | 1 |
| `data/rime-taigi-tps/` | YuRen-tw/rime-taigi-tps | 參考方音符號鍵盤配置、字典格式 | 1 |
| `data/taigivs/` | ButTaiwan/taigivs | 字咍字型 IVS 對照表（`readings/` 資料夾）、漢字→讀音映射 | 2 |
| `data/Taiwanese-Corpus-hue7jip8/` | Taiwanese-Corpus/hue7jip8 | 語料庫匯入清單、楊允言詞頻研究的路徑指引 | 2 |
| ~~`data/rime-taigi-ithuan/`~~ | ~~i3thuan5/rime-taigi~~ | ❌ repo 已刪除 | — |
| ~~`data/rime_taigi_poj_hanlo/`~~ | ~~i3thuan5/rime_taigi_poj_hanlo~~ | ❌ repo 已刪除 | — |
| `data/khin1siann1-hun1sik4/` | i3thuan5/khin1siann1-hun1sik4 | **詞頻書寫規範**：分詞邏輯、輕聲處理規則，計算詞頻的前處理參考 | 1 |
| `data/lkk_yongji.csv` | 李江却基金會 Google Sheets | **漢羅轉換規則核心**（自動從 pubhtml 下載 CSV） | 1 |
| `data/lkk_suji.csv` | 李江却基金會 Google Sheets | LKK 數字用法規範（自動下載） | 1 |
| `data/Ungian_2009_KIPsupin/` | Taiwanese-Corpus/Ungian_2009_KIPsupin | 楊允言教育部詞頻調查 | 2 |
| `data/tai5-uan5_gian5-gi2_kang1-ku7/` | i3thuan5/tai5-uan5_gian5-gi2_kang1-ku7 | 意傳臺灣言語工具原始碼，音標轉換參考 | 1 |
| `data/KipSutianDataMirror/` | ChhoeTaigi/KipSutianDataMirror | 教育部台語辭典鏡像（ODS + 音檔），CC BY-ND 3.0 | 1 |
| `data/KeSi/` | i3thuan5/KeSi | POJ↔TL 轉換 Python 工具（MIT），輕量版 | 1 |
| `data/icorpus_ka1_han3-ji7/` | Taiwanese-Corpus/icorpus_ka1_han3-ji7 | **iCorpus 臺華平行新聞語料**，真實詞頻來源 | 1 |
| `data/nmtl_2006_dadwt/` | Taiwanese-Corpus/nmtl_2006_dadwt | **台語漢羅及全羅文學 2,169 篇**，漢羅書寫慣例黃金參考 | 1 |
| `data/moe_minkalaok/` | Taiwanese-Corpus/moe_minkalaok | 閩南語卡拉OK正字字表，教育部用字規範參考 | 1 |
| `data/Khin-hoan_2010_pojbh/` | Taiwanese-Corpus/Khin-hoan_2010_pojbh | 白話字文獻館（歷史 POJ 語料） | 2 |
| `data/Kam-Ui-lim_1913_Kam-Ji-tian/` | ChhoeTaigi/Kam-Ui-lim_1913_Kam-Ji-tian | 甘字典 CSV 原始版（CC BY-NC-SA） | 2 |

### 2-0c. 主字典收錄狀態

| 類型 | 資料來源 | 是否直接進主字典 | 說明 |
|------|----------|------------------|------|
| 辭典詞目 | ChhoeTaigiDatabase 9 本 CSV | 是 | `convert_chhoetaigi.py` 轉成 `phah_taibun.dict.yaml` |
| 辭典詞目 | KipSutianDataMirror `kautian.ods` / `kautian.csv` | 是 | 保留原始漢字/漢羅候選，另補 TL 與 POJ 全羅候選 |
| 人工增補 | Taigi-Input-method-dictionary-supplement | 條件式 | data 內存在時由 `build_all.py` append 進主字典；缺檔則跳過 |
| 衍生詞條 | 輕聲規則 + 語料詞頻 | 是，衍生 | `build_lighttone_entries.py` 產生輕聲候選並 append |
| 衍生詞條 | bigram phrases | 是，衍生 | 有達門檻的新雙字詞時 append；本次建置產生 0 筆 |
| 規則資料 | LKK 用字表、LKK 數字用法、MOE 700 字 | 否 | 產生漢羅轉換規則、數字用法、推薦用字標記，不是字典候選來源 |
| 詞頻語料 | iCorpus、Ungian、康軒、900 例句、NMTL、KipSutian 例句、白話字文獻 | 否，除衍生詞條 | 用於權重、輕聲、bigram；原文語料不逐筆進主字典 |
| 參考程式/方案 | rime-taigi-glll4678、rime-taigi-tps、rime-liur、tai5-uan5_gian5-gi2_kang1-ku7、KeSi、rime-ice | 否 | 參考 schema、Lua 架構、音標轉換或 UX，不匯入詞條 |
| 字形/用字參考 | taigivs、moe_minkalaok、芫荽字體 | 否 | 作字形、IVS、用字規範或顯示建議，不進主字典 |

### 2-0d. .gitignore 設定

```gitignore
# 外部資料（不進 repo，用 download_resources.sh 重新下載）
data/

# Rime 編譯產物
*.bin
*.userdb/
sync/

# Python
__pycache__/
*.pyc
.venv/
*.egg-info/
```

注意：
- `uv.lock` 和 `pyproject.toml` 需要進 repo
- `schema/phah_taibun.dict.yaml` 和 `schema/hanlo_rules.yaml` **進 repo**（使用者 clone 即用，不需跑 build）
- `rime.lua` **進 repo**（Lua 模組註冊檔）

### 2-0e. 資源重點檔案索引

下載完之後，開發時最常需要查看的檔案：

```
data/
├── ChhoeTaigiDatabase/ChhoeTaigiDatabase/
│   ├── ChhoeTaigi_iTaigiHoataiTuichiautian.csv    # iTaigi CC0，19K筆
│   ├── ChhoeTaigi_TaihoaSoanntengTuichiautian.csv  # 台華線頂 CC BY-SA，91K筆，最大宗
│   ├── ChhoeTaigi_KauiokpooTaigiSutian.csv         # 教育部 CC BY-ND，24K筆
│   ├── ChhoeTaigi_TaijitToaSutian.csv               # 台日大辭典，69K筆，無華文對照
│   └── ...
├── rime-taigi-glll4678/
│   ├── taigi.schema.yaml    # 現有 schema，speller algebra 有方言碼處理
│   └── taigi.dict.yaml      # 53K 筆，32K 有讀音，20K 無讀音
├── rime-liur/
│   └── lua/                 # ★ 重點：直接移植的 Lua 模組
│       ├── (查碼模組)       # → 改寫成查台語讀音模式 (Ctrl+')
│       ├── (造詞模組)       # → Phase 2 移植，台語造詞
│       ├── (符號模組)       # → 改寫成台語符號選單 (`)
│       ├── (日期模組)       # → 改寫成台語日期 (,,jit)
│       ├── (說明模組)       # → 移植為按鍵說明 (,,h)
│       └── ...
├── khin1siann1-hun1sik4/    # ★ 重點：詞頻書寫規範
│   └── ...                  # 分詞規則、輕聲處理邏輯
├── taigivs/
│   └── readings/            # Phase 2：IVS 漢字→讀音對照表
├── lkk_yongji.csv           # ★ LKK 字表（自動從 Google Sheets 下載 CSV）
├── lkk_suji.csv             # LKK 數字用法（自動下載）
├── Ungian_2009_KIPsupin/    # 楊允言詞頻資料
├── tai5-uan5_gian5-gi2_kang1-ku7/  # 意傳臺灣言語工具原始碼
├── KipSutianDataMirror/     # 教育部台語辭典鏡像（ODS + 音檔）
├── KeSi/                    # POJ↔TL 轉換工具（MIT）
├── icorpus_ka1_han3-ji7/    # ★ iCorpus 臺華平行新聞語料（真實詞頻來源）
├── nmtl_2006_dadwt/         # ★ 台語漢羅及全羅文學 2,169 篇
├── moe_minkalaok/           # 閩南語卡拉OK正字字表
├── Khin-hoan_2010_pojbh/    # 白話字文獻館（歷史 POJ 語料）
└── Kam-Ui-lim_1913_Kam-Ji-tian/  # 甘字典 CSV 原始版

意傳 Python 套件（uv add，不在 data/ 內）：
  tai5-uan5_gian5-gi2_kang1-ku7   # 臺灣言語工具：拆文分析器、音標轉換（TL↔POJ）
  安裝：uv add tai5-uan5_gian5-gi2_kang1-ku7
  文件：https://i3thuan5.github.io/tai5-uan5_gian5-gi2_kang1-ku7/

建議安裝字體：
  ChhoeTaigi/iansui (芫荽)        # 專為台文設計的字體，SIL OFL 授權
  https://github.com/ChhoeTaigi/iansui
```

### 2-0e. 意傳科技 (i3thuan5) 資源整合策略

意傳已經做了大量台語 NLP 基礎建設，我們應該最大化利用而非重造輪子：

**詞頻數據**：意傳已將楊允言的兩份詞頻研究數位化為 yaml：
- `Ungian_2005_guliau-supin`（台語書面語音節詞頻統計）
- `Ungian_2009_KIPsupin`（教育部字詞頻調查）
- 託管在 Taiwanese-Corpus GitHub Pages，可直接下載
- 用意傳的臺灣言語工具解析即得教育部級詞頻數據

**漢羅分類邏輯**：~~`rime_taigi_poj_hanlo`~~ repo 已刪除。
改從 LKK 用字表 CSV + nmtl_2006_dadwt 漢羅文學語料中提取漢羅分類規則。

**音標轉換**：`tai5-uan5_gian5-gi2_kang1-ku7` 的拆文分析器可：
- TL ↔ POJ 自動轉換
- 漢字+音標自動對齊
- 漢羅混寫文的解析與重組
- 在我們的 Python 前處理腳本中直接 `import` 使用

**分詞邏輯**：`khin1siann1-hun1sik4` 的詞頻書寫規範定義了
輕聲符、連字號的處理方式——計算詞頻前的標準化步驟。

### 2-0f. rime-liur Lua 模組移植計畫

rime-liur (ryanwuson/rime-liur) 93.7% 是 Lua，模組化設計清晰。
以下功能可直接改寫移植（不是從零寫，是改寫已有的 Lua 為台語版）：

| rime-liur 功能 | 我們的台語版 | 移植策略 | Phase |
|---------------|-------------|---------|-------|
| 查碼模式 `Ctrl+'` | **查台語讀音模式**：選字後顯示 TL+POJ 讀音 | 改寫查表邏輯：蝦米碼表→台語讀音表 | 1 |
| 符號清單 `` ` `` | **台語符號選單**：台羅調號、台文標點、輕聲符（方音符號不收納，0.9.3 後移除） | 替換符號表內容，保留選單 UI 邏輯 | 1 |
| 按鍵說明 `,,h` | **台語版按鍵說明** | 幾乎直接複製，改說明文字 | 1 |
| 日期時間 `,,dt` | **台語日期** `,,jit`：拜一～拜日、正月～十二月 | 改寫日期格式化函數 | 1 |
| 萬用查字 `?` | **模糊拼音查字**：`ts?ah` 匹配 tsiah/tsuah | 改寫匹配邏輯為拼音模式 | 1 |
| 造詞模式 `;` | **台語造詞**：逐字拼打組合新詞 | 改寫為拼音輸入+漢字選字流程 | 2 |
| 同音選字 `'` | **文白讀切換**：顯示同音的文讀/白讀 | 需額外文白讀標記資料 | 2 |
| 快打模式 `,,sp` | **簡拼提示**：提示可用的拼音縮寫 | 改寫提示邏輯為拼音縮寫 | 2 |

**移植注意事項**：
- rime-liur 的 Lua 是 MIT 風格（README 寫「開源授權」），可自由改寫
- 保留 rime-liur 的模組命名慣例（一個功能一個 lua 檔）
- 改寫時保留原始來源的 credit（在每個 lua 檔開頭加 comment）

---

## 3. 資料處理流程 (Python)

### 3-1. ChhoeTaigi → Rime 字典轉換

**腳本**: `scripts/convert_chhoetaigi.py`

**輸入**: ChhoeTaigi CSV 檔案（UTF-8 with BOM）
**輸出**: `phah_taibun.dict.yaml`

處理步驟：
1. 讀取 iTaigi (CC0) + 台華線頂 (CC BY-SA) 兩份 CSV
2. 提取 `KipInput`, `HanLoTaibunKip`, `HoaBun` 欄位
3. 清理 KipInput：
   - 移除 `(替)` 標記
   - 斜線 `/` 分隔的多音分割為多筆條目
   - `--` 連讀標記保留（輕聲處理）
4. 生成無調號版本作為 Rime 輸入鍵：`tsit8-e7` → `tsit e`
5. 去重合併（同漢字同拼音只保留一筆）
6. 寫入 Rime dict.yaml 格式：
   ```yaml
   # 漢字\t拼音(無調)\t權重
   食飯	tsiah png	500
   ```

**授權合規**：
- iTaigi (CC0)：自由使用，無限制
- 台華線頂 (CC BY-SA)：需在 README 標示來源
- 教育部辭典 (CC BY-ND)：可用於主字典與反查字典；主字典需保留原始漢字/漢羅候選，另可補 TL/POJ 全羅候選，並在文件標示來源與授權
- 台日大辭典 (CC BY-NC-SA)：非商用，可做補充字典

### 3-2. 詞頻建立

**腳本**: `scripts/build_frequency.py`

**策略：分層啟發式權重**（無現成可直接下載的頻率表）

| 層級 | 來源 | 基礎權重 | 筆數 |
|------|------|---------|------|
| L1 核心常用 | 教育部辭典收錄詞 | 1000 | ~24K |
| L2 群眾驗證 | iTaigi (多人贊同) | 800 | ~19K |
| L3 線頂對照 | 台華線頂獨有詞 | 500 | ~50K |
| L4 文言補充 | 台日大辭典獨有詞 | 200 | ~40K |

權重修正因子：
- 詞長 2-3 字：×1.2（最常用的詞長）
- 詞長 1 字：×0.8（單字通常是組詞元素）
- 詞長 4+ 字：×0.6（成語俗諺，使用頻率較低）
- 多資料庫重疊收錄：每多一個來源 ×1.1

**已取得的詞頻精進資料**：
- 楊允言 `Ungian_2009_KIPsupin`（教育部詞頻調查）→ 已自動下載
- 意傳科技 `khin1siann1-hun1sik4` 的詞頻書寫規範 → 已下載，參考其分詞邏輯
- `icorpus_ka1_han3-ji7`（iCorpus 臺華平行新聞語料 2008-2014）→ **真實詞頻來源**
- `nmtl_2006_dadwt`（台語漢羅及全羅文學 2,169 篇）→ **漢羅書寫慣例統計**

### 3-3. LKK 用字表解析

**腳本**: `scripts/parse_lkk_rules.py`

**輸入**: LKK用字_雲端版_台羅正式版_2024/5/10更新（自動從 Google Sheets 下載 CSV）
**輸出**: `hanlo_rules.yaml`

預期格式：
```yaml
# hanlo_rules.yaml
# type: han = 輸出漢字, lo = 輸出羅馬字, context = 視語境
#
# 虛詞助詞（輸出羅馬字）
ê:
  type: lo
  kip: ê
  poj: ê
  note: 的

kap:
  type: lo
  kip: kap
  poj: kap
  note: 和、與

beh:
  type: lo
  kip: beh
  poj: beh
  note: 要

# 實詞（輸出漢字）
食飯:
  type: han
  kip: tsia̍h-pn̄g
  poj: chia̍h-pn̄g
  note: 吃飯
```

**備用方案**：若 LKK 表未能取得，從 ChhoeTaigi 的 `HanLoTaibunKip` 欄位逆向工程：
- 統計所有漢羅混寫條目中，哪些音節保留為羅馬字
- 出現次數高的羅馬字音節即為「應寫羅馬字」的虛詞/固有詞

### 3-4. 反查字典建立

**腳本**: `scripts/build_reverse_dict.py`

建立兩本反查字典：
1. **華語→台語**：從 ChhoeTaigi 的 `HoaBun` 欄位反向索引
   ```yaml
   # phah_taibun_reverse_hoabun.dict.yaml
   吃飯	chi fan	# 華語拼音鍵
   # → comment 顯示：食飯 tsia̍h-pn̄g
   ```
2. **漢字→台語讀音**：單字級的讀音對照
   ```yaml
   # phah_taibun_reverse_hanji.dict.yaml
   食	tsia̍h, si̍t  # 白讀, 文讀
   飯	pn̄g, huān
   ```

## 4. Rime Schema 設計

### 5-1. Speller Algebra（POJ/TL 雙系統 + 模糊拼音）

```yaml
speller:
  alphabet: 'zyxwvutsrqponmlkjihgfedcba1234567890-?'
  initials: zyxwvutsrqponmlkjihgfedcba
  delimiter: " '"
  algebra:
    # === 聲調完全可省略 ===
    - derive/[1-9]$//

    # === POJ → TL 對應（核心約 15 條）===
    - derive/^ts/ch/           # TL ts → POJ ch
    - derive/^tsh/chh/         # TL tsh → POJ chh
    - derive/^j/l/             # 部分人 j/l 不分
    - derive/ing/eng/          # TL ing → POJ eng
    - derive/ik/ek/            # TL ik → POJ ek
    - derive/ua/oa/            # TL ua → POJ oa
    - derive/ue/oe/            # TL ue → POJ oe
    - derive/oo/ou/            # TL oo → POJ ou (部分)
    - derive/nn/ⁿ/             # 鼻化音

    # === 進一步模糊（降低門檻）===
    - derive/nng/ng/           # 簡化
    - derive/h$//              # 入聲尾可省略

    # === 萬用字元支援 ===
    # ? 由 Lua 處理，不在 algebra 層

    # === 簡拼（首字母縮寫）===
    - abbrev/^([ptkmnbglsjhiuc]g?s?h?h?).*/$1/
```

### 5-2. Translator + Lua Filter

```yaml
engine:
  processors:
    - ascii_composer
    - recognizer
    - key_binder
    - speller
    - punctuator
    - selector
    - navigator
    - express_editor
  segmentors:
    - ascii_segmentor
    - matcher
    - abc_segmentor
    - punct_segmentor
    - fallback_segmentor
  translators:
    - echo_translator
    - punct_translator
    - script_translator          # 主翻譯器
    - reverse_lookup_translator  # 反查
    - table_translator@custom_phrase  # 使用者自訂
    - lua_translator@*phah_taibun_date  # 日期時間
  filters:
    - lua_filter@*phah_taibun_filter    # 核心：漢羅轉換 + 拼音註解
    - uniquifier

switches:
  - name: ascii_mode
    reset: 0
    states: [ 台文, ABC ]
  - name: output_mode
    reset: 0  # 0=漢羅TL, 1=漢羅POJ, 2=全羅TL, 3=全羅POJ, 4=IVS
    states: [ 漢羅TL, 漢羅POJ, 全羅TL, 全羅POJ, IVS標音 ]
```

### 5-3. Lua Filter 核心邏輯 (phah_taibun_filter.lua)

```
輸入候選(漢字 + 拼音) 
  → 讀取 output_mode 開關
  → 查 hanlo_rules 表
  → 根據模式轉換輸出文字
  → 在 comment 附加拼音註解
  → yield 修改後的候選
```

漢羅轉換的查表邏輯：
1. 將候選的漢字逐字/逐詞比對 hanlo_rules
2. 標記為 `lo` 的詞 → 替換成對應的帶調號拼音
3. 標記為 `han` 的詞 → 保留漢字
4. 未在表中的詞 → 預設保留漢字（保守策略）

## 5. 功能模組設計

所有 Lua 模組遵循 rime-liur 的設計模式：一個功能一個獨立 lua 檔。
標記「移植自 rime-liur」的模組，以 `data/rime-liur/lua/` 對應檔案為基礎改寫。

### 5-1. 輸出模式切換

觸發：`Ctrl+Shift+T` 循環切換，或 `F4` 選單選擇

| 模式 | 輸出範例 | 實現方式 |
|------|---------|---------|
| 漢羅 TL | 我 beh 去 tshit-thô | 查 hanlo_rules，lo 詞換 TL Unicode |
| 漢羅 POJ | 我 beh 去 chhit-thô | 查 hanlo_rules，lo 詞換 POJ Unicode |
| 全羅 TL | guá beh khì tshit-thô | 所有詞都輸出 TL Unicode |
| 全羅 POJ | goá beh khì chhit-thô | 所有詞都輸出 POJ Unicode |
| IVS 標音 | 我beh去tshit-thô + IVS碼 | Phase 2 |

### 5-2. 候選區顯示

每個候選項顯示為：
```
1. 我 beh 去 tshit-thô  [guá beh khì tshit-thô]  吃飯→食飯
   ↑ 主文字（漢羅混寫）   ↑ comment（完整拼音）    ↑ 華語對照
```

### 5-3. 反查模式

| 模式 | 觸發 | 流程 | 來源 |
|------|------|------|------|
| 注音→台語 | `~` + 注音 | 以 `bopomofo_tw` 輸入華語字，使用 `phah_taibun` 主字典標註台語讀音 | Rime `reverse_lookup` |
| 查讀音 | `Ctrl+'` | 選字後 comment 顯示完整台語讀音（TL+POJ+華語） | **移植自 rime-liur 查碼模式** |

### 5-4. 查台語讀音模式 `Ctrl+'`（移植自 rime-liur 查碼模式）

**原始功能**：rime-liur 按 `Ctrl+'` 進入查碼模式，選字後顯示蝦米拆碼。
**台語版改寫**：選字後顯示台語讀音（TL + POJ）+ 華語對照。

使用場景：不知道「蝴蝶」台語怎麼講？打華語選字，直接看到 `ôo-tia̍p / o͘-tia̍p`。

實作：Rime `reverse_lookup_filter` 直接查 `phah_taibun` 主字典，華語對照由 `hoabun_map.txt` 提供。

### 5-5. 萬用查字 `?`（移植自 rime-liur 萬用字元 `,,wc`）

**原始功能**：rime-liur 在 `,,wc` 模式下用 `?` 代替未知字碼。
**台語版改寫**：直接在正常輸入中支援 `?` 代替未知音節部分。

使用場景：不確定「食」的聲母？打 `?iah` 匹配 `tsiah`（食）、`siah`（削）等。

實作：Lua translator 攔截含 `?` 的輸入，展開為所有可能的音節匹配。

### 5-6. 符號選單 `` ` ``（移植自 rime-liur 符號清單）

**原始功能**：rime-liur 按 `` ` `` 開啟 50+ 分類符號選單。
**台語版改寫**：替換符號內容為台語專用，保留選單 UI 邏輯。

```
台羅調號: á é í ó ú / à è ì ò ù / â ê î ô û / ā ē ī ō ū / a̍ e̍ i̍ o̍ u̍
輕聲符號: -- (雙連字號)
台文標點: 、。！？「」『』（）——
特殊字母: ⁿ (鼻化上標) / o͘ (POJ 的 oo)
```

### 5-7. 按鍵說明 `,,h`（移植自 rime-liur）

**原始功能**：rime-liur 打 `,,h` 顯示所有快捷鍵。
**台語版改寫**：幾乎直接複製，修改說明文字為拍台文的功能。

候選區顯示：
```
[拍台文 Phah Tâi-bûn 按鍵說明]
Ctrl+Shift+T  切換輸出模式（漢羅/全羅/IVS）
Ctrl+'        查台語讀音
';            華語注音反查台語
~             華語拼音反查台語
`             符號選單（調號/標點）
?             萬用字元（代替不確定的拼音）
;             造詞模式
,,h           本說明
,,jit         台語日期時間
```

### 5-8. 台語日期時間 `,,jit`（移植自 rime-liur 日期時間）

**原始功能**：rime-liur 打 `,,dt` 輸出當前日期時間。
**台語版改寫**：輸出台語格式日期。

```
,,jit  → 2026年3月14 拜六
,,jit2 → 2026 nî 3 gue̍h 14 Pài-la̍k
,,si   → 下晡 3點15分 (ē-poo 3 tiám 15 hun)
```

Lua 改寫重點：星期映射（拜一～拜日）、月份可選漢字/羅馬字。

### 5-9. 造詞模式 `;`（Phase 2，移植自 rime-liur）

**原始功能**：rime-liur 按 `;` 進入造詞模式。
**台語版改寫**：逐字打拼音選字，組合成新詞條存入使用者字典。

Phase 1 先用 Rime 內建的 `custom_phrase` 手動加詞。
Phase 2 再移植 rime-liur 的 Lua 造詞模組。

### 5-10. 同音字切換 `'`（Phase 2，移植自 rime-liur）

**原始功能**：rime-liur 選字後按 `'` 顯示同音字。
**台語版改寫**：顯示文讀/白讀的同音字切換。

需要額外的文白讀標記資料（ChhoeTaigi 部分有 `Others` 欄位可利用）。

### 5-11. 簡拼提示 `,,sp`（Phase 2，移植自 rime-liur 快打模式）

**原始功能**：rime-liur 開啟快打模式，提示可用簡碼。
**台語版改寫**：打完整拼音時，comment 提示縮寫。

例如打 `tshit-tho` 時提示「簡拼：ct」。

### 5-12. 華語即時翻詞 `';`（台語專屬擴展）

超越 rime-liur 注音輸入的台語場景延伸：
按 `';` 進入華語模式 → 用注音打「吃飯」→ 候選區顯示 `食飯 tsia̍h-pn̄g` →
選了就送出漢羅混寫版 `食飯`。

### 5-13. 學習模式 `,,learn`（Phase 3，台語專屬）

開啟後，每次送出文字時候選區多顯示完整拼音 + 華語對照。
需要特殊的候選延遲機制，Rime 原生支援度不確定。

## 6. Lua 檔案對照表

| 我們的 lua 檔 | 對應 rime-liur | 功能 | Phase |
|--------------|---------------|------|-------|
| `phah_taibun_filter.lua` | (新寫) | 核心：漢羅轉換 + 拼音註解 + 輸出切換 | 1 |
| `phah_taibun_reverse.lua` | (新寫) | 華語反查台語 | 1 |
| `phah_taibun_lookup.lua` | 查碼模組 | 查台語讀音 `Ctrl+'` | 1 |
| `phah_taibun_wildcard.lua` | 萬用查字模組 | `?` 模糊拼音 | 1 |
| `phah_taibun_symbols.lua` | 符號模組 | 台語符號選單 `` ` `` | 1 |
| `phah_taibun_help.lua` | 說明模組 | 按鍵說明 `,,h` | 1 |
| `phah_taibun_date.lua` | 日期模組 | 台語日期 `,,jit` | 1 |
| `phah_taibun_phrase.lua` | 造詞模組 | 造詞模式 `;` | 2 |
| `phah_taibun_synonym.lua` | 同音模組 | 文白讀切換 `'` | 2 |
| `phah_taibun_speedup.lua` | 快打模組 | 簡拼提示 `,,sp` | 2 |

## 6b. Rime Lua 模組載入

Schema 引用 Lua 時用 `@*` 前綴（新式語法），同時提供 `rime.lua` 做舊版相容：

```yaml
# schema 中（新式，librime-lua >= 2021）
- lua_translator@*phah_taibun_help    # → 自動載入 lua/phah_taibun_help.lua
- lua_filter@*phah_taibun_filter      # → 自動載入 lua/phah_taibun_filter.lua
```

```lua
-- rime.lua（舊式 fallback，放在 Rime 使用者資料夾根目錄）
phah_taibun_filter = require("phah_taibun_filter")
phah_taibun_help   = require("phah_taibun_help")
```

每個 Lua 模組必須回傳 `{init, func}` table：
```lua
local M = {}
function M.init(env) end
function M.func(input, seg, env) end  -- translator
function M.func(input, env) end       -- filter
return M
```

**新增 Phase 2 模組時的 checklist**：
1. `lua/phah_taibun_xxx.lua` — 實作模組，回傳 `{init, func}` table
2. `rime.lua` — 加 `phah_taibun_xxx = require("phah_taibun_xxx")`
3. `schema/phah_taibun.schema.yaml` — engine 區加 `lua_translator@*phah_taibun_xxx` 或 `lua_filter@*phah_taibun_xxx`
4. `scripts/install_linux.sh` — Lua 檔案複製已自動處理（glob `lua/*.lua`）

## 7. 測試策略

### 單元測試 (Python)
- `test_dict_conversion.py`: 驗證 CSV→dict.yaml 轉換正確性
  - 多音分割（斜線處理）
  - (替) 標記移除
  - 聲調去除
  - 去重邏輯
- `test_hanlo_rules.py`: 驗證 LKK 規則解析
  - 已知虛詞必須標記為 `lo`
  - 已知實詞必須標記為 `han`

### 整合測試 (手動 + 腳本)
- 在 fcitx5-rime 上實際輸入測試
- 測試案例清單：
  1. `gua beh khi tshit tho` → 我 beh 去 tshit-thô
  2. `tsiah png` → 食飯
  3. `chiah png` (POJ) → 同樣匹配食飯
  4. `gua ai li` (無聲調) → 我愛你
  5. 反查：`';` + ㄔ ㄈ → 食飯 tsia̍h-pn̄g

## 8. 待決事項

- [x] LKK 用字表：已自動從 Google Sheets 下載 CSV（字表 + 數字用法）
- [x] 授權選擇：MIT（程式碼）+ CC BY-SA 4.0 / CC BY-ND 3.0（字典資料，依來源標示）
- [x] 楊允言詞頻：已自動下載，JSON 格式（1,093 檔），已用 extract_ungian_freq.py 提取 93K 詞頻
- [x] ~~意傳 `rime_taigi_poj_hanlo` 的字典生成邏輯深入分析~~ — repo 已刪除，改用 LKK CSV + nmtl 語料
- [x] 意傳 `khin1siann1-hun1sik4` 的分詞規則提取 — 111 條輕聲規則已用 parse_lighttone.py 解析
- [x] rime-liur Lua 模組授權確認：README 聲明「本專案基於開源授權發佈，歡迎使用和改進」，已標註出處
- [ ] 字咍字型 IVS 對照表提取（Phase 2）
- [x] 與李江却基金會確認 LKK 用字表在輸入法中使用的授權 — 已確認可使用，需註明出處
- [ ] `tai5-uan5_gian5-gi2_kang1-ku7` 在 Arch Linux 上的安裝測試
- [x] iCorpus 新聞語料：已用 extract_icorpus_freq.py 提取 57K 詞、302K tokens
- [x] nmtl_2006_dadwt 格式分析：2,169 篇 .tbk 純文字（POJ），含 25M nmtl.json 已對齊版
- [x] KipSutianDataMirror 詞目、例句與又音已整合進主字典及語料流程；未接線的獨立反查字典產物已移除
- [ ] 寫作檢查（/check/）待辦——《讀文章蓋趣味》59 篇 1,319 句評估（2026-10-16，`bun scripts/thak/check-eval.mjs` F 段；moe 模式 16.4% 句有標記）。專案維護者裁示先列待辦、毋改規則：
  - `docs/thak/data-public/hints.json` 輕聲提示有挖錯的項：後來→後--來、總是→總--是、路裡→路--裡、海呢、馬的（九月→九--月 照手冊文法說明是著的，愛留）；建議過濾挖 hint 的腳本。
  - `grammar-rules.js` gating：「臺灣東西兩地」的方位「東西」予華語「東西→物件」點著；V得 點著台語補語 tit（捌得過大獎、袂比得、認得）；V一V 點著量詞疊字（一條一條、一沿一沿）；「別步」。
  - 700 字表異用字對專名／多義字誤點：姓「陳」、香 hiunn、水 tsuí、許（愛上下文判斷）。
  - 詞典缺詞（華語詞嫌疑誤報）：鯤鯓、猴硐、褐頭鷦鶯、饀、鰲、萼、瓠、涅、李庥、偕睿廉。
  - `FOREIGN_RE` 英語辨識無夠（This／is／land／putting 予當做台羅音節檢查）。
---

## 9. 改進計畫（2026-09 起）

本節為 v0.6.2 之後的改進路線。設計原則：**維持 Rime 架構**，改進集中在排序演算法、學習行為、資料管線驗證與發佈紀律；不重造引擎、不離開 Rime 生態。

### 9-1. 演算法改進（最優先）

#### A. 整詞優先權重（長詞不敗原則）

**問題**：librime `script_translator` 組句時，逐音節切分的組合權重有機會壓過字典內整詞，讓連續輸入輸出碎片化（例：字典有「橋上」卻拆成兩個單字組句）。

**目標不變量**：字典內 n 音節整詞的權重，必須大於其逐音節拆開候選的組合權重（乘上安全係數），且不傷高頻單字本身的排序。

**做法**：
1. `scripts/build_frequency.py` 分層權重計算後，新增後處理 pass：對每個 n≥2 音節詞 W，檢查 `weight(W) ≥ K × Σ weight(syllable_i)`（K 起始值 1.2，掃描字典校準）；不足者抬升到下限。
2. 校準時抽樣驗證：抬升不應讓低頻長詞湧進候選首頁——以 7 語料庫詞頻為回歸基準。

**驗收**：
- `tests/test_frequency.py` 新增不變量測試：隨機抽樣字典詞 1,000 筆，斷言整詞權重恆 ≥ K×拆分和。
- `tests/test_real_rime.py` 新增案例：字典內長詞（含 4+ 音節詞）在連續輸入下必須以整詞出現，不得拆解。

#### B. 使用者學習：飽和上限與時間衰減

**現況**：librime user_dict 只記選詞次數，缺少「夠用即止」與「久不用退燒」的行為；Lua 端推薦 boost（`phah_taibun_recommend`）也無上限。

**研究結論（librime 1.13.1，2026-09）**：
1. user db 每筆記錄 `UserDbValue{commits, dee, tick}`（`dict/user_db.h`）：commits＝選詞次數、tick＝以「輸入活動」計齡的 tick 數（非牆鐘）、dee＝內部衰減因子。
2. 衰減與權重公式是**編譯期內建常數**（實作於 `user_dictionary.cc`/`memory.cc`），schema/translator 設定面（`enable_user_dict`、`user_dict`、`db_class`）**沒有任何可調的 aging/decay/saturation 參數**——要用原生參數達成本項目，結論是：無。
3. tick 語意近似「久不用相對老化」（總 tick 前進、舊條目相對退燒），但不可調；commits 無飽和上限。

**後續行動**：`phah_taibun_recommend` 目前只做標記（◆/★）不做排序 boost——飽和上限（如 40 次）與時間衰減（如 30 天半衰期，需自記時間戳）**等到 Lua 排序 boost 實作時一併做**，鍵用 `word_identity`。學習行為的行為契約已由既有測試釘住：旗標組合（`tests/test_schema_config.py::test_main_translator_learns_and_composes_without_inventing_user_words`）、逐音節選字學習（`tests/test_real_rime.py::test_word_by_word_selection_commits_chosen_hanzi`）。

**公式方向（2026-09 定案；未來 Lua 排序 boost 直接採用）**：升權採飽和式 `boost = min(1 + α·count, cap)`（α=0.1、cap=5.0，約 count≥40 飽和）；時間衰減 `exp(−age/τ)` 指數，τ 以「30 天半衰」語意換算 ≈43.3 天，實作時固定命名避免與 1/e 時間常數混淆；**飽和先於衰減**（先衰減再封頂會讓高頻舊詞長期釘在 cap）；使用者詞庫容量上限 20k，超量以（count 升冪、last_used 升冪）批次修剪；計數鍵＝`word_identity`（與 9-1D 一致）。

**驗收**：研究結論寫入本節 ✅；行為由上述既有測試釘住 ✅；飽和/衰減實作移至未來排序 boost 工作（不另開測試）。

#### C. 單音節熱字不得劫持組句路徑

高頻單字（如「的」「我」）在連續輸入時不應搶走整詞/長詞的首位。`phah_taibun_long_word` 已做長詞提升；補整合測試：
- 案例：連續輸入一串「高頻單字音節 + 字典內整詞」，斷言整詞仍以整詞形式優先出現。
- 與 9-1A 的不變量測試互為表裡（權重層 / 行為層各釘一次）。

#### D. 詞身份統一原則：(漢字, 正規化 TL) 成對

**原則**：全專案的「同一個詞」定義 = (漢字文本, 正規化 TL 讀音) 成對。只有漢字或只有讀音都不構成身份——`重/tîng` 與 `重/tāng` 是兩個詞，不得在任何去重、推薦、學習計數中合併。

**做法**：
1. 原則寫入 AGENTS.md（設計原則區；已於遷移時完成）。
2. Lua 端（`phah_taibun_filter` / `phah_taibun_recommend` / `phah_taibun_synonym`）共用同一個鍵推導函數（放 `phah_taibun_data.lua`），統一正規化（空白↔連字符、大小寫、NFC）。

**驗收**：`tests/test_lua_filter_behavior.py` 新增「同漢字異讀不合併」案例（重 兩讀、青 tshenn/tshing 等）。

#### E. Slot-0 原文候選（OOV 逃生口）

無調輸入時，第一候選前插入「原文照送」候選：顯示使用者輸入的原串、commit 原樣。字典查無的拼音一步送出，不進組句。

**實證結論（2026-09，真引擎 1.13.1）**：現有 `echo_translator` 路徑**已經提供**此行為——打無效拼音（如 `xqzv`），第一候選即原文本身，選後送出等於輸入。因此**不新增 Lua filter**（避免與 echo、逐音節三路重複），改以真引擎測試釘住：`tests/test_real_rime.py::test_invalid_input_offers_verbatim_at_slot_zero`。

**驗收**： ✅（既有行為＋釘住測試；若未來 echo 行為變動，測試會先紅。）

#### K. 免調＋無連字號整句組句（量測基準與方向）

**量測（2026-09，librime 1.13.1；變體字串由帶調鍵序機械去除數字與連字號重建）**：同一批 7 句語料，帶調＋連字號 top-3 命中 ≥70%（既有契約）；免調＋無連字號 top-3 命中 **1/7**（僅「事後退酒了後」）。主因：(1) 免調失去詞身份——同拼式異調詞互相覆蓋（家己→割印／家治、攏→人、會→的）；(2) 連續音節串切分錯誤（無印象→無印使用）。

**現行建議**：整句連打以帶調＋連字號（或 Telex 調鍵）為主；免調輸入適合單詞／短詞（既有 toneless 升權已覆蓋）。

**未來方向**（評估後再動工）：音節邊界統計先驗（語料 bigram）、octagram 語言模型評估、或字典層高頻雙音節組合權重強化；任何方案以 `tests/test_real_rime.py::test_liantua_toneless_hyphenless_floor` 為比較基準。

**驗收**：量測紀錄＋地板測試已入 repo ✅；改進方案另立項目再評。

### 9-2. 資料管線驗證強化

#### F. Fatal「TL→POJ 轉換完整性」閘

字典同時攜帶 TL 與 POJ 候選，兩者必須由同一轉換器推導一致。在 `scripts/validate_dict.py` 新增全量斷言：**每一個 POJ 候選 == convert(TL 對應讀音)**，失敗即中止 build（不是 warning）。

**動機**：混合來源/多次轉換的管線，最容易出現局部不同步的壞資料；現有 `test_tl_poj_convert.py` 只測轉換器本身，不測產物。

**驗收**：`tests/test_validate.py` 新增案例——植入一筆壞 POJ 的假字典，build 必須失敗。

#### G. Known-keys 最小命中 fixture

build 後對成品字典執行固定查詢集（如 `chi2`、`tsiah8`、`tai5`…），每個 key 設最小命中筆數；低於下限即失敗。下限以當前字典校準，作用是抓「大規模壞版」（轉換 regression、來源漏載）。

**驗收**：fixture 檔進 repo；`tests/` 環境有 librime 時跑真引擎查詢，否則退回文本掃描。

#### H. 字典鍵集 release-diff

每次 build 產出 `(漢字, TL)` 鍵集檔（TSV），隨版封存。release note 可精確寫出「本版新增/移除 N 詞」，也讓字典變更可審、可回溯。

**做法**：`scripts/build_all.py` 尾端產出；檔名帶版號；是否進 repo 或只進 release 附件，實作時決定（預設進 release 附件，避免 repo 膨脹）。

### 9-3. 品質與發佈紀律

#### I. 行為不變量清單

把散在各測試與文件的「打 X 應得 Y」預期集中成一份 status-tracked 清單（`docs/` 或 `tests/` 旁）：每項 = 觸發輸入、預期輸出、狀態（通過/待修）、對應測試。語料例句取自現有 7 語料庫。

**價值**：修 bug 時先加清單項再修；dogfood 有清單可走；新貢獻者一眼看懂系統行為契約。

#### J. 發佈資產雜湊與下載驗證

`release.yml` 增加：資產 SHA256SUMS 檔產出＋上傳；release 後跑一個匿名下載驗證 job（下載、驗雜湊、確認可解）。安裝包未簽章期間，這是使用者驗證來源的唯一管道。

### 9-4. 明確不做（Non-goals）

- **方音符號（TPS）輸入模式**：不開發。POJ/TL 混打已覆蓋羅馬字輸入；方音符號字元亦已自符號選單移除（不收納）。
- **自研輸入法引擎／離開 Rime**：不評估。現有差異化（混打模糊、漢羅、反查）皆以 Rime 架構實現，引擎層重寫無對應收益。
- **原生鍵盤 App／商店上架**：不開發。行動端維持 Trime / fcitx5-android 手動部署路線。

### 9-5. 優先序

| 批次 | 項目 | 理由 |
|------|------|------|
| P1（下一版） | A、F、G | 演算法核心不變量＋資料閘，風險低收益直接 |
| P2 | C、D、I、H、J | 行為釘住與流程紀律 |
| P3 | B、E | 研究型／與現有路徑有疊合需先評估 |

### 9-6. 2026-09 管線修復與資料源決策（audit/pipeline-2026-09）

管線完整稽核（worktree `audit/pipeline-2026-09`）後的已完成修復與定案決策。

#### 已完成（皆有測試釘住，`tests/test_build_all.py`）

- **D1 語料順序**：nmtl／KipSutian 例句／POJBH 萃取（Step 2d-2f）移到字典轉換（Step 3）之前——全新環境單跑一輪即 7 語料詞頻全部進入主字典權重，不再依賴上輪殘留 TSV。
- **D2 NameError**：`lighttone_output` 改於路徑預定義區綁定；輕聲規則缺失＋語料句子存在時不再崩潰。
- **D3 fail-loud**：`dict_rebuilt` 閘門——字典未於本輪重建時，所有 append／驗證步驟跳過、總結 `BUILD FAILED` exit 1，不再汙染上輪 stale 字典、不再假性 BUILD COMPLETE。
- **B1/B5 效能**：nmtl 單遍解析（原 24.2MB JSON 同進程解析兩次）；`enforce_dict_file_invariant` 在 raised==0 時不再重寫 5.1MB 字典。
- **資料源補齊**：重抓 kok4hau7-kho3pun2、Sin1pak8tshi7_2015_900-le7ku3、Taigi-Input-method-dictionary-supplement、700iongji.csv（pinned revision 全驗證）。注意：`data/` 既有 33 項皆無 `.source-revision` 標記（legacy 下載），`download_resources.sh` 全跑會在 entry 1 拒絕——需刪除重抓或補標記，尚未處理。

#### 決策

- **moedict-data-twblg：不採納**。零消費者、不在 manifest，內容與 KipSutianDataMirror／Kauiokpoo CSV 重複；本地 clone 留置不刪（可隨時手動清）。
- **moe_minkalaok：暫不納入**。用字規範訊號已由 moe700.yaml＋LKK hanlo_rules 覆蓋；卡拉OK正字表與其高度重疊，待有獨立訊號價值再議。
- **append 路徑權重公式統一：延後**。稽核結論（2026-09）：11b 全域不變量以所有Scheme 的權重為輸入、非局部重排（R3）；supplement／lighttone／phrases 公式各 encode 不同政策而非漂移。安全小步驟（依序）：(a) 四處常數集中同一模組；(b) 決定 R1 帶寬政策（supplement 920 是否應高於 moe 單字 800）；(c) R5 修法——11b 之後重套 nonLT−100 cap 或輕聲權重改於 phrases append 後計算；(d) 新增 cross-scheme 排序 fixture 後才考慮統一。
- **B2（ChhoeTaigi CSV 雙解析）：不做**。hoabun_map 只重讀 4/9 CSV 且有自有 priority／POJ-fallback 語意，統一需耦合兩模組，僅換一次性 ~2-3 秒。

#### 決策（NC 授權——2026-09-24 專案所有者裁示）

稽核證實：**四本** NC 辭典（台日大辭典、Maryknoll 台英、Embree 台英、甘字典，皆 CC BY-NC-SA 3.0 TW——ChhoeTaigiDatabase 官方 README:137-203,269-275）與一本 ND 辭典（教育部 KipSutian/Kauiokpoo，CC BY-ND 3.0 TW）條目存在於所有發佈物，轉換器零授權過濾；原 LICENSE 的 dict 條目未揭露 NC 來源（實際內容與授權聲明不符）。

**裁示：保留全部來源於一般（非商業）發佈**；LICENSE 已補齊九本辭典＋增補詞庫的完整 per-source 揭露與非商用注意事項。商業發佈限制維持：任何商業形式發佈前必須以排除 NC 方式重建（provenance 在 `write_rime_dict` 即銷毀，過濾只能發生在轉換時）。

商業版排除機制設計（屆時實作）：`NC_SOURCES = {taijit, maryknoll, embree, kamjitian}` 常數表＋`convert_chhoetaigi.py` 自動發現時預設排除、`--include-nc` 顯式開啟（fail-safe）；`build_hoabun_map.py` 加 guard（現況已 NC-free——其 map 只收 itaigi/taihoa/moe/maryknoll，需同步排除 maryknoll）；轉換器輸出 per-source 行數 manifest 供 CI 證明。影響：NC 獨有條目消失（含甘字典 1913 正字法區塊）、`test_dict_conversion.py` 需同步改。

#### 維護記錄（2026-09-24）

- `data/` legacy 目錄已補 `.source-revision` 標記（值＝download_resources.sh pinned revision；ChhoeTaigiDatabase 9 CSV 內容已對上游 pinned revision 逐一 sha256 驗證），`download_resources.sh` 現可全程冪等完跑。

- **Identity-bigram 挖礦上線＋歧義 guard 實驗（撤回）**：`extract_identity_freq --bigram-output` 從 iCorpus 平行檔萃取相鄰 (漢字, 讀音) 對（192,897 組），`build_phrases --identity-bigrams` 以**實證身份**發射詞組（同鍵時 identity 優先、heuristic 以 existing_keys 聯集去重；撕裂 token 音節過濾；聲調 1-9）。嚴格歧義 guard（無調碼多漢字即跳過）實測**撤回**：抑制 13,532 條 heuristic 詞組後，liantua top-1 8/10→7/10、900例句 roundtrip 5%→3%——heuristic 詞組攜帶的斷詞訊號價值高於其偽造風險（`keh8一`/`le̍h講` 類混字偽詞為已知殘留問題，待更多語料有 identity 證據後再議）。roundtrip 基準 5%→4% 重設：唯一翻轉列 roundtrip_008 是「的工課」（identity 實證 ×10，本輪新詞）整詞命中使 的+工課 合併為單一 commit token——覆蓋改善被 exact-token 指標懲罰，證據見 test_sentence_roundtrip_word_boundaries docstring。

### 9-7. 向 TaigiKeyboard 學習（2026-12-17）

對照 [TaigiKeyboard 台語齒盤](https://github.com/taigikeyboard/taigikeyboard)（`549ca7f`，Rust 引擎＋各平台原生輸入法，Apache-2.0）的原始碼與文件後，整理值得借鏡的項目。比較結果已寫入 `docs/user-guide.md` §十九與文章 `docs/articles/taigikeyboard.md`。定位不變：寫台文維持 Rime 方案（9-4 Non-goals 不動）；不用 Rime 或主要用手機的使用者，文件直接推薦 TaigiKeyboard。

已經做到、不需再學：資料管線閘（POJ 完整性 9-2F、known-keys 9-2G、鍵集 release-diff 9-2H）、行為不變量清單（9-3I）、詞身份 (漢字, TL)（9-1D）——TaigiKeyboard 有同樣設計（`dictionary/README.md`、`docs/architecture/behavioral-invariants.md`），互相印證。

#### L. 使用者資料備份與換機（文件）

**借鏡**：TaigiKeyboard 有單一備份檔匯出，匯入時「合併、不取代」（`docs/engine/custom-dictionary.md`）。
**我們**：Rime 已內建「同步用戶資料」（`installation.yaml` 的 `sync_dir`，同步時合併各機器的使用者詞庫），但使用說明完全沒寫。
**做法**：使用說明加一節「備份與換機」：各平台的同步指令位置、`sync_dir` 設定、`phah_taibun.userdb` 與 `phah_taibun_custom` 自訂詞的位置；Android（Trime）匯出路徑。
**驗收**：在 Linux 實際同步一次、換使用者資料夾後選過的詞仍在第一候選。

#### M. 不變量清單 CI 閘

**借鏡**：TaigiKeyboard 的 `invariants.yml` 要求文件列出的每個 `INVARIANT_*` 都有測試。
**我們**：`tests/invariants.md` 的「測試」欄是手寫的，測試改名後會變成死連結。
**做法**：新增測試：解析清單中 `tests/xxx.py::name` 形式的參照，斷言檔案與函式（或類別）存在；系列寫法（「telex 系列」）至少要有一個同前綴的測試。
**驗收**：故意改錯一個名稱，測試變紅。

#### N. 「漢字 (羅馬字)」括號注音輸出

**借鏡**：TaigiKeyboard 的 Annotate in Brackets 會送出 `台語 (tâi-gí)`（`behavioral-invariants.md` §42、:535）。
**我們**：輸出只有漢羅、全羅 × TL/POJ；候選雖然顯示讀音，送出後讀音就不見了。寫教材、學習單、給初學者看的文章常需要「漢字＋讀音」。
**做法**：`phah_taibun_filter` 加第三種輸出（漢字後接全形括號讀音，跟著 TL/POJ 開關），用 switcher 切換並記憶；括號格式（半形／全形、詞為單位或句為單位）實作前先問使用者。
**驗收**：真引擎測試：`tsiah8-png7` 送出 `食飯（tsia̍h-pn̄g）`；POJ 模式送 `食飯（chia̍h-pn̄g）`；全羅模式不受影響。

#### O. 每鍵延遲預算

**借鏡**：TaigiKeyboard 在 `e2e/budgets.json` 訂引擎每次請求 p95 20 ms、最大 50 ms。
**我們**：23 個 Lua 模組串在同一條管線，目前沒有任何延遲量測；低階 Android 手機最容易感到卡。
**做法**：`tests/rime_smoke.cpp` 加計時模式，跑固定鍵序（含長句連打、全羅、注音反查），輸出每鍵 p50/p95；先記錄基線，再訂棘輪（只准變快或在容許範圍內）。
**驗收**：基線數字寫入 fixture；人為在 filter 加延遲時測試變紅。

#### P. 安裝說明逐平台圖文

**借鏡**：TaigiKeyboard 的 `docs/INSTALL.md` 逐平台列系統版本、步驟、已知問題（例：Wayland＋GNOME 上 Fcitx5 候選框位置、未簽章安裝檔的警告）。
**我們**：Android（Trime）手動部署是最大門檻；Windows 安裝包同樣未簽章。
**做法**：`docs/android.md`、Windows 章節補「最低版本」「常見警告畫面怎麼處理」；只寫實測過的平台。

#### Q. 使用者學習飽和與衰減（既有 9-1B，維持 P3）

TaigiKeyboard 已實作同一公式 `min(1+0.1·n, 5)·exp(−age/30d)`（`docs/engine/continuous-input-ranking.md`），證實方向可行；但 librime 的學習權重不可調，仍需等 Lua 排序 boost 時一起做，不提前。

#### R. 下一詞預測（評估，P3）

TaigiKeyboard 手機版有下一詞預測（語料 bigram＋使用者學習，`docs/engine/nextword.md`）。Rime 本體沒有這個介面；librime-predict 外掛可提供，但各前端（小狼毫、鼠鬚管、Trime、fcitx5-rime）是否內建需先查證。評估後再決定是否立項。

#### 不學的部分

- 原生 App、商店上架、方音符號輸入：維持 9-4 Non-goals；這些需求直接推薦 TaigiKeyboard。
- 自研引擎：Rime 方案的價值正是「和嘸蝦米、注音等方案共用一個輸入法」與 Lua 可擴充性。

#### 優先序

| 批次 | 項目 | 理由 |
|------|------|------|
| P1 | L、M | 純文件／純測試，成本低 |
| P2 | N、O、P | 使用者看得到的改善；N 需先確認格式 |
| P3 | Q、R | 受 librime 限制，先評估 |
