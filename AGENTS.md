# AGENTS.md — rime-phah-taibun 寫台文 專案指引

> 本檔是本專案**唯一的事實來源**（single source of truth）。
> 它優先於全域預設與任何工具的習慣設定。更新專案指引時，改這裡。

## 專案概述

**寫台文** (Siá Tâi-bûn)（舊名：拍台文）— 基於 Rime 輸入法引擎的台語（臺灣閩南語）輸入法方案，核心目標是讓「會講台語但不太會打」的人也能輕鬆書寫台文。

**差異化定位**：不同於現有台語 Rime 方案與其他台語輸入法，本方案聚焦於：
1. 漢羅混寫為預設輸出（依 LKK 李江却用字規範）
2. POJ/TL 雙拼音系統**模糊輸入**（不用選系統、聲調可省略）
3. 候選區永遠顯示「漢字 + 拼音註解」，降低使用門檻
4. 多種輸出模式切換（漢羅、全羅 × TL/POJ；Telex 調鍵平行方案）
5. 華語反查台語讀音（注音反查）

**平台**：Linux（fcitx5-rime / ibus-rime 原生）、Windows（小狼毫 Weasel + 安裝包）、macOS（鼠鬚管 Squirrel + curl 腳本）、Android（最省事＝姊妹 repo `soanseng/rime-trime-taigi` 發佈的客製 APK「寫台文 Trime」，寫台文＋注音＋嘸蝦米預裝；或官方 Trime / fcitx5-android 用一鍵包，雙包並行：`PhahTaiBun-Trime.zip`＝寫台文＋注音＋反查依賴，`PhahTaiBun-Trime-liur.zip`＝再加嘸蝦米，附 `LIUR-PROVENANCE.txt` 標示來源）。

## 技術棧

| 層 | 語言 | 用途 |
|---|------|------|
| Rime schema | YAML | 輸入法方案定義、speller algebra、字典格式 |
| Runtime 腳本 | Lua | 候選過濾、輸出模式切換、漢羅轉換、反查、依讀音查字、符號、輕聲、推薦 |
| 資料前處理 | Python 3.10+（uv 管理） | ChhoeTaigi CSV / KipSutian ODS / 7 語料庫 → Rime dict 轉換、詞頻統計、LKK 用字表解析 |
| 發佈 | Shell / PowerShell / Inno Setup | Linux install.sh、macOS install_macos.sh、Windows install_windows.ps1 + .iss |

## 目錄結構

