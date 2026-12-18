---
title: 預測下一个詞：拍好一个詞，輸入法kā你提示後一个
date: 2026-12-18
tags: [教學, 輸入法]
summary: 寫台文新增「預測下一个詞」：選好一个詞送出了後，候選區ē列出語料內底定定接tī後壁ê詞。講按怎用、按怎收起來、各平台有--無，kah實際猜tio̍h幾成。
order: 6
---

## 拍完「台灣」，後一个詞是啥物？

拍 `tai-uan`，選「台灣」送出。Tsit-má候選區m̄是空--ê，伊ē列出語料內底「台灣」後壁tiānn-tiānn接ê詞：

| 順序 | 預測 | 語料內底出現幾擺 |
|---|---|---|
| 1 | 的 | 233 |
| 2 | 人 | 108 |
| 3 | 教會 | 78 |
| 4 | 是 | 67 |
| 5 | 文學 | 51 |

Tse是「預測下一个詞」。M̄是beh替你寫句子，是kā「頭前tsit个詞後壁，bat接過siánn-mih」排出來，hōo你有需要ê時，tshuē--tio̍h就一 hē點。

Tse mā看ē出語料ê色水：寫台文用ê九份語料，有真濟教會文獻kah台語文學，所以「台灣」後壁ē出現「教會」「文學」。

## 按怎用

選好一个詞送出了後，候選區就ē出現預測。

| 按鍵 | 效果 |
|---|---|
| 空白 | 送出頭一个預測 |
| 用滑鼠iah是手指點 | 送出hit个預測 |
| Esc、BackSpace | 收起來 |
| Enter | 收起來，koh換行；bē送出預測（網頁試拍kah瀏覽器擴充功能kan-na收起來，ài koh按一擺tsiah換行） |
| 直接繼續拍字 | 預測消失，照常拍字 |

Enter ê做法kah一般 Rime ê預測m̄-pē。librime-predict 本底Enter ē送出頭一个預測，拍完詞想beh換行，就插一个你無想beh ê字。寫台文改做：Enter 是換行，預測先收起來。

選tio̍h預測ê詞了後，bē koh連suà預測，免選單一直跳。

### 開關

預測預設是開--ê。F4 開切換選單，揀「關閉預測」就停。Tsit-má關掉ê選擇m̄一定ē記tiâu，重新部署了後可能ē koh開起來。

## 猜tio̍h幾成

阮用國教院 held-out ê句（無入統計ê）來試：逐句取相鄰ê詞，看預測ê前幾个有包含實際ê後一个詞無。

| 預測ê前幾个 | 15,906 組詞對ê命中率 |
|---|---|
| 頭一个 | 7.8% |
| 前 3 个 | 14.2% |
| 前 5 个 | 17.8% |

Tse m̄是評分ê成績單。一个詞後壁有真濟合理ê接法，詞層次ê預測本底就bē koh真kuân。Khah實在ê講法是：每五擺，大概有一擺ê候選內底有你beh ê詞。

## kah組句搭配表差tī佗

寫台文已經有[組句搭配表](/articles/octagram/)，兩項看起來相像，m̄-koh做ê代誌無仝：

| | 組句搭配表（octagram） | 預測下一个詞（predict） |
|---|---|---|
| 啥物時陣用 | 你拍拼音ê當時 | 詞送出了後 |
| 做啥物 | 幫你tī「暗時」kah「暗示」之間揀 | 提示後一个beh接啥物 |
| 看ê範圍 | 頭前 1–3 字kah這个詞ê頭 | 干焦頭前送出ê彼个詞 |
| 檔案 | `phah_taibun.gram` | `phah_taibun_predict.db` |

兩項lóng用仝一批語料，無衝突，各做各ê。

## 各平台

| 平台 | 外掛 | 備註 |
|---|---|---|
| Windows（小狼毫） | 官方 librime 發行版內含 | 裝寫台文就有 |
| macOS（鼠鬚管） | 內建（鼠鬚管 CHANGELOG 有寫） | 裝寫台文就有 |
| Android（Trime） | 內建 | 一鍵包已經附 `.db` |
| Linux（fcitx5／ibus） | 各發行版無仝 | 安裝腳本ē問你beh安裝無，[詳細步驟](/articles/predict-install/) |
| 網頁試拍、瀏覽器擴充功能 | 引擎有另外編入 | 免安裝，開網頁就有；阮用真ê瀏覽器試過 |

阮tī Linux 用真引擎測過；Windows kah macOS 是照官方發行版ê內容判斷，猶無kā逐个版本用真ê機器試過。

無外掛ê時，寫台文照常會使，kan-na無預測。

## 參考

- librime-predict：<https://github.com/rime/librime-predict>
- 預測詞庫按怎做：[預測詞庫按怎做](/articles/predict-data/)
- 國教院語料引用：Liao, Y.-F. (2022). TAT_MOE Corpus [2022]. Ministry of Education. (Available online at https://tggl.naer.edu.tw. Retrieved on 2026-12-15)。論文：Taiwanese Across Taiwan Corpus And Its Applications。原始檔照申請條款無公開，專案kan-na出貨統計結果。
