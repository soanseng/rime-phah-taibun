# 寫台文 UX 分析：切換、送字、送詞

> **狀態（2026-12，0.21.0 pre-1.0）**：這份是 2026 年初的分析紀錄，保留做歷史。下面「現象」欄描述的是當時的行為；多數項目已解決，以這張狀態表為準。**內文的選字鍵（Tab 後按數字／`asdf`／`1234567890`）已被取代**：現在選字鍵是候選前的 `q w d f z x v y`（Telex 用 `1`–`8`），隨時有效、免 Tab；`;` 是造詞，不是選字鍵。
>
> | # | 狀態 | 備註 |
> |---|---|---|
> | B1／B2 `;` 當選字鍵 | ✅ 已解決 | 真引擎重放：`li2ho2;` → 「你好；」 |
> | B3 翻頁時逗號被吞 | ✅ 已解決 | 兩個方案都有 `when: paging` 中和綁定 |
> | B4 部分選取＋標點丟字 | ✅ 標點已解決；Space／`\` 與長全羅句後接標點列入 1.0 檢查表（roadmap.md） | |
> | U1 選字鍵標籤 | ✅ 已解決（`q w d f z x v y`） | 查詢模式（`?`、`;`、`~`、`vv…`）與 Telex 符號選單的標籤另列 1.0 檢查表 |
> | U2 前幾位被 emoji、羅馬字占走 | ✅ emoji 已解決；推薦徽章造成的羅馬字插隊列入 1.0 檢查表 | |
> | U3 Enter 意義不一 | ✅ 已統一（送出帶調號的照打羅馬字，`Ctrl+Enter` 送原始輸入） | |
> | U4 切換 | ✅ 單按 Shift、`Ctrl+Shift+P`／`L`／`M` 已做；emoji 開關決定維持 `reset: 1` 並從 `save_options` 拿掉（不記憶，和預測一樣）；快捷鍵切換不跨 session，只有 F4 選單會記；preedit 切換提示決定不做 | |
> | U5 說明和行為不符 | ✅ 文件已重新對齊；`Tab`／`Shift+Tab` 音節跳動隨 1.0 學習修正恢復 | |
> | U6 Ctrl+Backspace、preedit 空格 | ✅ Ctrl+Backspace 刪整個音節；含連字號輸入時的邊角與 preedit 空格消失仍在 1.0 檢查表／小問題 | |

- 範圍：主方案 `phah_taibun`（express_editor）、`phah_taibun_telex`、`phah_taibun_fluency`。
- 方法：先讀設定和 Lua，再用真 librime 1.13.1＋librime-lua 逐鍵實測（拋棄式探針 `/tmp/uxprobe/probe.cpp`，用 `simulate_key_sequence` 輸入，印出 commit、preedit、候選和 `menu.select_keys`）。
- 標 [INFERENCE] 的項目是推論，沒有實測。

## 1. 總表

| # | 嚴重度 | 現象（實測） | 根因 |
|---|---|---|---|
| B1 | P0 錯字 | `li2ho2;` 送出「李；」，不是「你好；」 | `;` 是第 10 個選字鍵 |
| B2 | P0 錯字 | 全羅模式 `tsiah8png7;` 送出「tsiah8png7；」（原始碼＋全形） | 同 B1，全羅分支取第 10 候選失敗後交給 punctuator |
| B3 | P0 漏字 | 方向鍵選到第 2 個以後的候選，再按 `,`：逗號被吃掉，選取跳回第 1 個，沒有送字 | default preset `paging_with_comma_period` 的 `when: paging` 沒有被中和 |
| B4 | P0 漏字 | 方向鍵選到只涵蓋部分輸入的候選（`tsia̍h ★`），再按 `.`：送出「tsia̍h。」，後面的 `png7` 不見 | 標點在部分選取時直接清掉組字 |
| U1 | P1 | 候選標籤顯示 `asdfghjkl;`，但直接按 `s` 只會加字母；要先按 Tab 才能選 | 選字鍵和拼音字母相同；數字被聲調占用 |
| U2 | P1 | 前幾個候選位置被 emoji、羅馬字、POJ 重複寫法占走 | filter 排序 |
| U3 | P1 | Enter 在三種情境意義不同 | editor bindings 不一致 |
| U4 | P2 | TL/POJ、漢羅/全羅、手動漢羅只能從 F4 選單切換；Shift 不切英文；Ctrl+Space 可能被框架攔走 | switch 設計 |
| U5 | P2 | 說明（`,,`/vvh）和實際行為不符：Tab/Shift+Tab、Space | help 沒有跟著改版 |
| U6 | P3 | Ctrl+BackSpace 只刪一個字母；方向鍵移到候選時 preedit 的音節空格消失 | librime 行為和顯示 |

## 2. 送字、送詞的錯誤（P0）

### B1／B2：`;` 是選字鍵

- 設定：`schema/phah_taibun.schema.yaml:161` 是 `alternative_select_keys: "asdfghjkl;"`；Telex 也一樣（`schema/phah_taibun_telex.schema.yaml:156`）。
- `a`–`l` 都在拼音字母表內，speller 會先收走，所以實際有作用的選字鍵只有 `;`（實測 F：`gua2` 後按 `a` 得到 `gua2 a`）。
- 結果是 `;` 會選第 10 個候選。候選少於 10 個時沒事（`gua2;` 送出「我；」）；候選有 10 個以上時就送錯字：

```
li2ho2  → 0:你好 … 9:李
;       → commit=[李；]
```

- 全羅模式下，`lua/phah_taibun_commit.lua:564` 的選字鍵分支會把 `selected_index` 設成 9，找不到候選後回傳 noop，最後送出「tsiah8png7；」。
- 另外，`get_candidate_at`（`lua/phah_taibun_commit.lua:103`）找得到候選時，會永久改掉 `selected_index`。漢羅模式 `:434` 的學習追蹤也走這條路，所以 `;` 會讓學習模組記錄到第 10 個候選。
- 修正：把 `;` 從 `alternative_select_keys` 拿掉，改成 `"asdfghjkl"`。Tab 選字模式在 `lua/phah_taibun_input.lua:19-24` 有自己的選字鍵表，第 10 個仍然可以用 `;` 選。

### B3：方向鍵選取後按 `,` 會吃掉逗號

- `schema/phah_taibun.schema.yaml:252-253` 只中和了 `when: has_menu` 的逗號和句號。
- default preset 還有 `{ when: paging, accept: comma, send: Page_Up }`（`/usr/share/rime-data/key_bindings.yaml:34`）。選取不在第 1 個候選時，引擎處在 paging 狀態，所以逗號會被當成上一頁送出。
- 實測：`tsiah8-png7` `{Down}` `,` 的結果是 commit 為空、hi=0，逗號沒有出現。
- 修正：加上 `{ when: paging, accept: comma, send: comma }`，句號也照做。

### B4：部分候選加標點會丟掉後面的輸入

- 實測：`tsiah8-png7` `{Down}{Down}`（選到 `tsia̍h ★`）`.` 的結果是 commit=`tsia̍h。`，`png7` 消失。
- 預期有兩種：送出「tsia̍h飯。」，或者先確認 `tsia̍h`，`png7` 留在組字區。
- 對照：按 Space 選部分候選時行為正確，`食` 確認後 `png7` 留下，再按 Space 送出「食飯」。
- 修正：標點遇到部分選取時，先 `confirm_current_selection`，再用剩下輸入的第 1 個候選補完整句，最後送出標點。也可以把標點鍵統一交給一個 Lua 函式處理。

## 3. 選字成本（P1）

### U1：要按兩個鍵才能選第 2 個候選

- 選第 2 個以後的候選有兩種方法：Tab 加選字鍵（2 鍵），或方向鍵加 Space（2 鍵以上）。數字 1–9 是聲調，不能用來選字。
- 問題在候選標籤。`menu.select_keys` 是 `asdfghjkl;`，前端會照這個顯示 a/s/d 標籤 [INFERENCE：fcitx5-rime、Weasel、Squirrel 都會用 select_keys 當標籤]。新手看到「s. 台」，按下 `s` 卻變成加字母。
- 實測 V：`tsiah8` 已經有聲調，再按 `2` 會變成 `tsiah82`。這是無效輸入，候選也不會變。這個空檔可以拿來選字。

**建議（可以並用）**

1. **聰明數字**：最後一個音節已經有聲調數字時，再按數字就是選字（`tsiah8` `2` → 選第 2 個）。沒有聲調時，數字照舊是聲調。這樣不會和聲調衝突。要釘的邊界情況：`--` 輕聲、連字符後面、Telex（Telex 的聲調在字母上，數字永遠可以用來選字）。
2. **標籤和真正的按鍵一致**：設 `menu/alternative_labels`（或前端支援的 label 設定），或在說明裡明寫「Tab 後按 asdf」。目前的提示要按了 Tab 才會出現。
3. Tab 模式保留給熟手。

### U2：候選位置被占

實測的前 6 個候選：

```
li2ho2      0:你好 1:🙂️ 2:你 3:🫵🏻 4:子
tai5-uan5   0:台灣 1:🇹🇼 2:臺員 3:臺灣 4:tâi
tsiah8      0:食 1:tsia̍h ★ 2:炸 3:chia̍h ★ 4:炙      ← TL 模式也出現 POJ 寫法
gua2        0:我 1:guá 2:góa 3:guá〔羅馬字原文〕   ← 同一個音占 3 格
```

- emoji 固定插在第 2 位（`simplifier@emoji_conversion`，`schema/phah_taibun.schema.yaml:80`）。
- TL 模式也出現 POJ 羅馬字候選。`lua/phah_taibun_filter.lua:366-381` 會給 lo 讀音加羅馬字候選，但 TL 和 POJ 兩種寫法都會出來 [INFERENCE：來源是字典的 POJ derive，沒有依 `poj_mode` 過濾]。
- 註解同時顯示 `[TL:… POJ:…]`，候選框變得很寬。

**建議**：
- emoji 改到第 4 個以後，或用 `emoji_conversion` 的 `tips`/`tags` 讓它只在詞尾出現。
- 依 `poj_mode` 只保留一種羅馬字候選。
- 註解只顯示目前使用的拼音系統（POJ 模式才顯示 POJ）。
- 「原文」候選只保留一個。

## 4. Enter／Space 的語意（P1）

| 情境 | Space | Enter | Ctrl+Enter |
|---|---|---|---|
| 主方案 漢羅 | 第 1 候選 | **漢字**（和 Space 一樣，`commit_composition`） | 原始碼 `tai5uan5` |
| 主方案 全羅 | 羅馬字（有大寫） | 照打的羅馬字 `tsia̍h-pn̄g` | 原始碼 |
| Telex 漢羅 | 第 1 候選 | **數字調原始碼** `tai5-uan5`、`gua1beh3`（`commit_raw_input`，`schema/phah_taibun_telex.schema.yaml:285`） | `commit_script_text` |
| 說明 vvh | 「確認（整句連打）」 | 「整句上屏」 | 「原始輸入」 |

- 主方案漢羅模式的 Enter 和 Space 一樣，等於浪費一個鍵。
- Telex 的 Enter 送出數字調原始碼，使用者用不到，也和主方案不一致。

**建議（要你決定）**：Enter 統一成「送出帶調號的羅馬字」，例如 `Tâi-uân`。全羅模式現在已經是這樣。漢羅寫作者想臨時寫一個羅馬字詞時，就不用再按 Tab 加 `\`。Ctrl+Enter 保留原始碼。

## 5. 模式切換（P2）

- **中英切換**：`Shift_L/Shift_R: noop`（`schema/phah_taibun.schema.yaml:34-36`，commit `623fd21`）。原因是 `phah_taibun_input` 先攔下 Shift+字母做大寫，ascii_composer 只看到 Shift 按下又放開，會被誤判成切換 [INFERENCE]。
  - 目前只能用 `Ctrl+Space`（`:241`），但這是 fcitx5 預設的「切換輸入法」鍵，很可能根本傳不到 Rime [INFERENCE]。
  - 嘸蝦米和注音使用者習慣按 Shift 切換。建議在 `phah_taibun_input` 記錄「Shift 期間按過字母」，只在單按 Shift 時切換 ascii_mode。另外加一個不衝突的備援鍵，例如 `Control+Shift+space` 或 `Shift+space`。
- **TL/POJ、漢羅/全羅、手動漢羅**：只能從 F4 選單切換，要 3 鍵以上，而且沒有狀態提示。
  - 建議給 key_binder 加直接切換鍵，例如 `Control+Shift+1/2/3` 對應 `toggle: poj_mode / full_romanization / hanlo_manual`。
  - 切換時讓 preedit 的 prompt 顯示〔POJ〕〔全羅〕，持續約 1 個組字週期。
  - 每個詞的臨時覆寫 `\` 已經有了，這部分很好。
- **emoji**：`reset: 1`（`:30`）和 `save_options`（`schema/default.custom.yaml:15`）同時存在，重開以後以哪一個為準不清楚 [INFERENCE]，建議擇一。

## 6. 說明和實際不符（P2）

- `lua/phah_taibun_help.lua:18`：「Tab / Shift+Tab 移動音節選取範圍」。實際上有候選選單時，Tab 一定進入選字模式（`lua/phah_taibun_input.lua:91-98`）；Shift+Tab 實測沒有任何變化。
- `:17`：「Space…整句連打：打完整句再按」。主方案是 express_editor，選到涵蓋全部輸入的候選就直接送出；整句連打是 `phah_taibun_fluency` 的行為。
- `lua/phah_taibun_input.lua:222` 的註解還寫「pass to fluency_editor」，主方案已經不是 fluency_editor。

## 7. 小問題（P3）

- `Ctrl+BackSpace`（`back_syllable`）實測只刪掉一個字母（`pak` → `pa`），候選跟著變成「我欲齒滓飽」。改用 Lua 刪掉整個音節，或改成 `Control+BackSpace: back_syllable` 加 `Shift+BackSpace`。
- 方向鍵移動選取時，preedit 從 `tsiah8 png7` 變成 `tsiah8png7`，音節空格消失，看起來像輸入壞掉。
- 按 Left 把游標移進句中以後，切分會依游標位置改變（第 2 次 Left 後首選變成「我欲齒滓飽」）。這是 Rime 原本的行為，但新手會以為是錯字。

## 8. 表現好的部分（保留）

- 無調整句：`guabehkhitaipak` + Space 得到「我欲去臺北」。
- 部分選字後，其餘輸入繼續組字：Tab `d` 選「我」，剩下的首選是「欲去臺北」。
- 有候選選單時，`-` 不會翻頁，連字符可以正常打。
- 標點直接送出首選加標點：`你好，`、`我？`、`我！`。
- 全羅模式句首自動大寫：`Guá-beh-khì-tâi-pak`。
- `'` 同音選字、Escape 清空，都正常。