```
rime-phah-taibun/
├── AGENTS.md                     # 本檔（唯一事實來源）
├── PLAN.md                       # 技術規劃（§9 = 改進計畫）
├── roadmap.md                    # 1.0 檢查表＋1.0 後清單
├── README.md                     # 使用者文件（雙語）
├── CONTRIBUTING.md / SECURITY.md
├── pyproject.toml / uv.lock      # Python 專案設定（uv + ruff + pytest）
├── rime.lua                      # Lua 模組註冊（舊版 librime-lua 相容）
│
├── schema/                       # Rime 方案檔（部署到 ~/.config/ibus/rime/ 等）
│   ├── phah_taibun.schema.yaml       # 主方案（漢羅、全羅、TL/POJ 切換）
│   ├── phah_taibun_telex.schema.yaml # Telex 調鍵方案（共用主字典）
│   ├── phah_taibun_fluency.schema.yaml # 寫台文・連打：繼承主方案（__include），只把 express_editor 換回 fluency_editor（選字只確認進組字，Space／Enter 整句上屏；以 `phah_taibun_commit/return_roman: false` 讓 Return 送出組好的句子，主方案預設送照打的羅馬字）；桌面三平台安裝器出貨並註冊，Android 一鍵包不含；version 與其他方案同步
│   ├── phah_taibun.wordlist          # 全羅整句詞界用詞表（build_wordlist.py 產生；語料分開寫的片語讀音前加 ~，Lua 切詞時略過）
│   ├── homograph_hints.txt           # 同字異音提示資料（build_homograph_hints.py 產生）
│   ├── phah_taibun.dict.yaml         # 主字典（217,458 詞條）
│   ├── phah_taibun.gram              # 組句搭配表（librime-octagram；build_grammar.py 產生，二進位，免手改）
│   ├── phah_taibun_predict.db        # 預測下一个詞（librime-predict；build_predict.py 產生，二進位，免手改）
│   ├── hanlo_rules.yaml              # LKK 漢羅分類表
│   ├── hoabun_map.txt                # 華語對照（反查顯示用）
│   ├── lighttone_rules.json          # 輕聲規則（111 條）
│   ├── moe700.yaml                   # 教育部 700 推薦用字
│   └── default.custom.yaml           # 預設配置（含 switcher/save_options）
│
├── lua/                          # 25 個 Lua 模組（一功能一檔；rime.lua 逐一註冊，symbols／emoji_menu 例外：資料大，由 menus 等按 ` 才載入）
│   ├── phah_taibun_filter.lua        # 核心：拼音註解 + 輸出模式 + 漢羅轉換
│   ├── phah_taibun_input.lua         # 輸入前處理 processor
│   ├── phah_taibun_commit.lua        # 送出 processor
│   ├── phah_taibun_data.lua          # 共用資料/工具函數
│   ├── phah_taibun_lighttone.lua     # 輕聲候選
│   ├── phah_taibun_long_word.lua     # 長詞優先
│   ├── phah_taibun_recommend.lua     # 推薦用字標記（◆/★）
│   ├── phah_taibun_origin.lua        # 原形輸出
│   ├── phah_taibun_roman_mode.lua    # 羅馬字候選只留目前拼音系統寫法（TL 模式濾 POJ 詞條、反之亦然）
│   ├── phah_taibun_emoji_slot.lua    # Emoji 候選排在前 N 個非 emoji 候選之後
│   ├── phah_taibun_synonym.lua       # 同音選字 '（已從兩個方案的 filters 鏈拿掉；檔案保留，rime.lua 仍註冊）
│   ├── phah_taibun_phrase.lua        # 查字模式 ;（依讀音查單字，不是造詞；檔名沿用舊稱）
│   ├── phah_taibun_wildcard.lua      # 萬用查字 ?
│   ├── phah_taibun_learn.lua         # 個人化學習：記選過的（漢字,讀音）成對次數，有界加成＋時間衰減（phah_taibun_learning.tsv）
│   ├── phah_taibun_lookup.lua        # 候選加 [TL: POJ:] 雙拼音註解（被動 filter，無快捷鍵）
│   ├── phah_taibun_reverse_format.lua# 反查格式
│   ├── phah_taibun_symbols.lua       # 符號選單 `
│   ├── phah_taibun_emoji_menu.lua    # Emoji 分類瀏覽（`e；Unicode 官方清單）
│   ├── phah_taibun_menus.lua         # 六个特殊輸入 translator（help/date/symbols/emoji_menu/wildcard/phrase）合一个：每个 lua_translator 每鍵固定約 2.5 ms
│   ├── phah_taibun_help.lua          # 按鍵說明 vvh
│   ├── phah_taibun_date.lua          # 台語日期 vvjit
│   ├── phah_taibun_toneless.lua     # 無調整詞優先（0.8.0）
│   ├── phah_taibun_homograph.lua     # 同字異音提示：同頁仝字多音補「文白·例詞」（homograph_hints.txt）
│   └── phah_taibun_telex.lua         # Telex 解析
│
├── opencc/                       # Emoji 詞語候選資料（rime-emoji，含 LGPL-3.0 授權）
│   ├── emoji.json / emoji_word.txt / emoji_category.txt   # rime-emoji 原檔（LGPL，勿改）
│   ├── phah_emoji.json / emoji_taigi.txt                  # 本專案：schema 用 phah_emoji.json 載兩份；emoji_taigi.txt 由 scripts/build_taigi_emoji.py 從 scripts/taigi_emoji.tsv（人工審核，詞目對教育部常用詞辭典；盧廣誠《華台對照詞典》僅供查詢核對，其內容毋收進 repo；科學詞彙查教育部學科術語對譯，備註「學科術語」，build 有 data/stti_ttg 時逐詞驗證）產生
│   └── rime-emoji-LICENSE.txt
├── scripts/                      # Python 資料處理（開發用，不隨輸入法部署）
│   ├── build_all.py               # ★ 一鍵管線：語料詞頻 → 字典 → 規則 → 驗證
│   ├── convert_chhoetaigi.py      # ChhoeTaigi CSV → dict.yaml；--normalize-dict＝build_all Step 8b 教典推薦用字正規化（舊寫法留做後選）
│   ├── orthography_overrides.tsv  # ★ 用字審核決定檔（舊寫法/讀音/新寫法/apply|deny/依據）：合房→敆房 等；改了重跑 build_all
│   ├── lkk_roman_words.tsv        # ★ LKK 羅馬字詞審核表（羅馬字/讀音/仝詞漢字寫法/scope word|char/依據）→ hanlo_rules.yaml；自動漢羅照 LKK 寫羅馬字；同音異詞毋列
│   ├── convert_kautian_ods.py     # 教育部 KipSutian ODS → kautian.csv
│   ├── build_frequency.py         # 分層詞頻統計與合併
│   ├── extract_ungian_freq.py     # 楊允言詞頻
│   ├── extract_icorpus_freq.py    # iCorpus 新聞語料詞頻
│   ├── extract_nmtl.py            # NMTL 文學語料
│   ├── extract_kipsutian_sentences.py # 教典例句
│   ├── extract_kok4hau7_freq.py   # 康軒教科書詞頻
│   ├── extract_900leku_freq.py    # 900 例句詞頻
│   ├── extract_naer_freq.py       # 國教院 TAT_MOE 整理文字檔：漢字句×臺羅句對齊 → 臺羅詞頻、單音節相連詞組、詞身份次數（ID 雜湊 1/10 held-out 毋入統計）
│   ├── ranking_bench.py       # 候選排序評測 (真 librime)：clause／困難同音短詞／短詞三層，修正・錯誤覆寫、文件群組 bootstrap、前 N 名涵蓋率；report／compare (--patch --context --typos --schema-dir)；基線 tests/fixtures/ranking_baseline.json
│   ├── build_language_weights.py # 候選模型 (猶未出貨)：字典權重＝語料 P(詞)、搭配值＝log-lift；評測結果佇 docs/0c-architecture-for-taigi.md §10
│   ├── rerank_sim.py          # 離線 N-best 重排模擬；score_llm.py 佇 GPU 機器算 LLM 分數 (干焦量，NC 模型毋出貨)
│   ├── naer_typing_bench.py       # 國教院 held-out 打字基準（TL／POJ 免調連打：第一候選漢字、全羅讀音、全羅斷詞 F1）；--gold-out 匯出轉換頁 segment-eval 金標
│   ├── build_naer_review.py       # 國教院詞條審核表 candidates（字典欠的讀音／新詞）＋ entries（apply 列 → build_all Step 3d）
│   ├── naer_lexicon_review.tsv    # ★ 國教院詞條審核表：決定 apply|deny|pending；「AI 建議」只是參考，人審了後才改 apply
│   ├── build_homograph_hints.py   # 同字異音提示 homograph_hints.txt（文白＋例詞，例詞照語料用法排）
│   ├── build_language_weights.py  # ★ 出貨排序模型（build_all 尾步 Step 11c）：字典權重改做語料詞機率（語料無的詞照「長詞不敗」抬到拆法之上；非推薦寫法、輕聲壓佇下跤）、phah_taibun.gram＝ln P(後詞|前文)/P(後詞)；原權重留 data/phah_taibun.curated.dict.yaml（網頁選詞、thak 延伸詞用）；轉兩擺會擋
│   ├── rank_model_file.py         # PHRK1 重排模型檔寫入器（int8）；train_rank_lm.py export 用
│   ├── train_rank_lm.py           # 可出貨的重排語言模型（GPU 機器；字元 Transformer 抑是微調 Apache-2.0 小模型）；分數格式佮 score_llm.py 仝款，予 rerank_sim --model scores: 量
│   ├── build_grammar.py           # 語料讀取（corpus_runs）、詞界統計 word_boundaries.tsv（build_all Step 11a2）、.gram 寫入器（dartsclone 寫 Rime::Grammar/1.0，佮官方 build_grammar 位元組相仝）
│   ├── build_predict.py           # ★ 預測下一个詞 phah_taibun_predict.db：用組句搭配表仝一批語料（build_grammar.corpus_runs），統計「詞→後一个詞」＋句首 `$`，剪枝（≥2 擺、每詞前 8）後交予 librime-predict 的 build_predict 寫 .db（無外掛工具袂使產生；build_all Step 11a3 揣無就略過）。Debian 無出 librime-plugin-predict，本機愛家己編（boost／darts／marisa／glog／X11 標頭）；tests/test_real_rime_predict.py 用 RIME_PREDICT_PLUGIN／RIME_PREDICT_TOOL 指，無就 skip
│   ├── build_phrases.py           # bigram 詞組
│   ├── build_lighttone_entries.py # 輕聲詞條
│   ├── taigitv_words.py           # 台語台新詞辭庫：fetch（爬站寫 scripts/taigitv_words.tsv 快照）／check（佮站比，有變 exit 1、連袂著 exit 2；發版前跑，亦有 .github/workflows/taigitv-words.yml 每半年（1、7 月）跑）／entries（快照→來源 TSV，build_all Step 3d 附加權重 600，免網路）
│   ├── taigitv_words.tsv          # ★ 新詞辭庫快照（id／漢羅／TL／華語／標籤）；更新流程：taigitv_words.py fetch → 看 git diff → build_all 重建字典
│   ├── build_dictionary_supplement.py # 教育部輸入法詞庫增補
│   ├── build_hoabun_map.py        # 華語對照
│   ├── parse_lkk_rules.py         # LKK 用字表 → hanlo_rules.yaml
│   ├── parse_lighttone.py         # 輕聲規則 → lighttone_rules.json
│   ├── parse_moe700.py            # 教育部 700 字 → moe700.yaml
│   ├── tl_poj_convert.py          # TL↔POJ 轉換器
│   ├── validate_dict.py           # 字典品質檢查
│   ├── curated_words.py           # 教典／STTI／地名／台語台新詞／增補詞庫「家己寫連字號連做伙」的詞 → data/joined_words.tsv（build_wordlist 的詞證據，壓過語料；build_all Step 11a4）
│   ├── build_wordlist.py          # 全羅整句詞界用詞表 schema/phah_taibun.wordlist（「詞 code|code」，Lua 一擺讀入；只收 CJK 基本區，所以含 Ext-B 字的詞袂入）；`--boundaries`（build_grammar.py `--boundaries-out` 的 data/word_boundaries.tsv：詞條佇九種語料「連字號連寫／跨詞界分開寫」次數，分開寫 ≥2 擺且 >3×連寫就是片語，標 ~）＋`--joined-words`（scripts/curated_words.py 產生的 data/joined_words.tsv：教典詞目、學科術語、地名、台語台新詞、增補詞庫自己寫連字號連做伙的，一律是詞；iTaigi 等眾人字典逐个都連，毋算）；全羅輸出詞內連字號、詞間空白，使用者打的 `-` 一律保留
│   ├── extract_identity_freq.py   # 詞身份（漢字,讀音）詞頻（iCorpus 平行語料）
│   ├── repair_bare_syllables.py   # 輕聲詞條內無調裸音節修補（裸音節會遮掉單音節查詢的 abbrev 邊）
│   ├── parse_stti.py / parse_placenames.py # 教育部學科術語（STTI）／臺灣地名 → 主字典源 TSV
│   ├── build_emoji_categories.py  # Unicode emoji-test.txt → 產生 lua/phah_taibun_emoji_menu.lua
│   ├── audit_syllable_mismatch.py # 診斷：字典漢字數佮音節數不符的詞條（人工審查用，毋是 gate）
│   ├── real_rime_select.py        # 照改過的檔案揀真引擎測試檔（tests/test_real_rime_select.py 釘揀法）
│   ├── check_lua55.sh             # Lua 5.5 語法檢查（對 lua.org 原始碼編 luac，釘 sha256；CI 跑）
│   ├── build_agent_card.py        # agent 一頁說明圖 packaging/agent/card.html → docs/agent-card.png
│   ├── download_resources.sh      # 18+ 外部資源下載
│   ├── build_trime_package.py     # ★ Trime 一鍵包：寫台文＋注音＋反查依賴（--with-liur 本機自用）；--apk-assets 烘焙主題時顯示文字轉台灣繁體（OpenCC s2twp，「台」保留）
│   ├── build_web_playground.py    # ★ 網頁試拍 docs/try/：My RIME wasm＋精簡字典（讀台文公開詞庫×主字典權重）＋寫台文/Telex＋較細的搭配表（照網頁字典、加重次數 ≥13、max_homophones 3；選詞照 data/ 的原權重副本）＋整句重排模型（有 packaging/web-engine/phah_taibun_web.rank 就用伊，無就 packaging/android/phah_taibun.rank）
│   ├── build_extension.py        # ★ 瀏覽器擴充功能打包：讀 docs/try/ 產出 → dist/extension/{chrome,firefox}/＋商店 zip（Chrome MV3 offscreen／Firefox MV2 background page）
│   ├── thak/                      # 網頁工具資料管線（vendored 自舊讀台文，ruff 排除）：build.py 產生 docs/thak/data-public（public 輸出自動接 build-lexfix＋build-runi；讀 data/orthography_pairs.tsv 標推薦寫法 p；≥2 字詞補教典主詞目讀音附佇後壁，漢→羅預設讀音毋變）、regress-r2h.mjs 回歸
│   ├── build_guide_animations.py  # ★ 使用手冊操作動畫 docs/assets/img/guide/*.svg（單檔 SVG＋CSS 動畫；場景資料＝真 librime 逐鍵實測結果，改 schema／字典後要重測；--check 測仝步）
│   ├── build_study_data.py        # 檢定練習：教育部推薦用字700 異用字 → docs/study/data/iongji.json（用字選擇、寫作檢查）
│   ├── build_listen_data.py       # 聽寫：教典例句文字＋原音（Range 讀 MOE zip，轉 32 kbps）→ docs/study/data/listen.json、docs/study/audio/
│   ├── build_grammar_page.py      # 文法筆記：grammar-notes.json → docs/grammar/index.html 靜態 HTML（SEO／LCP；改 JSON 後重跑，--check 測仝步）
│   ├── build_articles.py          # 文章專區：docs/articles/*.md（front matter：title/date/tags/summary/order）→ docs/articles/index.html＋<slug>/index.html＋sitemap；改文章後重跑，--check 測仝步
│   ├── build_guide_pages.py       # 使用說明靜態頁：docs/*.md（Docsify 內容）→ docs/manual/<slug>/index.html＋sitemap；標題 id 照 Docsify 算法，#章節舊連結猶會通；改 md 後重跑，--check 測仝步（tests/test_guide_pages.py）
│   ├── build_pronounce_data.py    # 拼音發音教學：教育部《學拼音有撇步》(refs/ PDF，版權所有毋 commit，無就自動下載) → docs/pronounce/data/lessons.json；音檔連官方網址毋轉存；入聲表第 8 調照渲染頁面人工對（uv run --with pdfplumber）
│   ├── build_article_data.py      # 讀文章：教育部《讀文章蓋趣味》01、02 59 篇 → docs/read/data/articles.json＋docs/read/audio/（32 kbps）；文字用 OpenTaigi 抽好的版面行（毋重抽 PDF）、音檔用 Lan-Lai-Oh-Taigi，兩个攏釘 commit；說明文「閩南語」→「台語」，引用刊名照原文
│   │                               #   全文羅馬字：bun scripts/thak/article-roman.mjs → docs/read/data/roman.json（括號官方讀音優先，其他轉換詞典自動轉）
│   ├── parse_moe_articles.py      # 讀文章官方讀音（o:1）＋詞彙學習 → 主字典源 TSV（build_all Step 3e；音節表擋英文夾註）
│   ├── build_check_data.py        # 寫作檢查連字符詞表：教典詞目且例句家己連字號寫的 → docs/check/data/hyphen-words.json（改字典後重跑）
│   │                               #   規則評估（教典台文/台羅/華語、教會公報、十項管見）：bun scripts/thak/check-eval.mjs
│   │                               #   讀文章官方讀音 TL→漢 回歸（exact-match 基準）：bun scripts/thak/article-r2h.mjs
│   │                               #   漢→羅分詞評測（教典例句金標：詞段 F1＋預設讀音）：bun scripts/thak/segment-eval.mjs
│   ├── build_tts_model.py         # 轉換頁語音：MMS-TTS nan ONNX（釘 revision＋sha256）→ 細版 int8／原版 fp16 權重 → 切塊 ≤20 MiB → docs/tts/（uv run --with onnx --with 'numpy<2.4'）
│   ├── build_rime_emoji_review.py # rime-emoji 4,669 个華語詞逐鍵審查 → scripts/rime_emoji_review.tsv（done/native/none/rejected/skip）；靠本機 data/naer_ctw_cache.json＋教典 CSV 產生（開發用，毋是 CI），tests/test_taigi_emoji.py 驗逐鍵有狀態
│   └── install_linux.sh / install_macos.sh
│
├── data/                          # 原始資料（gitignore，不下載不進 repo）
├── docs/                          # 網站（Cloudflare wrangler 部署 taigi.anatomind.com）+ 使用文件
│   ├── try/                       # 網頁試拍：引擎＋pack（build_web_playground.py 產生）、練習/考試/記錄（practice*.js）
│   ├── convert/ vocab/ grammar/   # 網頁工具頁：漢羅⇄羅馬字轉換、詞彙查詢、文法筆記（共用 docs/thak/js/main.js）；轉換頁有「🔊 唸予我聽」（預設關，tts-core.js／tts.js／ui/tts.js）
│   ├── read/                      # 讀文章：《讀文章蓋趣味》59 篇漢羅／台羅／白話字／對照、全文＋詞彙音檔；連 try 打字練習（?article=）、聽寫（?listen=article:）
│   ├── articles/                  # 文章專區（技術分享等，漢羅寫、taigi-check --style hanlo 檢查）：*.md 原稿、img/ 說明圖、產生的 <slug>/index.html；舊 guide.html#/articles/… 由 guide.html 轉來
│   ├── tts/                       # 語音模型（build_tts_model.py 產生）：manifest.json＋parts/ 含雜湊切塊（Cloudflare 單檔上限 25 MiB；_headers 永久快取）
│   ├── thak/                      # 工具共用 JS/CSS/data-public（2026-10 由 soanseng/thak-tai-bun subtree 併入；舊 /thak/ 由 _redirects 301 去 /convert/）
│   └── _redirects                 # Cloudflare 靜態資產轉址
├── packaging/                     # windows（Inno Setup .iss）/ macos（pkg 腳本）/ android（Trime 包說明＋trime.custom.yaml 排版 patch）/ browser-extension（STORE.md 商店上架資料）/ web-engine（網頁引擎＝My RIME 0.10.9，librime 換 1.17.0，＋librime-octagram＋librime-predict＋librime-phah-rank 的 Dockerfile＋patch；官方 npm 版三个外掛攏無；堆疊愛 1 MB，預設 64 KB 部署字典就崩；重排愛 wasm SIMD，無就超過 100 ms；My RIME 的 api.cpp 無預編輯字串就袂回報候選，愛 patch 才有預測選單）
│                                   # librime-phah-rank/：整句重排外掛（phah_rank_filter；librime ≥1.17），模型 android/phah_taibun.rank 入 Trime APK、Windows Transformer 版（packaging/windows/engine.ps1 換小狼毫 0.18 的 rime.dll；.github/workflows/windows.yml 建兩个安裝包並真裝真拍）、Linux install.sh（librime ≥1.17 編外掛，PHAH_TRANSFORMER=yes/no）；重排版方案設 max_sentences，phah_taibun_chain 佇外掛失效時干焦留一个整句；tests/test_real_rime_rank.py 用 RIME_PHAH_RANK_PLUGIN
├── extension/                     # 瀏覽器擴充功能原始碼（build_extension.py 打包）：content script 浮動候選框、engine-host（worker RPC）、controller、popup
├── agent/taigi-check/             # AI agent 台文檢查：SKILL.md＋scripts/taigi.mjs（CLI／程式庫：check、fix、roman、han、quiz、bundle；--style hanji|hanlo|tl|poj）＋scripts/mcp.mjs（stdio MCP，無相依）
│                                   #   直接 import docs/check/check-core.js、docs/thak/js/dict.js；資料來源順序：包內 site/（離線包，release.yml 打 taigi-check.zip）→ repo docs/ → taigi.anatomind.com 靜態檔鏡像（ETag，一工一擺；毋用 Worker，維持 Cloudflare 免費方案）
│                                   #   使用說明 docs/agent.md；一頁說明圖 packaging/agent/card.html → docs/agent-card.png（scripts/build_agent_card.py）
│                                   #   quiz＝台語能力小考（教典例句 study/data/listen.json 照 seed 抽；scoreQuiz 改分）；模型考試結果文章 docs/articles/（Docsify 側欄「文章」）
│                                   #   改 check-core／dict.js 的 export 愛顧 agent 相容（tests/js/agent-taigi.test.mjs）
├── .github/workflows/             # ci.yml（push main／PR：跑佮 release.yml verify 仝組檢查，含 tag／版本一致 gate）、release.yml（tag 發版）、emoji-check.yml、taigitv-words.yml
├── install.sh                     # Linux／macOS 入口：偵測系統後 exec scripts/install_linux.sh／install_macos.sh（單一實作在 scripts/）
├── install_windows.ps1            # Windows PowerShell 互動安裝（PhahTaiBunSetup.exe 由 packaging/windows/phah-taibun.iss 建）
└── tests/                         # pytest（約 67 個測試檔＋conftest/rime_smoke.cpp）
    ├── test_real_rime.py          # ★ 真 librime 整合測試（無 librime 則 skip）
    ├── test_real_rime_naer.py     # ★ 真 librime 國教院打字基準棘輪（tests/fixtures/naer_typing_baseline.json；無 data/naer 則 skip）
    ├── test_android_package.py    # ★ Trime 一鍵包內容＋真引擎部署 smoke（無 liur checkout／無系統 rime-data 則 skip）
    ├── test_web_playground.py     # 網頁試拍選詞（詞身份、語料優先、單字門檻）＋元件清單只引用有出貨的模組
    ├── test_browser_extension.py # ★ 瀏覽器擴充功能：套件靜態檢查（manifest/CSP/pack/zip）＋ -m e2e 真 Chromium 打字（uv run --with playwright；無 playwright/Chromium 則 skip）
    ├── test_try_practice.py       # node --test tests/js/：練習比對（TL/POJ 等價、對位、評分）、來源、本機記錄
    │                               #   含 check-corpus.test.mjs：教典 200 句誤報率／華語檢出率門檻（寫作檢查規則把關）
    ├── test_thak_tools.py         # bun 跑轉換工具羅→漢回歸斷言
    ├── test_convert_page_e2e.py   # -m e2e 真 Chromium：轉換頁模組慢到（3 秒）時一開就點「羅→漢」，方向袂使落空（無 Chromium/jQuery CDN 則 skip）
    ├── test_tts_assets.py         # 語音模型部署把關：docs/ 逐檔 ≤25 MiB、切塊合起來 sha256 對、parts 檔名含版本
    ├── test_pronounce_page.py     # 拼音發音教學：課程涵蓋韻母/聲母/聲調/變調/POJ、逐題有音檔、官方網址、第 8 調照書面
    ├── test_build_article_data.py # 讀文章：版面重組（右欄續文、作者、私用區字）、目錄篇數、音檔一對一
    ├── test_read_page.py          # 讀文章頁：出處標示、資料連結、導覽
    ├── test_parse_moe_articles.py # 讀文章官方讀音 → 字典源（輕聲 --、英文夾註排除）
    ├── test_real_rime_articles.py # ★ 真 librime：讀文章語料零「找不到」（全頁候選）＋ top-1 棘輪（tests/fixtures/article_baseline.json；已知例外 KNOWN_MISSES）
    ├── test_guide_animations.py   # 使用手冊動畫：SVG 佮產生器仝步、手冊有引用、減少動態時有靜態畫面
    ├── test_site_pages.py         # 全站導覽一致、工具頁 SEO 掛佇主站、舊 /thak/ 轉址
    ├── test_articles.py           # 文章專區：網頁佮 Markdown 仝步、站內連結佮圖攏揣會著
    ├── test_landing_stats.py      # 首頁統計＋README／使用說明／llms.txt／research 手抄數字（詞條數、Lua 模組數、版本）佮實際檔案仝步
    ├── test_lua_filter*.py        # Lua 模組測試
    ├── test_frequency.py / test_validate.py / test_dict_conversion.py …
    └── rime_smoke.cpp             # C++ smoke
