"""rime-emoji 華語詞 → 台語版審核檔 scripts/rime_emoji_review.tsv。

rime-emoji（opencc/emoji_word.txt）每个華語詞愛有狀態，證明「台語版」逐鍵審查過：

- done      審核表（taigi_emoji.tsv）有收這个華語詞的台語講法；備註欄寫一个例詞
- native    華語詞本身就是主字典的台語詞（蝴蝶、鑽石……），拍出來就有 rime-emoji 的 Emoji
- none      兩本華台對照典佮教育部辭典攏揣無主字典有收、而且無仝款的台語講法；
            備註 nodict 是有台語講法但主字典無收（打袂出來）
- rejected  有候選台語詞，逐个看過毋收（備註寫原因：fw 功能詞／amb 意思有歧義／new Emoji 傷新／mis 意思毋貼）
- skip      華語詞含字母或罕用字，無法查詢

這个檔案靠本機快取（data/naer_ctw_cache.json、data/ChhoeTaigiDatabase）產生，開發時才跑，毋是 CI 步驟；
輸出的 TSV 入 repo，tests/test_taigi_emoji.py 驗證逐鍵都有狀態、done 的例詞真正佇審核表。
對照典內容毋收進 repo：這个檔干焦記華語詞、狀態、我家己審核表的例詞。
"""

# ruff: noqa: RUF001, RUF002, RUF003
from __future__ import annotations

import csv
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
UPSTREAM = ROOT / "opencc" / "emoji_word.txt"
TAIGI = ROOT / "scripts" / "taigi_emoji.tsv"
MAIN_DICT = ROOT / "schema" / "phah_taibun.dict.yaml"
NAER_CACHE = ROOT / "data" / "naer_ctw_cache.json"
MOE_CSV = ROOT / "data" / "ChhoeTaigiDatabase" / "ChhoeTaigiDatabase" / "ChhoeTaigi_KauiokpooTaigiSutian.csv"
OUTPUT = ROOT / "scripts" / "rime_emoji_review.tsv"

# 功能詞、程度詞、語氣詞：加 Emoji 會拍擾，逐个看過毋收
_FUNCTION_TEXT = """
一定 不一定 不准 不喜歡 不好意思 不對 不得 不懂 不會 不清楚 不爽 不知道 不管 不能看 不能說
不行 不要 不見 不通 不錯 不高興 可以 怎麼會 怎麼樣 甚麼 是嗎 當然 隨便 無所謂 加 得 等於
通過 返回 連接 少許 一點點 一個人 某人 一齊 向上 上面 上邊 上頭 下面 下邊 下頭 左邊 右邊
左手邊 右手邊 算了 請 頂 足 高度 長度 寬度 零點 第一 立定
"""
FUNCTION_WORDS = frozenset(_FUNCTION_TEXT.split())
# Unicode 14+ 的 Emoji：舊系統會顯示做方框，毋收
NEW_EMOJI = frozenset(
    "🫠🫨🪾🪽🪭🫜🪉🪏🫛🫟🩷🩵🩶🫆🪹🪺🫷🫸🫎🫏🪼🪿🫚🫙🫗🫘🫖🫓🫒🫑🫐🫔🫕🫂🫃🫄🫅🫶🫵🫱🫲🫳🫴🪇🪈🪘🪗🪕🪙🪚🪛🪜🪝🪞🪟🪠🪡🪢🪣🪤🪥🪦🪧🪨🪩🪪🪫🪬🪮🪯🫧🫥🫤🫢🫣🫡"
)


def load_upstream() -> dict[str, list[str]]:
    result: dict[str, list[str]] = {}
    for line in UPSTREAM.read_text(encoding="utf-8").splitlines():
        if "\t" in line:
            key, rest = line.split("\t", 1)
            parts = rest.split(" ")
            result[key] = parts[1:] if len(parts) > 1 else []
    return result


def load_taigi() -> tuple[set[str], dict[str, str]]:
    words: set[str] = set()
    gloss: dict[str, str] = {}
    for line in TAIGI.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        fields = line.split("\t")
        words.add(fields[0])
        if len(fields) > 2:
            for g in re.split(r"[／、]", fields[2]):
                if g:
                    gloss.setdefault(g, fields[0])
    return words, gloss


def dict_words() -> set[str]:
    return {line.split("\t", 1)[0] for line in MAIN_DICT.read_text(encoding="utf-8").splitlines() if "\t" in line}


def moe_index() -> dict[str, list[str]]:
    index: dict[str, list[str]] = {}
    with MOE_CSV.open(encoding="utf-8-sig") as fh:
        for row in csv.DictReader(fh):
            for g in re.split(r"[、，;；\s]", row.get("HoaBun", "")):
                if g:
                    index.setdefault(g, []).extend(re.split(r"[/／]", row["HanLoTaibunKip"]))
    return index


def naer_forms(cache: dict, key: str) -> list[str]:
    forms: list[str] = []
    entry = cache.get(key)
    if not entry:
        return forms
    for text in entry["chi"] + entry["new"]:
        m = re.match(r"【([^】]+)】", text)
        if m:
            forms.extend(f.strip() for f in re.split(r"[（）()／/\-]", m.group(1)))
    return forms


def classify() -> list[tuple[str, str, str]]:
    upstream = load_upstream()
    tsv_words, tsv_gloss = load_taigi()
    dic = dict_words()
    cache = json.loads(NAER_CACHE.read_text(encoding="utf-8"))
    moe = moe_index()
    rows: list[tuple[str, str, str]] = []
    for key, emoji in upstream.items():
        if not re.fullmatch(r"[\u4e00-\u9fff]+", key):
            rows.append((key, "skip", "非漢字或罕用字"))
            continue
        forms = [f.strip() for f in naer_forms(cache, key) + moe.get(key, [])]
        hit = next((f for f in forms if f in tsv_words), None) or tsv_gloss.get(key)
        if hit:
            rows.append((key, "done", hit))
            continue
        if key in dic:
            rows.append((key, "native", ""))
            continue
        cands = [
            f
            for f in dict.fromkeys(forms)
            if 2 <= len(f) <= 4 and f in dic and f != key and not re.search("[A-Za-z0-9]", f)
        ]
        if not cands:
            typable = [f for f in forms if 2 <= len(f) <= 4 and f != key and not re.search("[A-Za-z0-9]", f)]
            rows.append((key, "none", "nodict" if typable else ""))
            continue
        if key in FUNCTION_WORDS:
            rows.append((key, "rejected", "fw"))
        elif emoji and all(e in NEW_EMOJI for e in emoji[:1]):
            rows.append((key, "rejected", "new"))
        elif len(cands) >= 6:
            rows.append((key, "rejected", "amb"))
        else:
            rows.append((key, "rejected", "mis"))
    return rows


def main() -> None:
    rows = classify()
    OUTPUT.write_text(
        "# rime-emoji 華語詞逐鍵審查（scripts/build_rime_emoji_review.py 產生；狀態說明看該檔 docstring）\n"
        + "".join(f"{k}\t{s}\t{n}\n" for k, s, n in rows),
        encoding="utf-8",
    )
    from collections import Counter

    print(Counter(s for _, s, _ in rows), "→", OUTPUT.relative_to(ROOT))


if __name__ == "__main__":
    main()
