# ruff: noqa: RUF001, RUF002, RUF003, E501
"""產生使用手冊的操作動畫（docs/assets/img/guide/*.svg）。

每張圖是一個單檔 SVG，內含 CSS 動畫：一個「狀態」就是一個畫面（打的字、候選、按的鍵、
說明），依序淡入淡出，最後一格停久一點再重來。prefers-reduced-motion 時直接顯示最後一格。

畫面上的候選與輸出都是真 librime 1.13.1 + 本專案 schema 逐鍵實測的結果
（2026-12-17）；改了 schema／字典之後，請重測再改這裡的 SCENES。

    uv run python scripts/build_guide_animations.py          # 寫檔
    uv run python scripts/build_guide_animations.py --check  # 確認檔案是最新的
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass, field
from html import escape
from pathlib import Path

OUT_DIR = Path(__file__).resolve().parent.parent / "docs" / "assets" / "img" / "guide"

INK, MUTED, LINE, ALT, GREEN, SOFT = "#1a1f1d", "#5b6560", "#e3e7e4", "#f5f7f5", "#0b6f55", "#e6f2ed"
W = 720
WIN_X, WIN_Y = 24, 64
LINE_Y = 128  # baseline of the typing line (relative to canvas)
POPUP_Y = 148
HOLD_END = 3.2  # seconds the last state stays


@dataclass
class Row:
    key: str
    text: str
    gloss: str = ""


@dataclass
class State:
    dur: float
    note: str
    commit: str = ""
    pre: str = ""
    rows: list[Row] = field(default_factory=list)
    hi: int = -1
    key: str = ""
    more: bool = False  # draw a faint "⋮" row under the list
    flag: bool = False  # 打字區畫台灣旗（旗幟 emoji 在 Windows 沒有字型，改用手繪）


@dataclass
class Scene:
    slug: str
    title: str
    states: list[State]
    row_h: int = 40


def _rows(*items: tuple[str, str] | tuple[str, str, str]) -> list[Row]:
    return [Row(*item) for item in items]


Q8 = "qwdfzxvy"


def std(*texts: tuple[str, str]) -> list[Row]:
    return [Row(Q8[i], t, g) for i, (t, g) in enumerate(texts)]


def keyed(keys: str, *texts: tuple[str, str]) -> list[Row]:
    return [Row(keys[i], t, g) for i, (t, g) in enumerate(texts)]


TSIAH = (("食", "tsia̍h"), ("tsiah", ""), ("隻", "tsiah"), ("tsia̍h", ""), ("姊仔", "tsí-á"))
TSIAH8 = (("食", "tsia̍h"), ("tsia̍h", ""), ("炸", "tsia̍h"), ("炙", "tsia̍h"))

SCENES: list[Scene] = [
    Scene(
        "select-keys",
        "選字：候選前面的字母就是選字鍵",
        [
            State(2.4, "打拼音 tsiah，候選前面標著選字鍵 q w d f z x v y", pre="tsiah", rows=std(*TSIAH)),
            State(1.6, "直接按 d ＝ 選第 3 個，不用先切換模式", pre="tsiah", rows=std(*TSIAH), hi=2, key="d"),
            State(1.4, "送出「隻」", commit="隻", key="d"),
            State(
                2.4,
                "有打聲調時（tsiah8），聲調後面的數字改成選字",
                commit="隻",
                pre="tsiah8",
                rows=std(*TSIAH8),
            ),
            State(1.6, "按 3 ＝ 第 3 個候選", commit="隻", pre="tsiah8", rows=std(*TSIAH8), hi=2, key="3"),
            State(HOLD_END, "送出「炸」", commit="隻炸", key="3"),
        ],
    ),
    Scene(
        "telex",
        "Telex：聲調打在字母上，數字專門選字",
        [
            State(
                2.6,
                "ziahv：z ＝ ts，v ＝ 第 8 調（收 -h 的入聲）",
                pre="ziah8",
                rows=keyed("12345678", ("食", "tsia̍h"), ("tsia̍h", ""), ("炸", "tsia̍h"), ("炙", "tsia̍h")),
                key="v",
            ),
            State(1.6, "Space 送出第一個候選", commit="食", key="Space"),
            State(
                2.2,
                "taid：d ＝ 第 5 調",
                commit="食",
                pre="tai5",
                rows=keyed("12345678", ("台", "tâi"), ("埋", "tâi"), ("檯", "tâi"), ("tâi", "")),
                key="d",
            ),
            State(
                2.4,
                "同一個調鍵再按一次 ＝ 取消聲調",
                commit="食",
                pre="tai",
                rows=keyed("12345678", ("代", "tāi"), ("台", "tâi"), ("帶", "tài"), ("tài", "")),
                key="d",
            ),
            State(
                HOLD_END + 0.8,
                "換按別的調鍵 ＝ 改調：d 換成 v（第 2 調）",
                commit="食",
                pre="tai2",
                rows=keyed("12345678", ("歹", "tái"), ("滓", "tái"), ("tái", "")),
                key="v",
            ),
        ],
    ),
    Scene(
        "manual-hanlo",
        "手動漢羅：自己決定哪個詞寫成羅馬字",
        [
            State(
                2.4,
                "切到「手動漢羅」（F4）。整句預設全寫漢字",
                pre="gua-beh-khi",
                rows=std(("我欲去", "guá-beh-khì"), ("我欲", "guá-beh"), ("我", "guá")),
                more=True,
            ),
            State(
                1.8,
                "↓ ↓ 反白想寫成羅馬字的詞「我」",
                pre="gua-beh-khi",
                rows=std(("我欲去", "guá-beh-khì"), ("我欲", "guá-beh"), ("我", "guá")),
                hi=2,
                key="↓ ↓",
                more=True,
            ),
            State(
                2.2,
                "按 \\ ＝ 標記，「我」改成羅馬字 Guá；繼續處理後面",
                commit="Guá",
                pre="beh-khi",
                rows=std(("欲去", "beh-khì"), ("欲--去", "beh--khì"), ("欲起", "beh-khí")),
                key="\\",
            ),
            State(HOLD_END, "Space 送出：標記的是羅馬字，其餘是漢字", commit="Guá 欲去", key="Space"),
        ],
    ),
    Scene(
        "reverse",
        "注音反查：用華語注音找台語字",
        [
            State(1.6, "按 ~ 進入反查（候選區顯示「注音反查」）", pre="~", key="~"),
            State(
                2.6,
                "用注音打華語「孩子」ㄏㄞˊㄗ（鍵盤 c 9 6 y）",
                pre="~ㄏㄞˊㄗ",
                rows=_rows(("", "孩子"), ("", "還在"), ("", "還早"), ("", "還曾")),
                key="c 9 6 y",
            ),
            State(
                2.6,
                "Space：華語轉成台語讀音 gin2 a2，回到主輸入",
                pre="gin2 a2",
                rows=std(("囡仔", "gín-á"), ("囡--仔", "gín--á"), ("gín仔", "gín-á"), ("gín-á", "gín-á")),
                key="Space",
            ),
            State(HOLD_END, "再按 Space 送出台語字「囡仔」", commit="囡仔", key="Space"),
        ],
    ),
    Scene(
        "wildcard",
        "萬用查字：只記得韻母，用 ? 代替聲母",
        [
            State(
                2.4,
                "?iah：列出所有 -iah 音節，後面是這個音節有幾個字",
                pre="?iah",
                rows=_rows(
                    ("", "iah", "20 個字（零聲母）"),
                    ("", "piah", "6 個字"),
                    ("", "phiah", "9 個字"),
                    ("", "tiah", "5 個字"),
                    ("", "thiah", "2 個字"),
                    ("", "niah", "1 個字"),
                    ("", "liah", "14 個字"),
                    ("", "kiah", "6 個字"),
                ),
                key="?iah",
            ),
            State(
                1.8,
                "Page Down 翻到下一頁",
                pre="?iah",
                rows=_rows(
                    ("", "khiah", "2 個字"),
                    ("", "giah", "7 個字"),
                    ("", "ngiah", "1 個字"),
                    ("", "tsiah", "20 個字"),
                    ("", "tshiah", "8 個字"),
                    ("", "siah", "10 個字"),
                    ("", "jiah", "4 個字"),
                    ("", "hiah", "5 個字"),
                ),
                key="Page Down",
            ),
            State(
                1.8,
                "↓ ↓ ↓ 移到 tsiah（這一步用方向鍵，字母鍵不能選）",
                pre="?iah",
                rows=_rows(
                    ("", "khiah", "2 個字"),
                    ("", "giah", "7 個字"),
                    ("", "ngiah", "1 個字"),
                    ("", "tsiah", "20 個字"),
                    ("", "tshiah", "8 個字"),
                    ("", "siah", "10 個字"),
                    ("", "jiah", "4 個字"),
                    ("", "hiah", "5 個字"),
                ),
                hi=3,
                key="↓ ↓ ↓",
            ),
            State(
                2.4,
                "Space：音節送回主輸入，列出 tsiah 的字",
                pre="tsiah",
                rows=std(*TSIAH),
                key="Space",
            ),
            State(HOLD_END, "再按 Space 送出「食」", commit="食", key="Space"),
        ],
        row_h=32,
    ),
    Scene(
        "lighttone",
        "輕聲：同一個音，自動多一個 -- 的變體",
        [
            State(
                2.8,
                "au-jit：後日（以後）；後面還有輕聲變體 後--日（後天）",
                pre="au-jit",
                rows=std(("後日", "āu-ji̍t"), ("後--日", "āu--ji̍t"), ("āu-ji̍t", "")),
                more=True,
            ),
            State(
                1.6,
                "↓ 反白輕聲那個",
                pre="au-jit",
                rows=std(("後日", "āu-ji̍t"), ("後--日", "āu--ji̍t"), ("āu-ji̍t", "")),
                more=True,
                hi=1,
                key="↓",
            ),
            State(HOLD_END, "Space 送出「後--日」", commit="後--日", key="Space"),
        ],
    ),
    Scene(
        "phrase",
        "查字模式：; 加拼音，一個字一個字查",
        [
            State(
                2.2,
                ";tsiah：只查字，不組詞",
                pre=";tsiah",
                rows=_rows(("", "食"), ("", "隻"), ("", "才"), ("", "tsia̍h"), ("", "chia̍h")),
                key=";tsiah",
            ),
            State(1.4, "Space 送出反白的第一個「食」", commit="食", key="Space"),
            State(
                2.0,
                "再 ;ho 查下一個字",
                commit="食",
                pre=";ho",
                rows=_rows(("", "熇"), ("", "好"), ("", "hô"), ("", "Hô")),
                key=";ho",
            ),
            State(
                1.6,
                "↓ 反白「好」",
                commit="食",
                pre=";ho",
                rows=_rows(("", "熇"), ("", "好"), ("", "hô"), ("", "Hô")),
                hi=1,
                key="↓",
            ),
            State(HOLD_END, "Space 送出：食好", commit="食好", key="Space"),
        ],
    ),
    Scene(
        "homophone",
        "同音選字：剛送出一個字，按 ' 看同音字",
        [
            State(2.2, "打 tsiah8，Space 送出「食」", pre="tsiah8", rows=std(*TSIAH8)),
            State(1.4, "「食」送出了", commit="食", key="Space"),
            State(
                2.4,
                "緊接著按 '：列出 tsiah8 的所有字",
                commit="食",
                pre="tsiah8",
                rows=std(*TSIAH8),
                key="'",
            ),
            State(
                1.6,
                "↓ ↓ 反白「炸」",
                commit="食",
                pre="tsiah8",
                rows=std(*TSIAH8),
                hi=2,
                key="↓ ↓",
            ),
            State(
                HOLD_END + 0.8,
                "Space 送出。同音字接在後面，打錯的前一個字要自己刪掉",
                commit="食炸",
                key="Space",
            ),
        ],
    ),
    Scene(
        "punct",
        "全形標點：漢羅直接打，全羅維持半形",
        [
            State(
                2.2,
                "漢羅模式：打完整句 gua-beh-khi",
                pre="gua-beh-khi",
                rows=std(("我beh去", "guá-beh-khì"), ("我beh", "guá-beh"), ("我", "guá")),
                more=True,
            ),
            State(
                2.2,
                "直接按 ,：整句先送出，再補全形逗號 ，",
                commit="我beh去，",
                key=",",
            ),
            State(
                2.4,
                "Ctrl+, ：這一個逗號臨時改成半形",
                commit="我beh去，,",
                key="Ctrl+,",
            ),
            State(
                2.6,
                "全羅模式：標點預設半形，整句送出羅馬字",
                commit="Guá-beh-khì,",
                key=",",
            ),
            State(
                HOLD_END + 0.8,
                "全羅模式的 Ctrl+. 才輸出全形句號 。",
                commit="Guá-beh-khì,。",
                key="Ctrl+.",
            ),
        ],
    ),
    Scene(
        "symbols",
        "符號選單：按 ` 開選單，` 加兩位數字直達分類",
        [
            State(
                2.4,
                "按 `：50 個分類目錄，往後翻有台羅調符",
                pre="`",
                rows=_rows(
                    ("q", "`", "~〔半角〕"),
                    ("w", "[01]一般  [02]括號  [03]引號  [04]豎標  [05]數學"),
                    ("d", "[06]單位  [07]貨幣  [08]分數  [09]上標  [10]下標"),
                    ("f", "[11]注音  [12]拼音  [13]音標  [14]平假  [15]片假"),
                ),
                more=True,
                key="`",
            ),
            State(
                2.0,
                "Page Down 翻頁：後面是台羅調符",
                pre="`",
                rows=_rows(
                    ("q", "[36]框數  [37]框漢  [38]點數  [39]羅馬  [40]箭頭"),
                    ("w", "[41]線段  [42]框線  [43]圓形  [44]三角  [45]方形"),
                    ("d", "[46]星星  [47]八卦  [48]易經  [49]音樂  [50]圖案"),
                    ("f", "á", "~第二聲 (TL)"),
                    ("z", "à", "~第三聲 (TL)"),
                    ("x", "â", "~第五聲 (TL)"),
                    ("v", "ā", "~第七聲 (TL)"),
                    ("y", "a̍", "~第八聲 (TL)"),
                ),
                key="Page Down",
            ),
            State(
                1.8,
                "按 f ＝ 選「á」",
                commit="á",
                key="f",
            ),
            State(
                2.2,
                "知道分類號碼就直達：`25 ＝ 性別",
                commit="á",
                pre="`25",
                rows=std(("♂", "~性別"), ("♀", "~性別"), ("⚦", "~性別")),
                more=True,
                key="`25",
            ),
            State(HOLD_END, "按 q ＝ 選「♂」", commit="á♂", key="q"),
        ],
        row_h=36,
    ),
    Scene(
        "emoji-word",
        "Emoji：打詞，候選裡直接有附加的 Emoji",
        [
            State(
                2.6,
                "打 tai5-uan5：台灣、臺灣，後面附加台灣旗 Emoji",
                pre="tai5-uan5",
                rows=std(
                    ("台灣", "tâi-uân"),
                    ("臺員", "tâi-uân"),
                    ("臺灣", "tâi-uân"),
                    ("🇹🇼", "~Emoji"),
                ),
                more=True,
            ),
            State(
                1.6,
                "按 f ＝ 選第 4 個",
                pre="tai5-uan5",
                rows=std(
                    ("台灣", "tâi-uân"),
                    ("臺員", "tâi-uân"),
                    ("臺灣", "tâi-uân"),
                    ("🇹🇼", "~Emoji"),
                ),
                hi=3,
                more=True,
                key="f",
            ),
            State(
                HOLD_END,
                "送出台灣旗；Emoji 是附加候選，不會取代漢字（F4 可關）",
                flag=True,
                key="f",
            ),
        ],
    ),
    Scene(
        "emoji-menu",
        "Emoji 分類瀏覽：`e 加分類號碼",
        [
            State(
                2.4,
                "按 `e：Unicode 分類（括號是 Emoji 數量）",
                pre="`e",
                rows=std(
                    ("e1 笑臉與情感 (168)", ""),
                    ("e2 人與身體 (2260)", ""),
                    ("e3 動物與自然 (153)", ""),
                    ("e4 食物與飲料 (135)", ""),
                    ("e5 旅行與地點 (218)", ""),
                ),
                more=True,
                key="`e",
            ),
            State(
                2.4,
                "`e1：笑臉類（右邊是英文名稱，可用 Page Down 翻頁）",
                pre="`e1",
                rows=std(
                    ("😀", "~grinning face"),
                    ("😃", "~grinning face with big eyes"),
                    ("😄", "~grinning face with smiling eyes"),
                ),
                more=True,
                key="`e1",
            ),
            State(
                HOLD_END,
                "按 q ＝ 送出 😀（Esc 取消；旗幟在 `e9）",
                commit="😀",
                key="q",
            ),
        ],
        row_h=40,
    ),
]


@dataclass
class Step:
    title: str
    detail: str


@dataclass
class StepsScene:
    """步驟圖：步驟一格一格亮起來，最後全部亮著停一下（沒有假的手機畫面，只畫手冊寫的步驟）。"""

    slug: str
    title: str
    steps: list[Step]
    foot: str


STEP_SCENES: list[StepsScene] = [
    StepsScene(
        "android-deploy",
        "Android 一鍵包：五步裝好",
        [
            Step("裝前端並啟用", "同文 Trime（F-Droid 或同文 Releases）；裝完在系統設定啟用"),
            Step("下載一鍵包", "Releases 的 PhahTaiBun-Trime.zip（要嘸蝦米改抓 -liur.zip）"),
            Step("解壓到 Rime 使用者資料夾", "用 App 顯示的路徑；Android 11+ 多數檔案總管進不了 Android/data"),
            Step("在 App 裡重新部署", "同文選單 → 重新部署"),
            Step("在方案清單選「寫台文(台)」", "Android 不是按 F4；選好就能打 gua beh khi"),
        ],
        "想省事：直接裝客製 APK「寫台文 Trime」，方案已預裝，不必找檔案、不必重新部署",
    ),
    StepsScene(
        "personalize",
        "個人化：記住你選過的字，但加成有上限",
        [
            Step("選字時記下「漢字＋讀音」一對", "選「隻」(tsiah) 記一筆；「重 tāng」「重 tîng」是兩筆，不互相拉抬"),
            Step("次數累加", "學習檔 phah_taibun_learning.tsv 實際內容：隻 ⇥ tsiah ⇥ 8（選了 8 次）"),
            Step("加成有上限", "選滿約 40 次到頂，最多加 2 分，常用字不會無限膨脹"),
            Step("30 天沒選，加成減半", "久沒用的字自然退回原本排序"),
            Step("只在分數接近時才改排序", "超不過字典裡明顯更常見的詞：tsiah 的「食」仍然排第一"),
        ],
        "想重置：刪掉使用者資料夾的 phah_taibun_learning.tsv，重新部署",
    ),
]


def _fmt(x: float) -> str:
    return f"{x:.2f}".rstrip("0").rstrip(".")


def render(scene: Scene) -> str:
    n_rows = max((len(s.rows) + (1 if s.more else 0) for s in scene.states), default=0)
    popup_h = n_rows * scene.row_h + 16
    win_h = (POPUP_Y - WIN_Y) + popup_h + 24
    foot_y = WIN_Y + win_h + 46
    height = foot_y + 38

    total = sum(s.dur for s in scene.states)
    css_frames: list[str] = []
    groups: list[str] = []
    t = 0.0
    last = len(scene.states) - 1
    for i, st in enumerate(scene.states):
        on = t / total * 100
        t += st.dur
        off = 100.0 if i == last else t / total * 100
        a, b = max(on - 0.5, 0), min(off, 98.5)
        if i == last:
            css_frames.append(
                f"@keyframes s{i} {{ 0%, {_fmt(a)}% {{ opacity: 0; }} {_fmt(on)}%, 97% {{ opacity: 1; }} 100% {{ opacity: 0; }} }}"
            )
        elif i == 0:
            css_frames.append(
                f"@keyframes s{i} {{ 0%, {_fmt(b)}% {{ opacity: 1; }} {_fmt(min(off + 0.5, 100))}%, 100% {{ opacity: 0; }} }}"
            )
        else:
            css_frames.append(
                f"@keyframes s{i} {{ 0%, {_fmt(a)}% {{ opacity: 0; }} {_fmt(on)}%, {_fmt(b)}% {{ opacity: 1; }} {_fmt(min(off + 0.5, 100))}%, 100% {{ opacity: 0; }} }}"
            )
        groups.append(_state_group(scene, i, st, i == last, popup_h, foot_y))

    css = "\n    ".join(css_frames)
    state_css = "\n    ".join(f".s{i} {{ animation-name: s{i}; }}" for i in range(len(scene.states)))
    desc = "；".join(f"{k + 1}. {s.note}" for k, s in enumerate(scene.states))
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {height}" role="img" aria-labelledby="t d">
  <title id="t">{escape(scene.title)}</title>
  <desc id="d">{escape(desc)}</desc>
  <defs><filter id="sh" x="-10%" y="-10%" width="120%" height="140%"><feDropShadow dx="0" dy="4" stdDeviation="6" flood-color="#10201a" flood-opacity="0.14"/></filter></defs>
  <style>
    text {{ font-family: "Noto Sans TC", "PingFang TC", "Microsoft JhengHei", sans-serif; fill: {INK}; }}
    .mono {{ font-family: "SFMono-Regular", Consolas, "Liberation Mono", monospace; }}
    .ttl {{ font-size: 21px; font-weight: 700; fill: {GREEN}; }}
    .ln {{ font-size: 28px; }} .pre {{ fill: {GREEN}; text-decoration: underline; }}
    .cand {{ font-size: 21px; }} .gloss {{ font-size: 15px; fill: {MUTED}; }} .ck {{ font-size: 15px; font-weight: 700; }}
    .cap {{ font-size: 20px; font-weight: 700; }} .note {{ font-size: 17px; }}
    .dim {{ fill: {MUTED}; }}
    .a {{ animation-duration: {_fmt(total)}s; animation-iteration-count: infinite; animation-timing-function: linear; opacity: 0; }}
    .fin {{ opacity: 0; }}
    {css}
    {state_css}
    @media (prefers-reduced-motion: reduce) {{ .a {{ animation: none; }} .fin {{ opacity: 1; }} }}
  </style>
  <rect width="{W}" height="{height}" rx="18" fill="#fff"/>
  <text x="{WIN_X}" y="40" class="ttl">{escape(scene.title)}</text>
  <rect x="{WIN_X}" y="{WIN_Y}" width="{W - 2 * WIN_X}" height="{win_h}" rx="12" fill="#fff" stroke="#c9d0cb"/>
  <path d="M{WIN_X} {WIN_Y + 28} H{W - WIN_X}" stroke="{LINE}"/>
  <circle cx="{WIN_X + 18}" cy="{WIN_Y + 14}" r="5" fill="#d9ddda"/><circle cx="{WIN_X + 35}" cy="{WIN_Y + 14}" r="5" fill="#d9ddda"/><circle cx="{WIN_X + 52}" cy="{WIN_Y + 14}" r="5" fill="#d9ddda"/>
{chr(10).join(groups)}
</svg>
"""