```

## 關鍵外部資料來源（授權摘要）

| 資料 | 來源 | 授權 |
|------|------|------|
| 台華線頂對照典 | ChhoeTaigi/ChhoeTaigiDatabase | CC BY-SA 4.0 |
| 教育部台語辭典（KipSutian） | ChhoeTaigi/KipSutianDataMirror | CC BY-ND 3.0 |
| 台日大辭典 | ChhoeTaigi/ChhoeTaigiDatabase | CC BY-NC-SA 3.0（非商用） |
| 甘字典 | ChhoeTaigi/ChhoeTaigiDatabase（KamJitian.csv） | CC BY-NC-SA |
| iCorpus 臺華平行新聞語料 | Taiwanese-Corpus/icorpus_ka1_han3-ji7 | CC BY 4.0（README 明載） |
| 國教院 TAT_MOE「整理文字檔」（data/naer/apply-template.xlsx，26K 例句漢字＋臺羅） | 申請取得 https://tggl.naer.edu.tw ；教育部閩南語語音語料庫建置計畫，計畫主持人廖元甫教授 | 依申請條款**必須標示出處**：Liao, Y.-F. (2022). TAT_MOE Corpus [2022]. Ministry of Education. (Available online at https://tggl.naer.edu.tw. Retrieved on 2026-12-15)；論文 Taiwanese Across Taiwan Corpus And Its Applications。原檔不進 repo，僅出貨衍生詞頻／提示 |
| NMTL 台語文學 2,169 篇 | Taiwanese-Corpus/nmtl_2006_dadwt | 專案維護者確認可用（2026-12-16）；組句搭配表統計用 |
|白話字文獻館（pojbh）|Taiwanese-Corpus/Khin-hoan_2010_pojbh|專案維護者確認可用（2026-12-16）；組句搭配表統計用|
|國校仔課本（康軒、真平、巧兒、安可、翰林）|Taiwanese-Corpus/kok4hau7-kho3pun2|專案維護者確認可用（2026-12-16）；詞頻（康軒）＋組句搭配表|
| 楊允言詞頻 (2009) | Taiwanese-Corpus/Ungian_2009_KIPsupin | 專案維護者確認可用，含網頁試拍字典選詞（2026-10-07）；需註明出處 |
| LKK 用字表 | 李江却基金會 Google Sheets | 已確認可用，需註明出處 |
| rime-liur Lua 模組 | ryanwuson/rime-liur | 已確認可使用，需註明出處（PLAN §8） |
| KeSi POJ↔TL | i3thuan5/KeSi | MIT |
| rime-emoji（opencc 詞庫） | rime/rime-emoji | LGPL-3.0 |
| emoji-test.txt（分類選單） | Unicode.org emoji-test 15.1 | Unicode License |
| 教育部輸入法詞庫增補 | luke871016/Taigi-Input-method-dictionary-supplement | CC BY 4.0 |
| 教育部學科術語臺灣台語對譯（STTI） | stti.moe.edu.tw（ttg_20241219.ods，僅取台語欄） | 教育部網站資料開放宣告（https://stti.moe.edu.tw/website-information-opening-announcement/?lang=sutgi）：無償、非專屬、可再授權，重製／改作／公開傳輸皆可，須註明出處、不得惡意變更原資訊（頁尾另有 All rights reserved，以開放宣告為準） |
| 公視台語台「台語新詞辭庫」 | https://www.taigitv.org.tw/taigi-words（專家學者定期討論的新興詞彙，約 2,100 詞；只取漢羅、TL 讀音、對應華語、標籤；快照 scripts/taigitv_words.tsv 進 repo，併入主字典，亦供 emoji 詞表「台語台新詞」備註驗證） | CC BY 4.0（網站明載）；須標示出處「公視台語台台語新詞辭庫」 |
| 教育部以本土語言標注臺灣地名 | language.moe.gov.tw 地名計畫成果（*_list.zip，僅取台語欄） | CC BY 3.0 TW |
| 芫荽字體 | ButTaiwan/iansui（ChhoeTaigi/iansui 為 fork） | SIL OFL 1.1（建議安裝；Android App 內附原版 v1.020，候選＋註解字型） |
| Meta MMS-TTS 台灣台語（白話字 POJ；轉換頁語音） | facebook/mms-tts-nan；ONNX 轉換 willwade/mms-tts-multilingual-models-onnx | CC BY-NC 4.0（非商用） |
| 教育部《讀文章蓋趣味》01、02（文章＋音檔；官方讀音併入主字典） | 文字：OpenFormosa/OpenTaigi（釘 commit）；音檔：Taiwanese-Corpus/Lan-Lai-Oh-Taigi mp3/04 | 著作權屬教育部；使用者同意標示出處後轉 32 kbps 放網站、官方讀音收入主字典（2026-10-16）；頁面標明出處 |

**授權原則**：字典資料 per-source 保持分離標示；NC 來源（台日大辭典、甘字典）不得進入商業發佈版本。LICENSE 檔內含 per-source 對照表。

## ChhoeTaigi CSV 欄位對照

- `KipInput`: 教育部羅馬拼音（數字調號，如 `tsit8-e7`）
- `PojInput`: 白話字（數字調號，如 `chit8-e7`）
- `KipUnicode` / `PojUnicode`: Unicode 調號版
- `HanLoTaibunKip` / `HanLoTaibunPoj`: 漢羅台文
- `HoaBun`: 對應華文

KipInput 注意：2.8% 含 `/` 多音變體、0.8% 含 `(替)` 替代音、1.1% 含 `--` 連讀輕聲、聲調 1-9（1、4 有無標記情況）。

## 編碼與設計原則

1. **字典以 TL 為內部正規化格式**，POJ 透過 speller algebra derive 對應。
2. **聲調以數字存儲**，去調版由 derive 自動生成（`derive/[1-9]$//`）。
3. **漢羅轉換是 Lua filter 層的責任**，不改字典。
4. **詞頻以整數權重存字典第三欄**，越大越優先。
5. **教育部 CC BY-ND 資料可進主字典與反查字典**，保留來源標示。
6. **詞身份 = (漢字文本, 正規化 TL 讀音) 成對**。只有漢字或只有讀音都不構成身份——`重/tîng` 與 `重/tāng` 是兩個詞，任何去重、推薦、學習計數不得合併。（PLAN §9-D）
7. **長詞不敗**：整詞袂使輸予拆做幾若个詞硬鬥。出貨字典是機率權重（build_language_weights.py）：語料無看過的詞典詞抬到上好拆法之上（`composition_floor`），每詞固定懲罰；轉換前的原權重猶照 `enforce_long_word_invariant`（PLAN §9-A）。
8. **使用者字典只學你選過的詞**（enable_encoder 關閉），不從輸入歷史造新詞。

