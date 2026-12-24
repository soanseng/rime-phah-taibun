# 研究與資料來源

寫台文不是只手寫一份 Rime 字典。這頁記錄 landing page「數字看寫台文」背後的完整故事：統計怎麼算、資料怎麼來、建置流程長什麼樣。

## 統計數字怎麼來的

首頁的四個數字與詞長分布圖，全部從出貨的 `schema/phah_taibun.dict.yaml` 直接計算：

- **217,458 詞條**：主字典的總行數（`tests/test_landing_stats.py` 重新計算並釘住首頁顯示值）。
- **詞長分布**：以讀音欄的連字符/空白切音節——1 音節 24,642、2 音節 119,713、3 音節 55,484、4 音節以上 17,619。超過一半的詞是兩音節，這是「連打整詞出現」設計的底氣。
- **5,432 個一字多音字**：同一個漢字在字典中有兩個以上讀音（文白異讀等），像講（káng·kóng·khiáng）、飯（pn̄g·huān）、翼（si̍t·i̍k）、喙（tshuì·huī）。輸入時你打得出其中任何一種讀法，候選都會列出來。
- **240K → 217,458 詞條**：ChhoeTaigi 4 本辭典（台華線頂、教育部、台日大辭典、甘字典）的原始字詞約 240K 筆，經清洗、去重、格式驗證後進主字典，再併入教育部學科術語、臺灣地名與《讀文章蓋趣味》官方讀音詞條；詞身份以（漢字, 正規化 TL 讀音）成對判定，只有漢字或只有讀音都不算同一個詞。含私用區（PUA）字元的詞條一律剔除（無特定字型會顯示成方框），`validate_dict` 擋住任何來源再帶入。

## 建置流程

`scripts/` 會下載外部語言資源，轉換 ChhoeTaigi CSV 與教育部 KipSutian ODS、抽取語料詞頻、建立華語反查、解析 LKK 與教育部推薦用字、產生輕聲詞條、匯入人工詞庫增補、併入教育部學科術語佮臺灣地名詞條、擷取雙字詞組，最後再驗證 Rime 字典格式。

1. **辭典轉換**：台華線頂、台日大辭典、教育部、甘字典與 KipSutian ODS 等資料轉成 Rime 可用格式（iTaigi、台灣植物名彙無收；Maryknoll、Embree、台灣白話基礎語句無漢羅欄，無收）。
2. **詞頻加權**：從 iCorpus、Ungian 2009、康軒課本、900 例句、NMTL、KipSutian 抽詞頻，讓常用詞優先。各語料寫法無仝（白話字 `chhin-chhiuN7`、調符 `tshin-tshiūnn`、1／4 聲免標 `in`），合併時攏轉做字典的數字調 TL 才比對；字典這爿（ChhoeTaigi KipInput 1／4 聲免標）嘛照正規碼查，免得一半詞條食無著語料加權。同音字以 iCorpus 的（漢字, 讀音）次數分配該讀音的語料總次數，所以有身份資料佮無身份資料的讀音用仝一个尺度：免調打 `long` 時，攏（long2）袂予第 5 聲的狼、廊壓落去。
3. **人工增補詞庫**：把建中的增補 CSV 轉成 Rime 詞條，跳過不合法拼音，並記錄重複與品質報告。
4. **教育部官方詞條**：解析學科術語 ODS 佮地名 ODT 清單（僅取臺灣台語欄），附上華語對照進反查表；地名括號／斜線替讀會展開，第一優勢腔為主要讀音、第二優勢腔低權重列出。
5. **輸入體驗資料**：建立華語→台語反查、輕聲候選、bigram 詞組、LKK 漢羅規則與 MOE 700 字推薦標記。bigram 詞組保留語料的聲調：帶調的 `tso3` 干焦對著讀 tso3 的字（做），袂借著較重的同音異調字（曹 tso5）；一个讀音有幾若字、上重的無明顯較重（1.2 倍）就毋造詞，免得造出「衫字」這款假詞。

