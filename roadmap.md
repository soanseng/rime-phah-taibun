# roadmap.md — 寫台文 Siá Tâi-bûn 路線圖

> 本檔只記「1.0 要過哪些關」佮「1.0 以後才做」。專案規範看 [AGENTS.md](AGENTS.md)，技術設計看 [PLAN.md](PLAN.md)（§9 是改進計畫）。早期 Phase 1–3 的功能評分表已經做完或取消，歷史看 git log。

## 1.0 檢查表

版本號維持 0.21.0，過了下面逐項才由維護者切 1.0 tag。括號內的 F／S／R 編號對應 2026-12 pre-1.0 稽核報告（Lua／schema、網站、安裝與管線）的項目編號。

### 輸入行為（桌面／網頁／Trime 共用的 Lua＋schema）

- [ ] 推薦徽章（◆／★）照詞身份標，毋閣予羅馬字、無關詞、較短候選排佇整詞頭前（audit F03）
- [ ] 部分涵蓋的候選，Space／`\` 毋會吞掉後壁的輸入；長全羅句後接標點毋會輸出漢字（F02、F04）
- [ ] Rime 使用者詞庫學習佮 `Tab`／`Shift+Tab` 音節跳動恢復（候選保留 genuine candidate，F07）
- [ ] Telex 韻母 `iann`／`uann` 補齊（F01）
- [ ] 輕聲變體照聲調比對，無產生垃圾詞（F05）
- [ ] `vvh` 說明、符號標籤、日期註解毋會予 reverse_format 改寫（F06）
- [ ] 寫台文・連打：Enter 照 schema 標頭整句上屏、有 predictor、version 佮其他方案同步（F21）
- [ ] Emoji 開關維持每次啟用重設（`reset: 1`），已經從 `save_options` 拿掉；文件寫明「Emoji、預測、`Ctrl+Shift+P`／`L`／`M` 毋記，F4 選單的才記」
- [ ] UX-ANALYSIS 剩落的項目：模式切換無畫面提示（U4）——決定做抑是明寫「毋做」

### 安裝與發佈

- [ ] 嘸蝦米（`rime-liur`）互動安裝毋會蓋掉使用者原本的 `installation.yaml`（互動預設猶原有嘸蝦米）
- [ ] 安裝指令抑 clone 釘佇發行 tag，毋是 `main`；`releases/latest` 有 `PhahTaiBunSetup.exe`、`taigi-check.zip`、`SHA256SUMS`
- [ ] 授權：「教育部輸入法詞庫增補」來源確認或拿掉；README 徽章／比較表寫明「程式碼 MIT、詞典資料混合授權（含非商用）」
- [ ] Windows 未簽章：使用者頁面寫清楚 SmartScreen 警告按怎處理；評估 code signing
- [ ] 版本字串：`pyproject.toml`、schema、`.iss`、`docs/llms.txt`、首頁 `softwareVersion`、首頁新聞、`docs/index.html` 的「0.21.0 beta」文字攏換做同一个版本（`tests/test_landing_stats.py` 已釘 `llms.txt`）

### 網站與文件

- [ ] 手機／平板選單毋會看袂著下半部、`/grammar/` 毋橫向捲動、首頁安裝指令毋切掉（SiteUXAudit S01、S05、S06）
- [ ] `docs/*.md` 內的原始 HTML 連結佮影片用絕對路徑，`/manual/` 毋會 404（S03）；Docsify 內的文章連結加 `':ignore :target=_self'`（S04）
- [ ] 首頁影片、截圖、`docs/注音反查.png`、`docs/demo-1.png` 用 0.21 新介面重錄（S08）
- [ ] 手冊、小卡、README、`llms.txt` 的安裝表都 Android 客製 APK 擺頭一个（S14），Tab 時代的舊步驟清掉
- [ ] 網頁試拍：鍵盤陷阱、手機無法輸入的提示（S10、S11）
- [ ] `?v=` 快取版本號：每个改過的 JS／CSS 重新加版本，抑改用內容雜湊（S09）

### 資料

- [ ] 重建字典前後跑 `taigitv_words.py check`；`scripts/build_all.py` 全跑一擺，`schema/` 重新提交（`release.yml` 直接打包 repo 內已提交的 `schema/`）
- [ ] 字典已知怪詞條（`好--不`、`食 am5`、`𨑨迌 thit4`、`tsneg3` 之類）清單人工審，結果進 `scripts/orthography_overrides.tsv`／審核表
- [ ] 含 Ext-B 字的詞（𨑨迌、𤆬頭的）佇全羅整句也有讀音（`build_wordlist.py` 範圍）

### 驗證

- [ ] `uv run pytest`、`uv run pytest -m real_rime`、`uv run ruff check scripts/ tests/`、`node --test tests/js/` 全綠
- [ ] 正式站（`taigi.anatomind.com`）部署後驗證首頁、`/guide.html`、`/manual/`、`/try/`、`/convert/`
- [ ] Windows、macOS 實機試裝（macOS 到今維護者無實機）

## 1.0 以後

- 預測下一个詞：加權學習個人用詞、擴大預測語料
- Emoji：持續擴大台語詞 Emoji（人工審核）
- 個人化學習：寫入／壓縮用 append，毋是逐擺重寫全檔；選字鍵選的也記（F08）
- 輸入體驗：萬用查字 `?` 佇無調詞後的 fallback、`;` 造詞改名佮顯示讀音、查詢模式內選字鍵（F15、F19、F20）
- 效能：toneless／long_word／LKK 比對減少逐鍵 filter 成本（F23）
- 台語語音輸入整合（搭配 Whisper 或意傳 ASR）
- HTML ruby 輸出、IVS 標音輸出（等字型 IVS 對照表）
- 與意傳輸入法互通詞庫（有社群需求才做）
- iOS：無計畫自家 App；有需求時評估 iRime（Rime 前端）部署路線
- 網站：獨立 1200×630 分享圖、vendor 化第三方 JS（SRI）、`landing.js` 去 jQuery（S23、S25）
- 自研輸入法引擎／離開 Rime、方音符號（TPS）輸入、商店上架原生 App：明確不做（見 PLAN §9-4）
