"""台語詞 → emoji：scripts/taigi_emoji.tsv（手工審核）→ opencc/emoji_taigi.txt。

rime-emoji 的 emoji_word.txt 干焦識華語詞，台語詞（囡仔、厝、日頭、落雨……）攏無 emoji。
這个檔補台語詞，格式佮 emoji_word.txt 仝款（`詞<Tab>詞 emoji emoji`），由 emoji.json 一齊載入。

- 來源是人工翻譯，毋是華台對照表機器對：機器對會出現「不要→毋挃」這類錯配。
- 每个詞愛佇教育部《臺灣台語常用詞辭典》（ChhoeTaigi KauiokpooTaigiSutian）有詞目；
  辭典無收的，查國教院兩本華台對照典（只查證，內容毋收進 repo），備註寫「華台對照」；
  佮主字典（引擎 candidate 的漢字）有收；無就失敗，免予 emoji 掛佇無人拍得出的字頂。
- rime-emoji 已經有的詞（西瓜、冰）略過，毋改伊的結果。

    uv run python scripts/build_taigi_emoji.py            # 寫檔
    uv run python scripts/build_taigi_emoji.py --check    # 確認檔案是最新、詞攏有收
"""

# ruff: noqa: RUF001, RUF002, RUF003
from __future__ import annotations

import argparse
import csv
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "scripts" / "taigi_emoji.tsv"
UPSTREAM = ROOT / "opencc" / "emoji_word.txt"
OUTPUT = ROOT / "opencc" / "emoji_taigi.txt"
MAIN_DICT = ROOT / "schema" / "phah_taibun.dict.yaml"
MOE_CSV = ROOT / "data" / "ChhoeTaigiDatabase" / "ChhoeTaigiDatabase" / "ChhoeTaigi_KauiokpooTaigiSutian.csv"


def read_source() -> list[tuple[str, list[str], bool]]:
    """(詞, emoji, 免查教育部詞目)。備註欄寫「常用詞組」的是辭典無獨立詞目的常用組合（食飯、好食）；
    寫「華台對照」的是教育部辭典無收、但盧廣誠《華台對照詞典》佮《新編華台語對照典》（國教院公開查詢）有的詞。"""
    rows: list[tuple[str, list[str], bool]] = []
    seen: set[str] = set()
    for line in SOURCE.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        word, emoji, *rest = line.split("\t")
        note = rest[1] if len(rest) > 1 else ""
        if word in seen:
            raise SystemExit(f"重複的詞：{word}")
        seen.add(word)
        rows.append((word, emoji.split(), "常用詞組" in note or "華台對照" in note))
    return rows


def upstream_keys() -> set[str]:
    return {line.split("\t", 1)[0] for line in UPSTREAM.read_text(encoding="utf-8").splitlines() if "\t" in line}


def dict_words() -> set[str]:
    words: set[str] = set()
    in_body = False
    for line in MAIN_DICT.read_text(encoding="utf-8").splitlines():
        if line == "...":
            in_body = True
            continue
        if in_body and "\t" in line:
            words.add(line.split("\t", 1)[0])
    return words


def moe_words() -> set[str] | None:
    if not MOE_CSV.exists():
        return None  # data/ 無進 repo；CI 無就跳過這層檢查
    words: set[str] = set()
    with MOE_CSV.open(encoding="utf-8-sig") as fh:
        for row in csv.DictReader(fh):
            for col in ("HanLoTaibunKip", "KipDictHanjiTaibunOthers"):
                for part in re.split(r"[、/／]", row.get(col, "")):
                    if part.strip():
                        words.add(part.strip())
    return words


def build() -> tuple[str, list[str]]:
    skip = upstream_keys()
    have = dict_words()
    moe = moe_words()
    problems: list[str] = []
    lines: list[str] = []
    for word, emoji, phrase in read_source():
        if word in skip:
            continue
        if word not in have:
            problems.append(f"{word}：主字典無這个詞（引擎拍袂出來）")
        if moe is not None and not phrase and word not in moe:
            problems.append(f"{word}：教育部常用詞辭典無這个詞目")
        lines.append(f"{word}\t{word} {' '.join(emoji)}")
    return "\n".join(lines) + "\n", problems


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    text, problems = build()
    for p in problems:
        print(p, file=sys.stderr)
    if problems:
        return 1
    if args.check:
        if not OUTPUT.exists() or OUTPUT.read_text(encoding="utf-8") != text:
            print("opencc/emoji_taigi.txt 過期，請重跑 scripts/build_taigi_emoji.py", file=sys.stderr)
            return 1
        return 0
    OUTPUT.write_text(text, encoding="utf-8")
    print(f"{OUTPUT.name}: {text.count(chr(10))} 詞")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