## 開發環境

- OS: Linux（輸入法框架 fcitx5-rime 或 ibus-rime）
- Python: 3.10+（**uv** 管理虛擬環境與依賴）
- Linter/Formatter: **ruff**（設定在 pyproject.toml）
- 測試: **pytest**（`uv run pytest`）；librime 整合測試需系統 librime（否則 skip）
- 系統依賴：華語反查需 `terra_pinyin.dict.yaml` 與 `bopomofo_tw` 方案（`bopomofo.schema` 的字典就是 terra_pinyin，上游無獨立 bopomofo dict）（Arch: `rime-terra-pinyin` + `rime-bopomofo`；Debian: `rime-data-*`；CI 於 release.yml 安裝）

## TDD 開發流程（強制）

Red → Green → Refactor：

1. **RED** — 先寫會失敗的測試，定義期望行為
2. **GREEN** — 寫最少程式碼讓測試通過（不多不少）
3. **REFACTOR** — 保持綠燈下重構

規則：
- 永遠先寫測試再寫實作；PR 不接受沒有對應測試的實作。
- 每次只加一個測試，通過後才寫下一個。
- GREEN 寫最簡實作；醜沒關係，先過。
- REFACTOR 後必跑 `uv run pytest`。
- 每 ~50 行新邏輯跑一次完整測試。
- 覆蓋率目標 80%+（`uv run pytest --cov=scripts`）。