STEP_H = 86


def render_steps(scene: StepsScene) -> str:
    n = len(scene.steps)
    hold = 3.0
    per = 1.9
    total = per * n + hold
    height = 64 + n * STEP_H + 70
    css: list[str] = []
    body: list[str] = []
    for i, st in enumerate(scene.steps):
        on = i * per / total * 100
        css.append(
            f"@keyframes t{i} {{ 0%, {_fmt(max(on - 0.5, 0))}% {{ opacity: 0.28; }} {_fmt(on)}%, 97% {{ opacity: 1; }} 100% {{ opacity: 0.28; }} }}"
        )
        css.append(
            f"@keyframes h{i} {{ 0%, {_fmt(max(on - 0.5, 0))}% {{ fill: {ALT}; stroke: {LINE}; }} {_fmt(on)}%, {_fmt((i + 1) * per / total * 100)}% {{ fill: {SOFT}; stroke: {GREEN}; }} {_fmt(min((i + 1) * per / total * 100 + 0.5, 100))}%, 100% {{ fill: {ALT}; stroke: {LINE}; }} }}"
        )
        y = 64 + i * STEP_H
        body.append(
            f'  <g class="a t{i}">'
            f'<rect class="a h{i}" x="{WIN_X}" y="{y}" width="{W - 2 * WIN_X}" height="{STEP_H - 12}" rx="12" fill="{ALT}" stroke="{LINE}"/>'
            f'<circle cx="{WIN_X + 34}" cy="{y + 37}" r="19" fill="{GREEN}"/>'
            f'<text x="{WIN_X + 34}" y="{y + 44}" text-anchor="middle" class="cap" style="fill:#fff">{i + 1}</text>'
            f'<text x="{WIN_X + 70}" y="{y + 32}" class="cand" style="font-weight:700">{escape(st.title)}</text>'
            f'<text x="{WIN_X + 70}" y="{y + 58}" class="gloss">{escape(st.detail)}</text>'
            "</g>"
        )
    css_text = "\n    ".join(css)
    anim = "\n    ".join(
        f".t{i} {{ animation-name: t{i}; }} .h{i} {{ animation-name: h{i}; opacity: 1; }}" for i in range(n)
    )
    desc = "；".join(f"{i + 1}. {st.title}（{st.detail}）" for i, st in enumerate(scene.steps)) + "。" + scene.foot
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {height}" role="img" aria-labelledby="t d">
  <title id="t">{escape(scene.title)}</title>
  <desc id="d">{escape(desc)}</desc>
  <style>
    text {{ font-family: "Noto Sans TC", "PingFang TC", "Microsoft JhengHei", sans-serif; fill: {INK}; }}
    .ttl {{ font-size: 21px; font-weight: 700; fill: {GREEN}; }}
    .cand {{ font-size: 21px; }} .gloss {{ font-size: 15px; fill: {MUTED}; }}
    .cap {{ font-size: 20px; font-weight: 700; }} .note {{ font-size: 17px; }}
    .a {{ animation-duration: {_fmt(total)}s; animation-iteration-count: infinite; animation-timing-function: linear; }}
    {css_text}
    {anim}
    @media (prefers-reduced-motion: reduce) {{ .a {{ animation: none; opacity: 1; }} .a[class*="h"] {{ fill: {SOFT}; stroke: {GREEN}; }} }}
  </style>
  <rect width="{W}" height="{height}" rx="18" fill="#fff"/>
  <text x="{WIN_X}" y="40" class="ttl">{escape(scene.title)}</text>
{chr(10).join(body)}
  <text x="{WIN_X}" y="{height - 26}" class="note">{escape(scene.foot)}</text>