## 9. 建議順序

1. **P0 修錯**（低風險，行為只會更正確）：B1 把 `;` 從選字鍵拿掉；B3 中和 paging 狀態的逗號、句號；B4 部分選取加標點不丟字。每一項都在 `tests/rime_smoke.cpp` 加真引擎情境，釘住送出內容。
2. **選字成本**：聰明數字（U1）加上依模式過濾候選（U2）。這會改變行為，要先決定。
3. **Enter 統一**（U3）和**切換鍵**（U4）。這會改變習慣，要先決定。
4. **說明同步**（U5），和上面的改動一起做。

## 10. 實作結果（分支 `ux-analysis`）

| # | 做法 | 驗證（真 librime，`tests/test_real_rime.py`） |
|---|---|---|
| B1/B2 | `alternative_select_keys` 改成 `1234567890`，`;` 回到標點 | `test_semicolon_is_punctuation_not_the_tenth_candidate` |
| B3 | 補 `when: paging` 的逗號、句號中和綁定 | `test_punctuation_after_partial_selection_keeps_the_rest_of_the_input` |
| B4 | `phah_taibun_commit.lua`：部分選取後按標點，先逐段確認剩下輸入，再重送標點鍵 | 同上 |
| U1 | `phah_taibun_input.lua`：Tab 後 1-9/0 選字（asdf 保留為別名）；聲調打好後再按數字直接選字，含 Telex 的 `taid`；沒打聲調的數字仍是聲調；`` ` `` `;` `~` `?` `vv` 輸入不套用 | `test_digit_after_a_finished_tone_selects_that_candidate`、`test_tab_then_digit_selects_that_candidate`、`test_telex_digit_after_tone_key_selects` |
| U2 | 新增 `phah_taibun_roman_mode.lua`（TL 模式濾掉 POJ 純羅馬字詞條，反之亦然）與 `phah_taibun_emoji_slot.lua`（emoji 排在前 3 個非 emoji 候選後） | `test_emoji_candidates_follow_the_first_word_candidates`、`test_romanization_candidates_follow_the_active_spelling_system` |
| U3 | Enter 在所有模式送出帶調號的照打羅馬字；Telex 的 Enter/Ctrl+Enter 對齊主方案 | `test_enter_commits_typed_romanization_in_han_lo_mode` |
| U4 | 單按 Shift 切台文/ABC（`phah_taibun_input/shift_toggle: false` 可關）；組字中 Ctrl+Shift+P/L/M 切 POJ／全羅／手動漢羅，候選馬上更新 | `test_ctrl_shift_p_switches_to_poj_while_composing`、`test_lone_shift_toggles_ascii_mode_but_shift_letter_does_not` |
| U5/P3 | 按鍵說明、README、使用說明、快速卡同步；Ctrl+Backspace 刪整個音節 | `test_ctrl_backspace_deletes_a_whole_syllable`、`test_help_lists_every_user_facing_shortcut` |

### 和第 3–5 節建議不同的地方

- **Telex 不是「數字永遠選字」**：Telex 方案仍可直接打數字聲調（`chhia1`），既有測試 `test_telex_toned_poj_resolves` 釘住這一點。所以規則在兩個方案一致：聲調打好後（`taid` 已是 `tai5`）再按數字才選字。
- **注釋不改**：候選的 `[TL:… POJ:…]` 雙拼音注釋是 `phah_taibun_lookup.lua` 刻意設計（讓兩種拼音使用者互相對照），沒有改。
- **全羅 Space 遇到部分候選**：不改。逐詞用空白打字（`tsit1-ma2 e7-un5 …`）依賴現有行為，句子往返測試 `test_sentence_roundtrip_word_boundaries` 會失敗。
- **切換提示**：沒有加 preedit prompt。候選會在切換當下重新產生，直接看得到效果；前端的切換提示是否出現 [INFERENCE] 依各輸入法而定。
- **未自動重新產生的檔案**：`docs/try/`（網頁試拍）和瀏覽器擴充套件打包產物由 `scripts/build_web_playground.py`、`scripts/build_extension.py` 產生，需要 `data/` 才能重跑，這次沒有重新產生。