## 常用指令

```bash
# === 環境 ===
uv sync                                # 安裝所有依賴

uv run pytest                          # 日常全套（addopts 自動跳過 real_rime 真引擎與 e2e，約 1 分鐘）
uv run pytest -m real_rime -n 4 --dist loadgroup  # 干焦真 librime 整合測試（平行；-n auto 加文章分片會開傷濟引擎、予系統刣掉；無 -n 約 6 分鐘；國教院棘輪約 20 分鐘，單獨跑較穩；部署結果佮 smoke 執行檔快取佇 ~/.cache/phah-taibun/real-rime，干焦改 Lua 毋免重編字典；文章語料照 CPU 數除 worker 數分片，RIME_TEST_JOBS 調）
uv run python scripts/real_rime_select.py   # 照對 main 以來改過的檔案揀真引擎測試檔來跑（--dry-run 干焦印；-- 後壁交予 pytest）
bash scripts/check_lua55.sh            # Lua 5.5 語法檢查（Arch 的 librime-lua；CI 嘛跑）
uv run pytest -o addopts=''            # 全部（日常＋real_rime＋e2e; release 前跑）
uv run pytest tests/test_xxx.py -x     # 單檔，遇錯即停
uv run pytest --cov=scripts --cov-report=term-missing
uv run ruff check scripts/ tests/      # lint
uv run ruff format scripts/ tests/     # format

# === 台語台新詞辭庫（發版前）===
uv run python scripts/taigitv_words.py check   # 有新詞就 exit 1；再 fetch、看 diff、build_all 重建

# === 網頁工具（改字典後照順序重跑再 commit）===
uv run python scripts/thak/build.py --mode public --out docs/thak/data-public   # 轉換／詞彙查詢；自動接 lexfix＋runi
uv run python scripts/build_web_playground.py   # 網頁試拍 docs/try/；需 docs/thak/data-public/dict.json、data/*_freq.tsv 與 data/orthography_pairs.tsv（推薦寫法入選，舊寫法綴入做較低候選）
#   換引擎才加 --my-rime-dist <dist/>（引擎檔 vendor 進 docs/try/）：rime.js/wasm/data 用 packaging/web-engine/Dockerfile 編（含 octagram、predict、phah_rank），worker.js 用 npm @libreservice/my-rime@0.10.9 原版
python3 -m http.server 8000 --directory docs    # 開 http://localhost:8000/try/ 實測

# === 國教院 TAT_MOE（data/naer/apply-template.xlsx，申請取得，毋入 repo）===
uv run pytest tests/test_real_rime_naer.py -m real_rime -s   # TL／POJ 打字基準開發集棘輪（約 20 分鐘；刣掉基線檔重起基）
NAER_FINAL_TEST=1 uv run pytest tests/test_real_rime_naer.py -m real_rime -s -k final   # 最後測試集：毋看錯誤、毋調參，干焦報分數
uv run python scripts/build_naer_review.py candidates --identity data/naer_identity.tsv --dict schema/phah_taibun.dict.yaml --review scripts/naer_lexicon_review.tsv
uv run python scripts/naer_typing_bench.py --input data/naer/apply-template.xlsx --gold-out data/naer_gold.tsv && bun scripts/thak/segment-eval.mjs data/naer_gold.tsv

# === 讀文章（docs/read/；教育部《讀文章蓋趣味》）===
uv run python scripts/build_article_data.py     # 文章 JSON＋音檔（--skip-audio 干焦重建 JSON）；快取佇 data/article-cache/
bun scripts/thak/article-roman.mjs             # 全文台羅／白話字（改轉換詞典 dict.json 或文章 JSON 後重跑）

# === 資料前處理（首次需先下載資源）===
chmod +x scripts/download_resources.sh && ./scripts/download_resources.sh
uv run python scripts/build_all.py     # 一鍵管線（語料→字典→規則→驗證）
#   --data-dir / --output-dir 可覆寫路徑

# === 安裝（自動偵測 fcitx5/ibus）===
./install.sh                           # Linux
# Windows: install_windows.ps1（需 Weasel）
# macOS:  scripts/install_macos.sh（需 Squirrel）

# === 瀏覽器擴充功能（Chrome／Firefox；改 extension/、docs/try/ 產出後重跑）===
uv run python scripts/build_extension.py      # dist/extension/{chrome,firefox}/＋phah-taibun-*.zip；上架資料佇 packaging/browser-extension/STORE.md
uv run --with playwright pytest -m e2e        # 真 Chromium 打字 e2e（無 playwright／Chromium 則 skip）
```