## 楊允言老師的字詞頻研究

`scripts/extract_ungian_freq.py` 讀取 **Ungian_2009_KIPsupin** 專案中的 JSON 資料。這份資料來自楊允言老師提供的「教育部臺灣閩南語字詞頻調查工作」，內容是台語文作品整理成教育部台羅（KIP/TL）後的語料。腳本會解析 1,093 個 JSON 檔，抽出台羅行、切出詞 token，統計每個詞出現次數，也輸出句子給 bigram 詞組建置使用。

這很重要，因為輸入法不能只知道「有哪些字詞」，還要知道「哪些字詞在文章裡比較常出現」。有了文學與書面台語的詞頻，寫台文可以把常用詞排前面，減少選字，也讓漢羅文章、創作、教學和長文輸入更順。

## 國教院 TAT_MOE 整理文字檔

`scripts/extract_naer_freq.py` 讀國家教育研究院的「國教院整理文字檔」（教育部閩南語語音語料庫建置計畫成果，計畫主持人廖元甫教授）。檔案有 26,046 句「漢字句＋臺羅句」。臺羅句用空白分詞、連字號連音節，所以照音節數共漢字對起來，就得著（漢字詞, 讀音）。21,658 句（83%）對會齊；對袂齊的句（漢字句有數字、臺羅漏詞）規句放棄。

語料按呢用：

- **臺羅詞頻**：做第 7 个語料，參與詞頻加權。輕聲詞（`--`）無算：語料慣勢共修飾語後壁的「的」標輕聲（造成--的），若做詞條會拍斷整句組句。
- **相連詞組**：兩个相連的單音節詞（予 hōo＋我 guá）做詞組證據，予「予我」「真媠」「揣著」這款詞連打會整詞出來。
- **同字異音提示的例詞**：「作 [tsoh] 白·種作、作穡｜另 tsok·工作」的例詞先照語料的用法排。

（漢字, 讀音）次數無直接加權。一个讀音只要有身份資料，語料無出現的同音字就無語料加權；這份語料 14.9 萬詞較細，實測「圳」輸「俊」、整句命中率 0.7 → 0.6，所以干焦用佇提示。

