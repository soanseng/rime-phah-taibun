---
title: 4.6 MB ê Transformer：tī手機頂kā規句重排
date: 2026-12-23
tags: [技術分享, 輸入法, AI]
summary: 統計引擎揀頭前 8 句，一个 440 萬參數ê細模型照前後字重排。Tsit篇講按怎訓練、為siánn-mih無用大模型、一鍵 ke 偌濟時間，kah伊改對啥物、改m̄-tio̍h啥物。
order: 61
---

## 伊做啥物

![統計引擎先揀，Transformer tsiah重排](/articles/img/rerank-flow.svg)

拍 `tsit-nia-sann-tsin-sui`，「一領衫」kah「這領衫」lóng講ē通。統計引擎比分數，揀「一領衫真媠」。模型看規句，知影「真媠」頭前khah tiānn是「這領衫」，就kā伊徙去第一个。

模型**kan-na揀，bē生字**。伊無法度寫出引擎無列ê句，所以bē無中生有。

## 改對ê、改m̄-tio̍h ê

用教典ê 463 句例句（6 到 14 字），仝一个引擎比有模型、無模型：無模型 413 句對，有模型 425 句對。**改對 14 句，改m̄-tio̍h 2 句**。

改對ê大部分是兩種：

| 拍 | 無模型 | 有模型 |
|---|---|---|
| `tsit-te-poo-theh-khi-un-tsui` | 一塊布提去搵水 | 這塊布提去搵水 |
| `tsit-king-lau-a-tshu-iau-bue-uan-kang` | 一間樓仔厝猶未完工 | 這間樓仔厝猶未完工 |
| `in-tau-ti-to-tsit-tah` | 因兜佇佗一搭 | 𪜶兜佇佗一搭 |
| `tse-si-in-a-kong-e-tshiu-pit` | 這是因阿公的手筆 | 這是𪜶阿公的手筆 |
| `i-tsi-put-ko-si-tsit-e-puann-thang-sai-nia-nia` | 意志不過是一个半桶屎爾爾 | 伊只不過是一个半桶屎爾爾 |

- **`tsit`：一 iah是 這**。
- **`in`：因 iah是 𪜶**。𪜶 是擴充字，搭配表無收，統計引擎本來就鬥跤手bē著。

改m̄-tio̍h ê兩句，mā列出來：

| 拍 | 無模型（對） | 有模型（m̄-tio̍h） |
|---|---|---|
| `mih-kiann-mai-si-ke-i` | 物件莫四界遺 | 物件莫四界伊 |
| `i-kong-ue-lau-hong-lau-hong` | 伊講話落風落風 | 伊講話漏風落風 |

教典例句ê一部分模型訓練ê時看過，所以tsit組kan-na是舉例。正式ê考題（模型無看過）是：

| 考題（librime 1.17） | 無模型 | 有模型 |
|---|---|---|
| 開發集 1,135 句 | 54.5% | 58.7% |
| 測試集 584 句 | 50.9% | 57.9% |

## 為siánn-mih無用大模型

阮試幾若个大細ê，用仝一份開發集比：

| 模型 | 參數 | 進步（百分點） | 揀 8 句ê時間 | 結果 |
|---|---|---|---|---|
| 細粒 | 440 萬 | +4.2 | 23 ms | **用這个** |
| 中粒 | 1,250 萬 | +4.4 | 40 ms | 差無偌濟，suah慢真濟 |
| Qwen2.5-0.5B 調整過 | 4.9 億 | +10.5 | 約 300 ms | siunn慢，koh差不多 500 MB |
| Taigi-Llama-2-7B | 70 億 | +17.1 | 無量 | 授權是非商用，kan-na量看māi |

- 前兩个ê進步是引擎內底實測，後兩个是另外算ê，做法無完全仝款。Taigi-Llama 是看頭前 32 句，別个是 8 句。
- 時間是 ARM Cortex-X925 用 PyTorch 量ê：前兩个用一个執行緒，Qwen 用四个。

拍字ê時，一鍵慢 300 ms 就感覺ē出來「黏黏」。所以大模型雖然khah gâu，bē用--得。

Qwen ê授權（Apache-2.0）准人用伊來教細模型。後一步就是tsit條路：hōo大模型做老師，細模型學伊按怎揀。

## 按怎訓練

- **語料**：47.8 萬句，318 萬字。kan-na用授權准出貨ê來源，考題無囥入去。
- **所在**：一台 DGX Spark ê GPU，對空白開始訓練，無用別人ê權重。
- **型**：看頭前ê字，猜後一个字。一句ê分數，就是逐字猜tio̍h ê機率乘起來。
- **合分數**：引擎分數＋0.4 × 模型分數。0.4 是tī開發集揀ê。

0C ê語料有十二億外字，阮kan-na 318 萬。所以阮ê模型無可能家己拍天下，一定ài倚統計引擎。

## 一鍵 ke 偌濟時間

拍字ê速度是先決條件。Ke 模型進前，阮先kā本底ê Lua 減輕：一鍵 7.0 ms 減到 3.8 ms，第一頁候選一字lóng無變。原因真簡單：Lua 內底囥siunn濟表，每一鍵lóng ài行過一遍；換做一條長字串，就免行。

有tsit个空間，tsiah囥ē落模型：

| 一鍵平均（桌機，單核） | 時間 |
|---|---|
| 無模型 | 3.4 ms |
| 有模型 | 14.8 ms |
| 有模型，上慢ê 5% | 36 ms 以上 |

ARM 中等核心頂面，重排一擺差不多 36 ms。**超過 100 ms 就放棄**，照引擎ê順序出，bē hōo你等。

模型是用 C++ 家己寫ê，bē ke 裝別ê程式庫，mā bē連網。你拍ê字lóng留tī手機仔內底。

## Iáu未做ê

- **實機速度iáu未量**。阮用 Android 模擬器確認ē-tàng拍、揀tio̍h「這本課本有十二課」。模擬器比手機慢真濟，所以驗證ê時有kā 100 ms ê限制關掉。
- **口語iáu未考**。考題lóng是書面文章。
- **macOS kah網頁版iáu無**。各平台按怎裝，看[有 Transformer kah無 Transformer](/articles/with-without-transformer/)。

參考：[靈犀注音 0C 選字技術](https://0c.biggo.com/technology/)、[重排外掛原始碼](https://github.com/soanseng/rime-phah-taibun/tree/main/packaging/librime-phah-rank)、[總整理](/articles/ranking-2026-12/)。

## 1.2.1：換一个蒸餾過ê模型

模型ê大細無變，猶原是 4.6 MB。阮叫 [Taigi-Llama-2-7B](https://huggingface.co/Bohanlu/Taigi-Llama-2-7B) 紲落去寫 150 萬字台語，kah原本ê語料做伙重訓練；koh用引擎ê候選，照正確答案kah伊ê分數學排序。開發集規句全對對 58.7% 到 61.1%，測試集對 57.9% 到 59.2%。測試集kan-na 584 句，tsit个差有可能是雜訊。

Tsit个模型檔ê授權是 CC BY-NC-SA 4.0，bē-sái做生理用途。