## 文件網站本機預覽與部署

- 文件網站來源在 `docs/`；改首頁或 Docsify 使用說明前，先本機預覽並確認首頁與 `guide.html` 可用：
  `python3 -m http.server 8000 --directory docs`，開啟 `http://localhost:8000/` 與 `http://localhost:8000/guide.html`。
- 確認使用者能從首頁看懂：安裝步驟、快捷鍵與完整操作請前往「使用說明」；Docsify 連結須能正確載入對應章節。
- 本機確認後，提交並 push 到 `main`；Cloudflare 的 Git 部署設定會執行 `npx wrangler deploy`，`wrangler.jsonc` 將 `docs/` 發佈為靜態資產。
- push 後到正式站 `https://taigi.anatomind.com/` 驗證首頁與 `https://taigi.anatomind.com/guide.html` 的 Docsify 渲染及導航。不可只以 push 成功當作部署成功。

## Rime Lua 模組載入機制

兩種載入方式**都要支援**：
1. 新式 `@*` 語法（librime-lua ≥ 2021）：schema 寫 `lua_translator@*phah_taibun_help`，自動載入 `lua/phah_taibun_help.lua`（模組回傳 `{init, func}` table）。
2. 舊式 `rime.lua` 全域註冊：使用者資料夾放 `rime.lua`，`require()` 註冊為全域變數。

