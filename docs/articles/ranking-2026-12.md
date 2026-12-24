---
title: 揀字變準：規句全對 ùi 36% 起到 55%，ke Transformer 到 61%
date: 2026-12-23
tags: [技術分享, 輸入法]
summary: 阮參考靈犀注音 0C ê做法，kā寫台文ê揀字重做一遍。Tsit篇是總整理：改啥物、差偌濟、佗一項成功、佗一項失敗，kah你ê電腦、手機按怎用ē著。
order: 63
---

## 先看結果

免拍聲調，一句連suà拍，第一个候選規句漢字lóng對，tsiah算tio̍h：

![規句全對ê比率](/articles/img/ranking-2026-12.svg)

舊排序是 1.0.4。新排序kan-na換字典權重kah搭配表，Transformer 是koh ke一个 4.6 MB ê細模型。

一句十外个字，錯一字就算m̄-tio̍h，所以 55% m̄是「一半ê字lóng錯」。Khah短ê詞（2 到 4 音節）本來就khah準：85.2% 起到 90.8%。1.2.2 加[台語作家語料](/articles/taigi-llama/)了後重考：規句 56.6%，短詞 90.7%。

## 實際拍看māi

下面ê例，免拍調、連字號隔音節，用真 librime 引擎拍出來ê。「新排序」是桌面版（librime 1.13）：

| 拍 | 1.0.4 | 新排序 |
|---|---|---|
| `li-tsiah-pa-bue` | 你食飽賣 | 你食飽未 |
| `to-an-ne` | 都按呢 | 就按呢 |
| `am-si-beh-khi-tsiah-png` | 暗是欲去食飯 | 暗時欲去食飯 |
| `i-u-siann-mih-tsi-si` | 伊有啥物只是 | 伊有啥物指示 |
| `tsit-e-gin-a-na-ia-be-leh` | 這个囡仔若也馬--咧 | 這个囡仔若野馬咧 |
| `pak-too-tiunn-kah-tsiah-tua-e` | 腹肚脹甲遮大ê | 腹肚脹甲遮大个 |

（表內是手動漢羅ê輸出。預設ê自動漢羅ē照 LKK kā「欲」寫做 beh。）

後三句是教典ê例句，教典例句有入語料，所以tsit張表是hōo你看**改變啥物**，m̄是成績。成績看頂面ê圖：hit份考題無入語料。

## 0C 教阮ê代誌

[靈犀注音 0C](https://0c.biggo.com/technology/)是一套華語注音輸入法。伊ê做法分兩層：統計引擎先揀幾若句，細粒 Transformer tsiah照前後文重排。超過時間iah是模型歹--去，就用統計引擎ê結果。

阮讀伊公開ê文件kah原始碼ê說明，學三項觀念。伊ê程式是 AGPL 授權，寫台文是 MIT，所以阮**無抄程式碼**，lóng家己寫。

1. **統計tī頭前，Transformer tī後壁**。模型m̄免家己生字，kan-na揀。
2. **改對幾題、改m̄-tio̍h幾題，分開算**。本來對ê句hōo你改m̄-tio̍h，上惹人氣。
3. **一定ài有退路**。無模型ê電腦，mā ài照常拍。

有一項kah 0C 無仝：0C 講前文是短詞揀字ê主要依據；阮量ê時，提掉頂一句，大模型ê進步kan-na ùi 17.1 減到 14.9 个百分點。台語免拍調ê句，大部分ê線索就tī句內底。

## 每一項試驗ê結果

| 試驗 | 規句全對（開發集） | 結果 |
|---|---|---|
| 字典權重換做機率＋新搭配表 | 36.1% → 55.2% | 已經換 |
| 看頂一句（單獨開） | −0.4 百分點，看bē出差別 | 單獨無開；kah新排序做伙tsiah開 |
| 自動改拍毋著ê鍵 | 拍對ê時 −1.1 百分點 | 無用 |
| 細粒 Transformer（440 萬參數） | 54.5% → 58.7% | 1.2.0 ê Transformer 版 |
| 仝大細 ê 模型，koh 對 Taigi-Llama 蒸餾 | 54.5% → 61.1% | 1.2.1 ê Transformer 版 |
| koh 加 IMA 作家語料 | 61.9% → 63.5% | 1.2.2（兩版用仝指令重量） |
| 換khah細ê模型（3.0 MB） | 63.5% → 63.8% | 1.2.3 ê 電腦版 |
| 中粒 Transformer（1,250 萬參數） | 比細粒 ke 0.2 百分點 | 無用，siunn慢 |
| Qwen2.5-0.5B 調整過 | 54.5% → 65.9% | 無用：約 500 MB，一擺 300 ms |
| Taigi-Llama-2-7B | 54.2% → 71.3% | 只是量看māi，授權bē使出貨 |

Transformer ê起點是 54.5% m̄是 55.2%，因為伊ài用khah新ê引擎（librime 1.17），引擎版本無仝，分數有淡薄仔差。Taigi-Llama 是新排序定稿進前量ê，起點是 54.2%。

上尾兩逝ê意思是：iáu有真闊ê空間ē-tàng進步，問題是按怎kā大模型ê功夫囥入去細模型。

## Tang時用ē著

| 你用ê | 新排序 | Transformer |
|---|---|---|
| [網頁試拍](/try/) 1.2.2 起 | 有（細本字典） | 有，內附 1.7 MB 細模型 |
| Windows、Linux 1.2.0 起 | 有 | 有，另外揀 Transformer 版 |
| Android「寫台文 Trime」1.2.2 起 | 有 | 有，內附 |
| macOS 1.2.0 起 | 有 | iáu無（鼠鬚管ê引擎siunn舊） |

按怎揀，看[有 Transformer kah無 Transformer](/articles/with-without-transformer/)。

## 按怎考ê

考題是國教院整理文字檔內底抽起來ê句，字典權重、搭配表、Transformer lóng無看過。內底koh分兩份：

- **開發集** 1,135 句：調參數用。
- **測試集** 584 句：參數定好才考。

新排序 kah Transformer 用仝一份考題，兩份ê方向一致。M̄-koh考題lóng是書面文章，日常開講ê話，阮iáu未量。

## 繼續看

1. [字典權重按怎重做](/articles/probability-weights/)：上大ê進步tī遮，m̄是 AI。
2. [4.6 MB ê Transformer](/articles/transformer-rerank/)：按怎訓練、偌緊、改對啥物、改m̄-tio̍h啥物。
3. [有 Transformer kah無 Transformer](/articles/with-without-transformer/)：檔案大細、各平台ê情形。

國教院語料引用：Liao, Y.-F. (2022). TAT_MOE Corpus [2022]. Ministry of Education. (Available online at https://tggl.naer.edu.tw. Retrieved on 2026-12-15)。論文：Taiwanese Across Taiwan Corpus And Its Applications。