</svg>
"""


def _state_group(scene: Scene, i: int, st: State, is_last: bool, popup_h: int, foot_y: int) -> str:
    cls = f"a s{i}" + (" fin" if is_last else "")
    out = [f'  <g class="{cls}">']
    # typing line: committed text (ink) then preedit (green, underlined)
    line = ""
    if st.commit:
        line += f"<tspan>{escape(st.commit)}</tspan>"
    if st.pre:
        sp = (
            " "
            if st.commit and not st.commit.endswith(" ") and st.pre and st.pre[0].isascii() and st.commit[-1].isascii()
            else ""
        )
        line += f'<tspan class="pre">{escape(sp + st.pre)}</tspan>'
    if line and not st.flag:
        out.append(f'    <text x="{WIN_X + 24}" y="{LINE_Y}" class="ln">{line}</text>')
    if st.flag:
        out.append("    " + _flag(WIN_X + 24, LINE_Y - 28, 42))
    # candidate popup
    if st.rows:
        rh = scene.row_h
        n = len(st.rows) + (1 if st.more else 0)
        h = n * rh + 16
        out.append(
            f'    <rect x="{WIN_X + 24}" y="{POPUP_Y}" width="500" height="{h}" rx="10" fill="#fff" stroke="#c9d0cb" filter="url(#sh)"/>'
        )
        for r, row in enumerate(st.rows):
            y = POPUP_Y + 8 + r * rh
            if r == st.hi:
                out.append(f'    <rect x="{WIN_X + 30}" y="{y}" width="488" height="{rh - 2}" rx="7" fill="{SOFT}"/>')
            mid = y + rh / 2 + 7
            x = WIN_X + 44
            if row.key:
                on = r == st.hi
                out.append(
                    f'    <rect x="{x}" y="{y + (rh - 26) / 2 - 1:.0f}" width="26" height="26" rx="6" fill="{GREEN if on else ALT}" stroke="{GREEN if on else LINE}"/>'
                    f'<text x="{x + 13}" y="{mid - 1:.0f}" text-anchor="middle" class="ck mono" fill="{"#fff" if on else INK}" style="fill:{"#fff" if on else INK}">{escape(row.key)}</text>'
                )
                x += 40
            if row.text == FLAG:
                out.append("    " + _flag(x, mid - 22))
            else:
                out.append(f'    <text x="{x}" y="{mid:.0f}" class="cand">{escape(row.text)}</text>')
            if row.gloss:
                gx = WIN_X + 44 + 200
                out.append(f'    <text x="{gx}" y="{mid:.0f}" class="gloss">{escape(_gloss(row.gloss))}</text>')
        if st.more:
            y = POPUP_Y + 8 + len(st.rows) * rh + rh / 2 + 4
            out.append(f'    <text x="{WIN_X + 58}" y="{y:.0f}" class="cand dim">⋮</text>')
    # footer: key cap + note
    x = WIN_X
    if st.key:
        w = max(64, 13 * len(st.key) + 34)
        out.append(
            f'    <rect x="{x}" y="{foot_y - 30}" width="{w}" height="42" rx="9" fill="{ALT}" stroke="#c9d0cb"/>'
            f'<path d="M{x + 6} {foot_y + 12} H{x + w - 6}" stroke="#c9d0cb" stroke-width="3"/>'
            f'<text x="{x + w / 2:.0f}" y="{foot_y - 2}" text-anchor="middle" class="cap mono">{escape(st.key)}</text>'
        )
        x += w + 18
    out.append(f'    <text x="{x}" y="{foot_y - 2}" class="note">{escape(st.note)}</text>')
    out.append("  </g>")
    return "\n".join(out)


FLAG = "🇹🇼"


def _flag(x: float, y: float, w: float = 36) -> str:
    """手繪台灣旗（青天白日滿地紅）：紅底、左上藍色、白日。"""
    h = w * 2 / 3
    cx, cy = x + w / 4, y + h / 4
    return (
        f'<g role="img"><rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" fill="#d7263d"/>'
        f'<rect x="{x:.1f}" y="{y:.1f}" width="{w / 2:.1f}" height="{h / 2:.1f}" fill="#1d3f8f"/>'
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{w * 0.085:.1f}" fill="#fff"/>'
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{w * 0.14:.1f}" fill="none" stroke="#fff" stroke-width="{w * 0.03:.1f}" stroke-dasharray="{w * 0.04:.1f} {w * 0.04:.1f}"/></g>'
    )


def _gloss(g: str) -> str:
    if g.startswith("~"):  # 照原樣顯示（不加方括號）
        return g[1:]
    return g if "個字" in g else f"[{g}]"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="只檢查檔案是否最新")
    args = parser.parse_args()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    stale = []
    for scene, svg in [(sc, render(sc)) for sc in SCENES] + [(sc, render_steps(sc)) for sc in STEP_SCENES]:
        path = OUT_DIR / f"{scene.slug}.svg"
        if args.check:
            if not path.exists() or path.read_text(encoding="utf-8") != svg:
                stale.append(path.name)
        else:
            path.write_text(svg, encoding="utf-8")
    if stale:
        print("過期：" + "、".join(stale) + "（請重跑 scripts/build_guide_animations.py）", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
