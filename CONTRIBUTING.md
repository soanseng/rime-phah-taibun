# 貢獻指南 Contributing Guide

專案規範、目錄結構佮資料來源授權的唯一事實來源是 [AGENTS.md](AGENTS.md)；技術設計看 [PLAN.md](PLAN.md)，1.0 前後要做的事看 [roadmap.md](roadmap.md)。下面是貢獻者上常用的部分。

## 技術棧

| 層 | 語言 | 用途 |
|---|------|------|
| Rime schema | YAML | 輸入法方案定義、speller algebra、字典格式 |
| Runtime 腳本 | Lua | 候選過濾、輸出模式切換、漢羅轉換、反查邏輯、造詞、符號 |
| 資料前處理 | Python 3.10+（uv 管理） | ChhoeTaigi CSV→Rime dict 轉換、詞頻統計、LKK用字表解析 |
| 網站與瀏覽器擴充 | JavaScript（Docsify、`docs/thak/` 工具頁、`extension/`；測試用 node／bun） | 網頁試拍、轉換、寫作檢查、練習；`node --test tests/js/` |

## 編碼與設計原則

1. **字典以 TL (教育部羅馬字) 為內部正規化格式**，POJ 透過 speller algebra derive 規則對應
2. **聲調在字典中以數字存儲**，去調號版本透過 derive 規則自動生成（`derive/[1-9]$//`）
3. **漢羅轉換是 Lua filter 層的責任**，不改動字典本身
4. **詞頻以整數權重存在字典第三欄**，數值越大越優先
5. **注音反查的台語讀音由主字典提供**，不另建未接線的獨立字典

## 開發環境設定

```bash
# 安裝依賴
uv sync

# 下載外部資料（約 2GB）
chmod +x scripts/download_resources.sh
./scripts/download_resources.sh
```

## 字典貢獻流程

字典修正請開 GitHub Issue 或 Pull Request，並盡量附上可重現的輸入與來源。

注意 `schema/phah_taibun.dict.yaml` 是 `scripts/build_all.py` 重建出來的，直接手改會在下次重建時被蓋掉。維護者會把修正放進對應的來源檔：寫法與讀音審核放 `scripts/orthography_overrides.tsv`，權重放 `scripts/weight_overrides.tsv`，新詞放審核表（如 `scripts/naer_lexicon_review.tsv`）、`scripts/taigi_emoji.tsv` 等，再重建字典。你不用自己跑 `build_all`，開 Issue／PR 說明就好。

每一筆修正至少包含：

- input spelling
- expected candidate
- actual candidate
- source or dictionary reference, if available
- whether the form is TL, POJ, Han, or Han-lo

範例：

```text
input spelling: tsiah png
expected candidate: 食飯
actual candidate: tsiah飯
source or dictionary reference: 教育部臺灣台語常用詞辭典 / ChhoeTaigi entry, if available
form: Han
```

如果是排序問題，請另外說明目前候選順位與希望順位。若是新增詞，請註明是否為人名、地名、機關名、日常詞、文學語料，或其他類型，方便維護者判斷資料來源與授權。

## TDD 開發流程

本專案遵循 **Red-Green-Refactor** 循環：

```
1. RED    — 先寫一個會失敗的測試，定義期望行為
2. GREEN  — 寫最少的程式碼讓測試通過
3. REFACTOR — 測試通過後重構，保持測試綠燈
```

```bash
# 跑單一測試
uv run pytest tests/test_xxx.py -x

# 全部測試
uv run pytest

# 含覆蓋率（目標 80%+）
uv run pytest --cov=scripts --cov-report=term-missing

# Lint + 格式化
uv run ruff check scripts/ tests/
uv run ruff format scripts/ tests/
```

### 測試檔案對照

| 實作 | 測試 |
|------|------|
| `scripts/convert_chhoetaigi.py` | `tests/test_dict_conversion.py` |
| `scripts/build_frequency.py` | `tests/test_frequency.py` |
| `scripts/parse_lkk_rules.py` | `tests/test_hanlo_rules.py` |
| `scripts/validate_dict.py` | `tests/test_validate.py` |
| `scripts/extract_icorpus_freq.py` | `tests/test_icorpus_freq.py` |
| `scripts/extract_ungian_freq.py` | `tests/test_ungian_freq.py` |

## ChhoeTaigi CSV 欄位對照

各資料庫共通的關鍵欄位：
- `KipInput`: 教育部羅馬拼音（數字調號，如 `tsit8-e7`）
- `PojInput`: 白話字（數字調號，如 `chit8-e7`）
- `KipUnicode`: 教育部羅馬拼音（Unicode 調號，如 `tsi̍t-ē`）
- `PojUnicode`: 白話字（Unicode 調號，如 `chi̍t-ē`）
- `HanLoTaibunKip`: 漢羅台文（教育部版）
- `HanLoTaibunPoj`: 漢羅台文（白話字版）
- `HoaBun`: 對應華文

KipInput 格式注意事項：
- 2.8% 含斜線 `/` 分隔的多音變體
- 0.8% 含 `(替)` 標記的替代音
- 1.1% 含 `--` 雙連字號表示連讀
- 聲調數字 1-9（1、4 無標記的情況存在）

## 注意事項

- Lua 腳本中的檔案路徑需要相對於 Rime 使用者資料夾
- Rime 的 Lua 環境是沙箱化的，只能用 Rime 提供的 API
- 字典 `.dict.yaml` 修改後需要重新部署才會生效
- `hanlo_rules.yaml` 由 Lua 在初始化時載入記憶體，查表效能無問題
- 台語一字多音（文白讀）的處理策略：白讀優先，文讀作為次要候選
