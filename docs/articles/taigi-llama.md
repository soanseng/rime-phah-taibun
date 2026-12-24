---
title: 請 Taigi-Llama 做老師：大模型按怎幫細模型揀字
date: 2026-12-23
tags: [技術分享, 輸入法, AI]
summary: Taigi-Llama-2 是啥物模型、寫台文 1.2.1 按怎用伊訓練 4.6 MB ê 細模型、成績進步偌濟，kah 你拍字 ê 時感覺會著啥。
order: 62
---

寫台文 1.2.1 換一个新 ê 揀字模型。大細iáu是 4.6 MB，m̄-koh伊有一个老師：Taigi-Llama-2-7B。

## Taigi-Llama-2 是啥

[Taigi-Llama-2](https://huggingface.co/Bohanlu/Taigi-Llama-2-7B) 是一組ē曉台語 ê 大型語言模型。作者是 Lu Bo-Han、Lin Yi-Hsuan、En-Shiun Annie Lee、Richard Tzong-Han Tsai，研究單位有中央大學、多倫多大學、Ontario Tech 大學 kah 中央研究院。論文是 2024 年 ê [Enhancing Taiwanese Hokkien Dual Translation](https://arxiv.org/abs/2403.12024)。

伊m̄是對頭訓練，是三層疊起來 ê：

1. **LLaMA 2**：Meta ê 大模型，主要讀英文。
2. **TAIDE-7B**：tī LLaMA 2 頂面ke讀繁體中文。
3. **Taigi-Llama-2**：koh ke讀台語。

台語語料有漢字、漢羅 kah 白話字三款寫法。來源有朗讀比賽稿、歌詞、網路文章、教會文獻、維基百科、課本、電視字幕。臺羅 ê 資料先tńg做白話字。

作者主要 teh 做翻譯。論文內底，漢字台語 kah 華語互翻 ê 平均分數（GPT-4 評分，滿分 100），m̄-bat讀台語 ê TAIDE 是 65.7，三款台語lóng讀 ê 是 73.9。

## 伊揀字偌厲害

阮提仝一份考題：引擎出 32 个候選句，hōo逐个模型照家己 ê 感覺重排，m̄免另外訓練。下面是開發集第一名命中率ke偌濟。

| 模型 | 有讀台語無 | 進步（百分點） |
|---|---|---|
| Qwen2.5-0.5B | 無特別讀 | +1.7 |
| Qwen3.5-4B | 無特別讀 | +2.2 |
| Breeze-7B（聯發科，繁體中文） | 無特別讀 | +5.7 |
| gemma-4-E4B | 無特別讀 | +6.6 |
| **Taigi-Llama-2-7B** | **有** | **+17.5** |

參數 70 億 ê Taigi-Llama 贏過 80 億 ê gemma 真濟。**kah大細比--起來，有讀過台語khah要緊。**

## 是按怎無直接用伊

- **siunn大**。70 億參數，壓到 4-bit mā ài 4 GB 左右。拍一字就ài算一擺，一般電腦kah手機擔bē起。
- **授權**。Taigi-Llama 是 CC BY-NC-SA 4.0，bē-sái 做生理用途。

所以阮用「蒸餾」：大模型做老師，細模型學--伊。老師kan-na tī訓練 ê 時出現，你 ê 電腦內底無伊。

## 按怎教

細模型kah進前仝款：440 萬參數，看頭前 ê 字，猜後一个字。

阮試兩步：

1. **老師寫課本**。叫 Taigi-Llama suà落去寫，收著 150 萬字台語短句。原本 ê 語料是 318 萬字，等於ke五成。細模型用兩份做伙對頭訓練。
2. **老師改考卷**。提 4.8 萬句拍入引擎，細模型練習揀候選。標準答案kah老師 ê 分數各占一半。

第二步若kan-na做tī舊語料頂面，kan-na ke 1 个百分點左右。原因是引擎 ê 詞頻本成就是算這寡句出來 ê，tī遮引擎比老師koh khah準。老師寫 ê 新句tsiah是主要 ê 幫贊。

下面是開發集 ê 重排進步（百分點，模擬）：

| 做法 | 進步 |
|---|---|
| 進前 ê 模型 | +5.2 |
| ke老師寫 ê 150 萬字 | +5.8 |
| koh ke揀候選練習 | **+7.0** |

老師本身是 +17.5，細模型kan-na學著一部分。阮mā試過 1,250 萬參數 ê 中模型，tī測試集無khah好，所以iáu是用細 ê。

## 真引擎 ê 成績

考題是國教院語料內底、訓練 ê 時無看過 ê 句。免拍聲調、整句連拍，第一个候選規句漢字lóng著tsiah算。

| 版本 | 開發集 1,135 句 | 測試集 584 句 |
|---|---|---|
| 1.2.0 | 58.7% | 57.9% |
| 舊模型，kan-na調加權 | 59.6% | 58.2% |
| **1.2.1（新模型）** | **61.1%** | **59.2%** |

中間彼行是公平比較用 ê：新版有kā模型分數看khah重（0.4 改做 1.0），這个改動本身就有小進步。測試集kan-na 584 句，1.3 百分點大約是 8 句，有可能是雜訊。

## 你拍字ē感覺著啥

阮家己寫 30 句日常 ê 話，新舊模型lóng拍一擺。**26 句出 ê 字完全仝款。** 無仝 ê 4 句：

| 拍 | 1.2.0 | 1.2.1 | 結果 |
|---|---|---|---|
| `tsit-ma-si-kui-tiam` | 這嘛是幾點 | 這馬是幾點 | 改著 |
| `tsit-tiau-loo-tsin-kheh` | 一條路真客 | 這條路真客 | 「這」改著，「客」猶毋著 |
| `i-sing-khu-be-song-khi-ho-i-sing-khuann` | 伊身軀袂爽起好醫生看 | 伊身軀袂爽去好醫生看 | 「去」改著，「好」應該是「予」 |
| `lua-lang-e-sim-si-bo-lang-tsai` | 熱人的心死無人知 | 熱人的心是無人知 | 兩个攏毋是阮欲愛 ê |

所以mài期待有大改變。短句、常用句本成就揀ē著，新模型 ê 差別tī少數有同音字 ê 長句。

模型檔 kan-na ke 17 KB，做法、層數lóng仝款，所以拍字 ê 速度應該無差；這擺阮無koh量。

## 1.2.2：koh ke 作家 ê 台文

IMA（中華民國資訊經理人協會）公開[台語作家語料](https://huggingface.co/datasets/IMA-Taiwan/ima-taiwanese-corpus-merged)。1.2.2 kā 伊加入詞頻、搭配表kah重排模型ê訓練，老師仝款是 Taigi-Llama。規句全對（開發集／測試集）：

| 引擎 | 1.2.1 | 1.2.2 |
|---|---|---|
| librime 1.13，無重排 | 55.2%／51.0% | 56.6%／52.4% |
| librime 1.17，無重排 | 54.9%／51.2% | 56.9%／52.9% |
| librime 1.17＋重排 | 61.9%／60.3% | 63.5%／61.5% |

Tsit遍無 Transformer ê平台mā有進步。模型對 4.6 MB 變 4.8 MB。

## 佗位用ē著

- **Windows**：`PhahTaiBunSetup-Transformer.exe`。
- **Linux**：`./install.sh`，librime 1.17 以上ē問你beh裝無。
- **Android**：寫台文 Trime 1.2.2 起內附。
- **[網頁試拍](/try/)**：已經內附，用 1.7 MB ê細模型。瀏覽器擴充功能是下一版。
- **macOS**：[實驗版](/articles/with-without-transformer/)。

新模型檔因為用過 Taigi-Llama ê 輸出，授權是 CC BY-NC-SA 4.0，bē-sái 做生理用途。

參考：[Taigi-Llama-2-7B](https://huggingface.co/Bohanlu/Taigi-Llama-2-7B)、[TW-Hokkien-LLM](https://github.com/lbh0830/TW-Hokkien-LLM)、[4.6 MB ê Transformer](/articles/transformer-rerank/)、[揀字變準總整理](/articles/ranking-2026-12/)。