引用：Liao, Y.-F. (2022). TAT_MOE Corpus [2022]. Ministry of Education. (Available online at https://tggl.naer.edu.tw. Retrieved on 2026-12-15)。論文：Taiwanese Across Taiwan Corpus And Its Applications。原始檔照申請條款無公開，專案干焦出貨統計結果。

## 組句搭配表（octagram）

連打的時，引擎共字典的詞接做一句。干焦看詞頻的時，免調拍 `am-si`，權重較懸的「暗示」永遠贏「暗時」，頭前寫啥物攏無差。寫台文用 Rime 官方的 [librime-octagram](https://github.com/lotem/librime-octagram) 外掛，加一張「搭配表」：組句接一个詞的時，查「前文尾 1–3 字＋這个詞」，語料內底定定按呢接就加分。

![組句搭配表按怎揀著「暗時」](octagram.svg)

有伊佮無伊的差別、國教院語料扮演的角色，見文章[組句搭配表 octagram](/articles/octagram/ ':ignore :target=_self')。

字典的權重佮搭配表 `phah_taibun.gram` 由 `scripts/build_language_weights.py` 照仝一批語料產生：

- **語料**：有漢字閣有分詞羅馬字的，攏用——iCorpus 新聞、國教院整理文字檔（打字基準用的句無入）、教育部台語辭典例句、國校仔課本、900 例句、NMTL 台語文學、楊允言 2009 語料、白話字文獻館、《讀文章蓋趣味》、IMA Taiwan Tongues 台語作家語料（1.2.2 起）。照教育部用字寫的來源加重 12 倍。台日大辭典、甘字典是非商用授權，無用。
- **寫法照字典**：搭配表比的是字面，所以語料的「個」愛先換做字典的「个」，若無查袂著。
- **字典權重是詞的機率**：語料愈捷用的詞，權重愈懸。語料無看過的詞典詞猶原贏「拆做單字硬鬥」（長詞不敗）。
- **搭配表值**：`ln P(後詞開頭 | 前文) / P(後詞開頭)`，干焦收正的，出現 2 擺以上，檔案 9 MB。
- **逐詞固定懲罰**：-6.3。方案設 `max_homophones: 30`（同音詞攏愛比）佮 `contextual_suggestions`（組句看頂一句上屏的字）。
- **擴充字無收**：librime-octagram 2026-07 以前的版本，ASCII 佮 U+4000–U+9FFF 以外的字編碼有錯，Debian／Ubuntu、小狼毫、鼠鬚管猶咧用。有 𪜶、ê 這款字的搭配，換一个版本就查袂著抑是撞著别个，所以攏無收。

國教院 held-out 句（免調連打、第一候選整句全對），librime 1.13：

| 指標 | 舊版 | 新版 |
|---|---|---|
| 整句（開發集 1,135 句） | 36.1% | 55.2% |
| 整句（測試集 584 句） | 34.9% | 50.7% |
| 2–4 音節詞（開發集） | 85.2% | 90.8% |
| 無裝 octagram 的整句（開發集） | 22.7% | 38.2% |

1.2.2（加 IMA 台語作家語料）用仝方法重量：整句開發集 56.6%、測試集 52.4%、2–4 音節詞 90.7%。

參數攏佇開發集調；測試集干焦量一擺。重現：`scripts/ranking_bench.py report`。

網頁試拍佮瀏覽器擴充功能用較細的版本：照網頁精簡字典統計、加重次數 13 以上才收（約 1.9 MB）、同音詞比 3 个。佇開發集整句約 46%（舊網頁版 31%；這是加整句重排進前量的）。網頁引擎是 My RIME 0.10.9，librime 換做 1.17.0，加 librime-octagram、librime-predict 佮整句重排外掛重新編譯，做法佇 `packaging/web-engine/`。

會變的地方：組句照語料詞頻揀，偌濟拍法的第一候選會變。例：`tang` 的首頁先出 同、當、動，銅 排佇第二頁；`ah` 先出 啊、矣，鴨 排佇第二頁。

### 整句重排（Transformer，2026-12）

參考[靈犀注音 0C](https://0c.biggo.com/technology/) 的分層做法（無用伊的程式碼），1.2.0 起的 Transformer 版（Windows、Linux；手機「寫台文 Trime」、網頁試拍；瀏覽器擴充功能下一版）加一个 4.6 MB 的細 Transformer：440 萬參數、int8、C++ 外掛 `packaging/librime-phah-rank`。統計引擎先出頭前 8 句，模型看規句重排。第一候選規句全對：

| librime | 開發集 1,135 句 | 測試集 584 句 |
|---|---|---|
| 1.13：新排序（桌面） | 55.2% | 50.7% |
| 1.17：新排序，無重排 | 54.5% | 50.9% |
| 1.17：新排序＋Transformer（1.2.0） | 58.7% | 57.9% |
| 1.17：新排序＋Transformer（1.2.1） | 61.1% | 59.2% |

1.2.2 加入 IMA Taiwan Tongues 台語作家語料（詞頻、搭配表、重排模型；模型 4.8 MB）。下表兩版用仝一个指令重量，所以 1.2.1 的數字佮頂表淡薄仔無仝：

| 引擎 | 1.2.1（開發／測試） | 1.2.2（開發／測試） |
|---|---|---|
| librime 1.13，無重排 | 55.2%／51.0% | 56.6%／52.4% |
| librime 1.17，無重排 | 54.9%／51.2% | 56.9%／52.9% |
| librime 1.17＋Transformer | 61.9%／60.3% | 63.5%／61.5% |

1.2.3 換較細的重排模型（電腦版 3.0 MB、維度 192、4 層；原本 4.8 MB、維度 256）。佮網頁的細模型仝款做法：用原語料、生成句佮 IMA 語料對頭訓練，閣學 4.8 MB 彼个的打分。librime 1.17＋Transformer 是 63.8%／62.7%。仝一台桌機（Ryzen 3 PRO 4350G）每鍵平均 15.4 → 14.1 ms，p95 38 → 34 ms。測試集干焦 584 句，差距有可能是雜訊。字表比 4.8 MB 彼个少百外个罕用字。

1.2.1 換模型（大小猶是 4.6 MB）：予 [Taigi-Llama-2-7B](https://huggingface.co/Bohanlu/Taigi-Llama-2-7B) 續寫 150 萬字台語，佮原語料做伙重訓練，閣用引擎的候選照正解佮伊的分數學排序；重排的加權對 0.4 改做 1.0。干焦調加權，是 59.6%／58.2%。測試集干焦 584 句，1.2.1 佮 1.2.0 的差距有可能是雜訊。這个模型檔授權是 CC BY-NC-SA 4.0（非商用）。

網頁試拍（瀏覽器擴充功能下一版）為著下載量，用較細的模型：1.7 MB、維度 128、4 層，共 4.8 MB 彼个做老師訓練的。配網頁精簡字典的第一候選規句全對：

| 網頁版 | 開發集 | 測試集 |
|---|---|---|
| 無重排 | 51.2% | 49.1% |
| 4.8 MB 模型 | 61.8% | 58.2% |
| 1.7 MB 模型（出貨） | 59.3% | 58.4% |

佇桌機的 Chromium，每鍵來回平均 12.5 ms（無重排 11.1 ms，4.8 MB 模型 21.8 ms）。手機猶未量。

重排愛 librime 1.17 以上的 `max_sentences`；無模型抑是超過 100 ms，就照引擎順序。試驗過程、失敗的項目、各平台的情形，看文章[揀字變準](/articles/ranking-2026-12/ ':ignore :target=_self')。

搭配表需要 librime-octagram 外掛：小狼毫（Windows）、鼠鬚管（macOS）用的官方 librime 發行版佮 Android（Trime）攏內建；Linux 安裝腳本揣無外掛會問欲安裝無（Debian／Ubuntu `librime-plugin-octagram`、Fedora `librime-octagram`、Arch 的 librime 內建）。無外掛照常會使，干焦組句無看前後文。

## 預測下一个詞（predict）

選好一个詞送出了後，候選區列出後一个詞。用 Rime 官方ê [librime-predict](https://github.com/rime/librime-predict) 外掛，加一張「詞 → 後一个詞」ê表（`phah_taibun_predict.db`）。

表用kah組句搭配表仝一批語料（`scripts/build_predict.py` 共用 `build_grammar.py` ê對齊kah寫法轉換）：相連ê兩个詞算一擺，run ê頭一个詞算句頭 `$`；出現無到 2 擺ê剪掉，逐个詞留前 8 个。結果 16,911 个詞、60,758 組、789 KiB。國教院 held-out 句無入統計。

國教院 held-out 句ê相鄰詞對（15,906 組）：頭一个預測tio̍h 7.8%，前 3 个 14.2%，前 5 个 17.8%。

兩个陷阱（細節見文章[預測詞庫按怎做](/articles/predict-data/ ':ignore :target=_self')）：

- **darts 實作**：Debian／Ubuntu ê `darts` 套件是原版 Darts（8 bytes/unit），用伊編ê外掛讀bē tio̍h darts-clone（4 bytes/unit）做ê `.db`——載入成功，查詢lóng揣無。安裝腳本編外掛ê時，kā librime 家己ê `darts.h` 排tī系統標頭頭前。
- **Enter**：librime-predict 預設 Enter 送出頭一个預測；寫台文改做收起預測、Enter 交hōo應用程式（`phah_taibun_input.lua`）。

需要 librime-predict 外掛：小狼毫、鼠鬚管、Android（Trime）內建；網頁試拍ê引擎（My RIME）有另外編入，做法tī `packaging/web-engine/`。

## 設計細節

這些是首頁「設計細節精選」三條的完整版：

- **萬用查字不只開頭可用**：不確定哪一段拼音時，可以打 `si?`、`s?ah`、`tsh?` 這類模式查音節，再進一步選字。
- **字典查無的詞也能逐音節組**：打 `kio-tiann` 或整句連打，候選自動逐音節組合；用 `-` 斷音節，打完一個音節就按候選前的字母（例如 `kio` 後按「橋」前面的字母）逐字選出想要的字——選字就是選調，最後得到如「橋鼎」。
- **字典裡的詞，連打會整詞出現**：詞典權重保證整詞優先：連續輸入 `tsiah8-png7`，「食飯」會以整詞排在前頭，不會被拆成單字組句；高頻單字也搶不走整詞的位置。字典外的詞才走逐音節組合。
- **注音反查會回到台語候選**：用 `~` 從華語注音找字後，會把台語拼音送回主輸入流程，並在註解和全羅輸出中顯示調符。
- **輕聲候選來自字典和規則**：從語料建立輕聲詞條，也在輸入時即時產生輕聲候選，保留 `--` 標記，像「轉--來」「食--飽」這種用法不會被吃掉。
- **POJ/TL 調符細節有特別處理**：針對 `oa`、`oe`、`ui`、`iu`、`nng`、`nn` 轉 `ⁿ` 等細節反覆修正，避免輸出看起來不像真正的白話字或台羅。
- **候選區直接提示推薦用字**：**◆** 標示推薦漢字，**★** 標示推薦羅馬字，來源包含 LKK 漢羅規範與教育部推薦用字 700 字詞。
- **鍵盤流程為長文輸入調整**：候選前的字母（`q w d f z x v y`）隨時能選字，聲調打好後也可直接按數字；`\` 可在漢羅和全羅間切換；`F4` 選單切的輸出模式會記住（組字中 `Ctrl+Shift+P`／`L`／`M` 的臨時切換不會）。

## 外部資源

### 辭典與用字標準

- [ChhoeTaigi 台語字詞資料庫](https://github.com/ChhoeTaigi/ChhoeTaigiDatabase)：取其中 4 本辭典 CSV（台華線頂、教育部、台日大辭典、甘字典，約 240K 筆原始字詞）。
- [KipSutianDataMirror](https://github.com/ChhoeTaigi/KipSutianDataMirror)：教育部台語辭典鏡像，ODS 詞目進主字典並提供注音反查讀音，例句進詞頻語料。
- [LKK 用字表](https://docs.google.com/spreadsheets/d/1ICPcP3PuEdLirax-HBLtewiOz53KzAfpme9sjmoIO-w)：李江却台語文教基金會漢羅用字規範（雲端版），決定哪些詞輸出漢字或羅馬字；修訂紀錄見[用字表修訂歷史](https://docs.google.com/document/d/1On4wdYHUlvau9jsdsqUjfucmBwiatnixXdwvH12IhhY)。
- [教育部推薦 700 字](https://github.com/yiufung/minnan-700)：候選區 ◆ 推薦漢字標記。
- [建中的教育部臺灣台語輸入法詞庫增補檔案](https://github.com/luke871016/Taigi-Input-method-dictionary-supplement)：政府機關、行政區、數字時間日期、常見人名、台/臺變體與 LKK 羅馬字詞。
- [moe_minkalaok](https://github.com/Taiwanese-Corpus/moe_minkalaok)：閩南語卡拉OK正字字表，作為教育部用字規範參考。

### 教育部官方資料

- [學科術語臺灣台語對譯（STTI）](https://stti.moe.edu.tw/)：8 大領域學科術語的台語對譯（5,500+ 詞條），只取臺灣台語欄。依教育部[網站資料開放宣告](https://stti.moe.edu.tw/website-information-opening-announcement/?lang=sutgi)：無償、非專屬、可再授權，得重製、改作、編輯、公開傳輸，須註明出處，不得惡意變更原資訊；頁尾另有 All rights reserved 字樣，以開放宣告為準。
- [公視台語台《台語新詞辭庫》](https://www.taigitv.org.tw/taigi-words)：專家學者討論新興詞彙的台語講法，約 2,100 條；文字內容以 CC BY 4.0 授權，標示來源（公視台語台）。只用來驗證 Emoji 詞表的詞目，不收進主字典。
- [以本土語言標注臺灣地名](https://language.moe.gov.tw/001/Upload/Files/site_content/M0001/mhigeonames/twplacename.html)：第 1 階段鐵路／捷運／高鐵／台灣好行站名清單＋第 2 階段行政區、聚落、自然實體、公共設施、街道（8,000+ 詞條），創用 CC 姓名標示 3.0 臺灣。僅取臺灣台語欄；第一優勢腔為主要讀音（權重 700），第二優勢腔為替讀（650）。

### 語料與詞頻

- [Taiwanese-Corpus/hue7jip8](https://github.com/Taiwanese-Corpus/hue7jip8)：台語、族語、客語語料清單，包含楊允言詞頻研究路徑。
- [Ungian_2009_KIPsupin](https://github.com/Taiwanese-Corpus/Ungian_2009_KIPsupin)：楊允言詞頻資料，教育部臺灣閩南語字詞頻調查。
- [IMA Taiwan Tongues 台語作家語料](https://huggingface.co/datasets/IMA-Taiwan/ima-taiwanese-corpus-merged) — 中華民國資訊經理人協會（IMA-Taiwan），作家授權的台文（CC BY-NC 4.0，非商用）；詞頻、搭配表、重排模型用，只出貨統計值佮模型
- [iCorpus 臺華平行新聞語料庫](https://github.com/Taiwanese-Corpus/icorpus_ka1_han3-ji7)：2008-2014 新聞語料，計算真實新聞用詞頻率。
- [NMTL 文學語料](https://github.com/Taiwanese-Corpus/nmtl_2006_dadwt)：2,169 篇台語漢羅與全羅文學作品，作為漢羅書寫慣例參考。
- [康軒國小台語課本](https://github.com/Taiwanese-Corpus/kok4hau7-kho3pun2)：12 冊漢字與台羅對照，補日常教學詞彙。
- [常用 900 例句](https://github.com/Taiwanese-Corpus/Sin1pak8tshi7_2015_900-le7ku3)：詞條漢字、台羅與例句，補日常高頻詞；詞條亦列入 ◆ 推薦用字（與700字同層加成，跨來源去重）。

### 輸入法與語言工具參考

- [glll4678/rime-taigi](https://github.com/glll4678/rime-taigi)：既有 Rime 台語方案，參考 schema 結構與方言碼。
- [rime-liur](https://github.com/ryanwuson/rime-liur)：蝦米 Rime 方案，參考查碼、造詞、符號、日期等 Lua 模組架構。
- [rime-taigi-tps](https://github.com/YuRen-tw/rime-taigi-tps)：方音符號台語方案，參考字典格式與方音鍵盤配置。
- [意傳輕聲分析器](https://github.com/i3thuan5/khin1siann1-hun1sik4)：輕聲詞頻、書寫規範與分詞邏輯參考。
- [意傳臺灣言語工具](https://github.com/i3thuan5/tai5-uan5_gian5-gi2_kang1-ku7)：音標轉換與台文 NLP 工具參考。
- [KeSi](https://github.com/i3thuan5/KeSi)：輕量 POJ↔TL 轉換工具。

### 字型與字形

- [ButTaiwan/taigivs](https://github.com/ButTaiwan/taigivs)：字咍台語字型與 IVS 對照表，作為特殊台文漢字顯示參考。

各來源的授權與商用限制，詳見 [LICENSE](https://github.com/soanseng/rime-phah-taibun/blob/main/LICENSE) 的 per-source 對照表。
