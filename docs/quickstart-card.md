# 寫台文快速上手小卡

這張小卡給第一次安裝、第一次打台文的人。先照這張打得出來，再看[完整使用說明](user-guide.md)。

<picture>
  <source media="(max-width: 640px)" srcset="/assets/img/quickstart-tall.svg">
  <img src="/assets/img/quickstart.svg" width="960" height="700" alt="一分鐘上手：選「寫台文」、免聲調直接打 gua beh khi、按空白鍵或點候選送出「我beh去」；電腦用 q w d f z x v y 選字、Enter 送羅馬字、單按 Shift 切英文；Android 點候選上屏、長按「台文」鍵切漢羅／全羅、退格鍵左滑刪音節（動畫）">
</picture>

---

## 先裝起來

一般使用者：Windows 下載安裝包；macOS／Linux 用指令；Android 最省事是裝客製 APK。

| 系統 | 安裝寫台文 | 需要先有 |
|------|------------|----------|
| Android（最省事） | 裝客製 APK「寫台文 Trime」：到 [rime-trime-taigi Releases](https://github.com/soanseng/rime-trime-taigi/releases/latest) 下載，點開安裝即可（沒有上架 F-Droid／Google Play），見[Android 部署](android.md) | 不用先裝別的 |
| Windows | 下載 `PhahTaiBunSetup.exe`，雙擊安裝 | —（沒有小狼毫 Weasel 時，安裝包會自動一起裝） |
| macOS | `curl -fsSL https://raw.githubusercontent.com/soanseng/rime-phah-taibun/main/scripts/install_macos.sh \| bash` | 鼠鬚管 Squirrel |
| Linux | `git clone https://github.com/soanseng/rime-phah-taibun.git && cd rime-phah-taibun && ./install.sh` | fcitx5-rime 或 ibus-rime |
| Android（官方 Trime／fcitx5-android） | 下載 Releases 的 `PhahTaiBun-Trime.zip`（寫台文＋注音；要嘸蝦米改抓 `PhahTaiBun-Trime-liur.zip`）解壓到 Rime 使用者資料夾後重新部署，見[Android 部署](android.md) | 同文 Trime，或小企鵝 + RIME 外掛（要自己先裝） |

裝好後先把系統輸入法切到小狼毫（Windows，圖示【中】）或鼠鬚管（macOS，圖示【ㄓ】），重新部署 Rime，再按 `F4` 或 `` Ctrl+` `` 選「寫台文(台)」；熟台羅想用調鍵連續輸入的人可改選「寫台文(Telex)」。`F4` 不是系統輸入法切換鍵；還沒進入小狼毫／鼠鬚管時按了不會有反應。詳見[使用說明的安裝完成步驟](user-guide.md#一般使用者：windows-安裝包／macos-指令)。

進階使用者也可以用指令安裝：macOS 執行 `curl -fsSL https://raw.githubusercontent.com/soanseng/rime-phah-taibun/main/scripts/install_macos.sh | bash`；Windows PowerShell 執行 `irm https://raw.githubusercontent.com/soanseng/rime-phah-taibun/main/install_windows.ps1 | iex`。Windows 這行指令是互動式的：可選裝寫台文、嘸蝦米（`rime-liur`）或兩者；改設定前會先做時間戳備份，並詢問要保留哪些既有輸入法（含注音）。

## 更新寫台文

Windows 到 [Releases](https://github.com/soanseng/rime-phah-taibun/releases) 下載最新版 `PhahTaiBunSetup.exe` 覆蓋安裝。macOS 重跑 `curl .../scripts/install_macos.sh | bash`，或 clone 裡 `git pull --ff-only && ./install.sh`。Linux 在既有 clone 執行 `git pull --ff-only && ./install.sh`。Android：客製 APK 到 [rime-trime-taigi Releases](https://github.com/soanseng/rime-trime-taigi/releases/latest) 裝最新版；官方 Trime／fcitx5-android 則用最新 `PhahTaiBun-Trime.zip` 覆蓋後重新部署，步驟見[Android 部署](android.md)。自訂詞庫和其他 Rime 方案會保留；詳見[完整更新說明](user-guide.md#更新寫台文)。

---


## 第一分鐘：直接打

| 想打 | 輸入 | 會看到 |
|------|------|--------|
| 我beh去tshit-thô | `gua beh khi tshit tho` | 我beh去tshit-thô |
| 食飯 | `tsiah png` | 食飯 |
| 食飯 | `chiah png` | 食飯 |
| 台灣 / 臺灣 | `tai uan` | 臺灣、台灣 |
| 好 | `ho` 或 `ho2` | 好 |
| 橋鼎（字典沒有的詞） | `kio`，按「橋」前面的字母（通常是 `w`）；再 `tiann`，按「鼎」前面的字母（通常是 `q`） | 橋鼎（逐音節選字） |

不用先背聲調。想縮小候選範圍時，再補數字調：`ho2`、`tsiah8 png7`。調號口訣：**君滾棍骨、群郡滑**＝1 2 3 4、5 7 8（台灣通行腔沒有獨立第 6 調）。

逐音節選字時，字母看候選前面標的那個（候選排序會隨字典更新）；選了就直接上屏，不必再按 `Space`。有裝 librime-predict 外掛時，選字後會跳出「預測下一个詞」選單：繼續打字它就消失，也可按 `Esc` 收起來（`Space` 會送出第一個預測，不要在這裡按）。

> 自動漢羅（預設）以 LKK 用字為優先：LKK 寫羅馬字的詞，整句連打也輸出羅馬字（`gua beh khi` →「我beh去」）；單獨打 `beh` 時羅馬字候選 `beh ★` 排第一，漢字「欲」在後面；整句的第二候選就是整句漢字（我欲去）。想要每句都出漢字、自己決定哪個詞寫羅馬字，改用「手動漢羅」。


### 寫台文(Telex)：字母列補調（可選）

`F4` 選 **「寫台文(Telex)」**。主方案「寫台文(台)」不變；兩個方案詞典、輸出相同。

| 你打 | 等於 | 調／用途 |
|------|------|----------|
| `v` | 2 或 8 | 舒聲 2；音節收 `-p/-t/-k/-h` 時為入聲 8 |
| `y` | 3 | 第 3 調 |
| `d` | 5 | 第 5 調 |
| `w` | 7 | 第 7 調 |
| `q` | 9 | 第 9 調 |
| （不打） | 1／4 | 陰平／陰入，沿用省略 |
| `z` / `zh` | `ts` / `tsh` | 聲母少一鍵 |
| `f` | `-` | 音節連字符 |

記法一（位置）：**五在家 `d`、二八勾 `v`、三叉右 `y`、七在外 `w`、九像 Q。**
記法二（字形／字母）：`q` 像 9；`y` 三叉＝3；`v` 一分為二＝2，入聲同一鍵＝8；`d`＝第／D＝5；剩下 `w`＝7。不要把羅馬數字 V 當成 5。

| 想打 | 輸入 | 會看到 |
|------|------|--------|
| 台 | `taid` | 台 [tâi]（臺在後面） |
| 台語 | `taidfgiv` 或 `taid-giv` | 台語 [tâi-gí] |
| 食 | `ziahv` 或 `tsiahv` | 食 [tsia̍h] |
| 斜 | `zhiahv` | 斜 [tshia̍h] |
| 食飯 | `ziahv pngw` | 食飯 |

Telex 方案的數字 `1`–`8` 是選字鍵，不是聲調（`chhia1` 請打 `chhiax`）。同一個調鍵連按兩次取消聲調，換別的調鍵就改調。第 1／4 調不必按（`x` 可顯式標示）。歷史與鍵位理由見[完整使用說明](user-guide.md#進階：寫台文telex-調鍵輸入)。

---

## 拼音規則：TL / POJ 都會通

| 差異 | TL 鍵盤輸入 | POJ 鍵盤輸入 | 正式輸出（TL / POJ） |
|------|-------------|--------------|-----------------------|
| 聲母 | `ts` | `ch` | `tsia̍h` / `chia̍h` |
| 送氣聲母 | `tsh` | `chh` | `tshut` / `chhut` |
| 韻母 | `ing` | `eng` | `ping` / `peng` |
| 韻母 | `ik` | `ek` | `sik` / `sek` |
| 元音 | `ua` | `oa` | `guá` / `góa` |
| 元音 | `ue` | `oe` | `uē` / `oē` |
| 元音 | `oo` | `oo` | `oo` / `o͘` |
| 鼻化音 | `nn` | `nn` | `ann` / `aⁿ` |

鍵盤輸入使用 ASCII：POJ 的點右音 `o͘` 請打 `oo`，上標鼻音 `ⁿ` 請打 `nn`；正式輸出仍會顯示 `o͘`、`ⁿ`。

可以混打，例如 `goa beh khi` 一樣能找到「我beh去」。

連字符可以直接打：`tsng-kio5` 會保留音節連字符，`kio3--i` 會保留輕聲標記 `--`。

---

## 常用按鍵

| 按鍵 | 用途 |
|------|------|
| `Space` | 確認目前候選 |
| `q w d f z x v y` | 選第 1-8 個候選（隨時有效，不用 Tab） |
| 聲調後再按數字 | 直接選字：`tsiah8` 後按 `2` ＝第 2 個候選 |
| Telex 方案 `1`–`8` | 選字（Telex 的聲調在字母上，數字專門選字） |
| `Tab` | 打拼音時跳下一音節 |
| `Shift`（單按） | 切換台文／英文（`Shift+字母` 仍是大寫） |
| `Ctrl+Shift+P` / `L` / `M` | 組字中切 TL/POJ、漢羅/全羅、自動/手動漢羅（只對這一次有效，重開不記；要記住請用 `F4`） |
| `Enter` | 送出照打的羅馬字（帶調號，全羅模式同）；`Space` 才送候選 |
| `Ctrl+Enter` | 送出原始輸入（不組字） |
| `F4` / `` Ctrl+` `` | 開 Rime 方案選單：寫台文(台)／寫台文(Telex)／寫台文・連打，漢羅/全羅、TL/POJ、自動/手動漢羅（從這裡選的會記住） |
| `Ctrl+Space` | 台文/英文模式 |
| `Shift+字母` | 打大寫字母，不切英文模式 |
| `~` | 注音反查華語，再轉台語候選 |
| `?` | 萬用查字，例如 `?iah`；多音節詞後面接 `?`（`tsiah8png7?`）則送出該詞加「？」 |
| `` ` `` | 符號選單（50 類；`` `25 `` 直達）、`` `e `` Emoji 分類 |
| `,` `.` `(` `/` | 漢羅全形標點直出（全羅半形） |
| `[` / `]` | 候選選單翻頁（上一頁／下一頁） |
| `\` | 目前候選改用另一種輸出形式 |
| `vvh` | 在候選區顯示按鍵說明 |
| `vvjit` | 台語日期 |

> 🈚／🈶（Emoji）開關和預測開關每次重新開始都回到「開」，不會記住；組字中的 `Ctrl+Shift+P`／`L`／`M` 也只對這一次有效，要永久改請用 `F4` 方案選單。
>
> 數字鍵平常打聲調。選字直接按候選前的字母（`q w d f z x v y`，台羅／白話字拼不出這 8 個字母），或聲調打好後按數字（`tsiah8` 後按 `2`）。沒打聲調時，數字仍是聲調。

---

## 好用情境

### 不知道台語怎麼講

按 `~` 進入注音反查：

```text
~ㄏㄞˊㄗ（鍵盤 c 9 6 y）→ 「孩子」→ Space → 台語讀音 gin2 a2 → Space → 「囡仔」
```

注音要打完整（含聲調鍵）；只打聲母會列出太多字。選反查結果用 `↑↓` 加 `Space`，字母鍵不能選。

### 忘記聲母

用 `?` 查音節：

```text
?iah → Page Down 翻頁 → ↓ 移到 tsiah → Space → 食、tsiah、隻、tsia̍h...
```

選音節用 `↑↓` 加 `Space`，字母鍵不能選。

### 想選單字

先打詞，直接按候選前的字母挑字；`[` `]` 只用來翻頁：

```text
tsiah png → 按候選前的字母（q w d f…）挑「食」（要翻頁用 [ ]）
```

---

## 出問題先看這裡

| 狀況 | 先檢查 |
|------|--------|
| 找不到「寫台文(台)」／「寫台文(Telex)」／按 F4 沒反應 | 先確認系統輸入法是小狼毫或鼠鬚管，重新部署，再按 `F4` 或 `` Ctrl+` `` |
| 沒有拼音註解 | 確認 `lua/phah_taibun_*.lua` 已安裝到 Rime 使用者資料夾 |
| `~` 注音反查沒反應 | 確認有 `bopomofo_tw` 方案 |
| `` `e `` Emoji 分類沒反應（但 `` ` `` 符號選單正常） | 多半是安裝版本較舊或部署未更新：確認 Rime 使用者資料夾有 `lua/phah_taibun_emoji_menu.lua`，重跑安裝器並重新部署 |
| 英文候選沒有出現 | 未內建英文字典；請按 `Ctrl+Space` 切英文模式。Emoji 已內建，可按 `` `e `` 瀏覽（方案選單可關） |

完整排錯看[使用說明的疑難排解](user-guide.md#二十二、疑難排解)。

### 寫台文・連打（桌面長文，可選）

Windows、macOS、Linux 安裝器會多裝第三個方案「寫台文・連打」（`F4` 選單切換）。它和「寫台文(台)」共用字典、詞頻、輸出模式；差別只在選字：中途選詞**只是確認進組字**、不會馬上上屏，整句選完按 `Space` 或 `Enter` 才一次送出。適合整句、整段連打再回頭逐詞修；平常打字、手機或 Android 用主方案就好。