**資料模組存取規則（2026-09-26 教訓）**：模組取用 `phah_taibun_data` 一律在模組頂層 `local ok, mod = pcall(require, "phah_taibun_data")`——**禁止讀 `rime.lua` 才會建立的全域變數**。schema 全 `@*` 時全域缺席不報錯，recommend 曾因此整批徽章靜默消失（其他 11 個模組皆 require、故正常）。對應測試：`test_recommend_resolves_data_via_require_without_global`；測試 stub 一律用 `package.loaded["phah_taibun_data"] = {...}` 注入（在 require 目標模組之前），不要設全域。

## 注意事項

- Lua 檔案路徑相對於 Rime 使用者資料夾；Lua 環境是沙箱，只能用 Rime API。
- **Lua 5.5 相容（2026-12-19 教訓）**：Arch 的 librime-lua 用 Lua 5.5，for 迴圈變數是唯讀，對伊賦值（`for k in … do k = … end`）編譯就失敗，`phah_taibun_data` 載入失敗 → 全羅、POJ、LKK 漢羅攏靜靜失效（1.0.2）。改寫做 `local`；`scripts/check_lua55.sh` 佇 CI 擋。
- 字典 `.dict.yaml` 修改後需重新部署。
- `hanlo_rules.yaml` 等規則檔由 Lua 初始化時載入記憶體。
- 台語一字多音（文白讀）：白讀優先，文讀次要候選。
- librime 的 `script_translator` 對「查無整詞、≥2 音節」一律自動組句（與 `enable_sentence` 旗標無關；1.6.0–1.13.1 原始碼驗證，見 tests/test_schema_config.py）；逐音節選字行為由 `tests/test_real_rime.py` 以真引擎釘住。
- 組句搭配表（`grammar:` 三个 penalty 仝值 -6.3 + `translator/max_homophones: 30` + `contextual_suggestions`；常數愛佮 build_language_weights.py 仝步，test_ranking_bench 釘）需要 librime-octagram 外掛：Linux 套件 `librime-plugin-octagram`、Trime 內建；無外掛照常會使，干焦組句無看前後文。真引擎測試（rime_smoke）載入外掛，揣無外掛就 skip。`max_homophones` 預設 1 會予搭配表無同音詞通比，袂使拿掉。
- 預測下一个詞（`phah_taibun_predict.db`＋`predictor`／`predict_translator`／`prediction` 開關）需要 librime-predict 外掛：Trime、官方 Windows／macOS 發行版含（Windows、macOS 猶未實機驗證）；Debian 無套件，`install_linux.sh` 會問愛毋愛家己編（每步明確檢查失敗就袂 `sudo install`；darts.h 愛用 librime 附的 darts-clone 版，Debian `darts` 套件是原版 Darts，編出來 .db 查詢全落空）；無外掛照常會使，干焦無預測。`prediction` 是 `reset: 1`，毋佇 `save_options`（兩个並用 reset 會蓋掉存的選擇）：每擺啟用方案預設開，關閉干焦該 session 有效。Return 干焦收預測選單，毋送出頭一个預測。預測選單毋可予長詞優先 filter 重排。國教院出處聲明愛隨 .db 一起出貨（授權使用者 2026-12-18 確認）。本機真引擎測試：`RIME_PREDICT_PLUGIN`／`RIME_PREDICT_TOOL` 指家己編的外掛佮 build_predict，無設就 skip。介紹文章佇 `docs/articles/predict*.md`。
- 輸出模式（TL/POJ、漢羅/全羅、自動/手動漢羅）自 0.4.0 起跨 session 記憶（`default.custom.yaml` 的 `switcher/save_options`，只有 F4 選單會寫入）。`emoji_conversion` 與 `prediction` 是 `reset: 1`、不在 `save_options`：每次啟用方案都回到開，關掉只對該 session 有效（兩個並用會讓 reset 蓋掉存的選擇）。組字中 `Ctrl+Shift+P`／`L`／`M` 只 `set_option`、不寫 `user.yaml`，不跨 session。文件、README、`vvh` 說明一律照這個寫。
- schema 清理（2026-12）：`phah_taibun_synonym` 濾鏡與 `melt_eng:` 區塊已從兩個方案移除（`melt_eng` 本來就無 translator／字典）；`lua/phah_taibun_synonym.lua` 檔案保留。
- 用字優先順序（2026-12-19 維護者決定，取代 2026-12 的「整句輸出漢字」）：**LKK 漢羅第一**（本輸入法有立場），教典寫法第二（LKK 無規定才照教典／多數用法）。自動漢羅整句連拍嘛照 LKK 寫羅馬字（`gua beh khi tshit tho` → 我beh去tshit-thô、新的 → 新ê）；手動漢羅照舊出漢字。實作佇 **Lua filter**（`phah_taibun_data.lkk_romanize`／`lkk_whole_word`），**毋改字典佮搭配表**：octagram 鍵干焦 ASCII＋U+4000–9FFF，字典若寫 ê／m̄ 搭配表就無法度記，組句會崩（2026-12-19 試過、真引擎 15 項退步）。資料：`scripts/lkk_roman_words.tsv`（LKK lo 詞佮伊**仝詞**的漢字寫法；同音異詞 賣／bē、血／hiat 袂使列）由 `parse_lkk_rules.py` 寫入 `hanlo_rules.yaml` 的 `hanji:`／`scope:`，教典詞內底有 LKK 字的（毋免、會曉）寫做 `keep:` 毋拆。真引擎語料棘輪（rime_smoke `run_corpus`）用手動漢羅重放，量的是組句漢字。

- **Lua 堆愈大每鍵愈慢（2026-12-21 實測）**：librime-lua 每鍵會走過整個 Lua 堆，每 MB 活的**表**約 +2 ms（閒置表亦然；調 GC 參數無效）；**字串免錢**（3 MB 字串 +0.0 ms，3 MB 表 +5.9 ms，`BENCH_BALLAST=string:N|table:N` 實測）。所以：新增常駐大表（字典、資料表、快取）前先量 `scripts/bench_keystroke.py`；大資料留成單一字串＋按需拆解（`hoabun_map`、`phah_taibun.wordlist`、`homograph_hints` 都是；`hanlo_rules` 一遍解析後只留型別表佮 LKK 衍生表）；或等用著才 `require`（`phah_taibun_symbols`／`emoji_menu` 就是按 ` 才載入，`rime.lua` 因此不預載）；快取一律要小上限。九個候選 filter 合在 `lua/phah_taibun_chain.lua`（順序＝其 STAGES）。量法：`uv run python scripts/bench_keystroke.py --reps 8`，`BENCH_DUMP=檔` 逐字比對第一頁候選，`BENCH_FULL_ROMAN=1` 量全羅模式。細節見 docs/0c-architecture-for-taigi.md §9。

## 改進計畫

目前的改進路線見 **PLAN.md §9**：演算法不變量（整詞優先權重、學習飽和/衰減、詞身份統一）、資料管線驗證閘（fatal TL→POJ 完整性、known-keys fixture、鍵集 release-diff）、品質紀律（行為不變量清單、SHA256SUMS）。Non-goals：不做方音符號輸入、不自研引擎、不做原生 App。
