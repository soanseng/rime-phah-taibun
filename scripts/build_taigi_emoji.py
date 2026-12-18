"""台語詞 → emoji：scripts/taigi_emoji.tsv（手工審核）→ opencc/emoji_taigi.txt。

rime-emoji 的 emoji_word.txt 干焦識華語詞，台語詞（囡仔、厝、日頭、落雨……）攏無 emoji。
這个檔補台語詞，格式佮 emoji_word.txt 仝款（`詞<Tab>詞 emoji emoji`），由 emoji.json 一齊載入。

- 來源是人工翻譯，毋是華台對照表機器對：機器對會出現「不要→毋挃」這類錯配。
- 每个詞愛佇教育部《臺灣台語常用詞辭典》（ChhoeTaigi KauiokpooTaigiSutian）有詞目；
  辭典無收的，查國教院兩本華台對照典（只查證，內容毋收進 repo），備註寫「華台對照」；
  學科術語（顯微鏡、電球、羅經……）查教育部《學科術語臺灣台語對譯》（CC BY 3.0 TW），備註寫「學科術語」，
  有 data/stti_ttg 的時 build 會逐詞驗證有佇術語表；
  公視台語台《台語新詞辭庫》（CC BY 4.0，https://www.taigitv.org.tw/taigi-words）的詞，備註寫「台語台新詞」，
  有 data/taigitv_words.json 的時 build 會逐詞驗證有佇辭庫；
  佮主字典（引擎 candidate 的漢字）有收；無就失敗，免予 emoji 掛佇無人拍得出的字頂。
- rime-emoji 已經有的詞（西瓜、冰）略過，毋改伊的結果。

    uv run python scripts/build_taigi_emoji.py            # 寫檔
    uv run python scripts/build_taigi_emoji.py --check    # 確認檔案是最新、詞攏有收

有組合詞（備註「組合=」）的時，build 佮 --check 攏會先用真 librime 驗「整詞拍會出來、emoji 有綴著」，
驗袂過就毋寫檔、--check 嘛袂通過；引擎環境缺席算失敗（無旁路）。愛 g++、librime、librime-lua、librime-octagram。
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
STTI_ODS = ROOT / "data" / "stti_ttg" / "ttg_20241219.ods"
TAIGITV_JSON = ROOT / "data" / "taigitv_words.json"
MOE_CSV = ROOT / "data" / "ChhoeTaigiDatabase" / "ChhoeTaigiDatabase" / "ChhoeTaigi_KauiokpooTaigiSutian.csv"


# 組合詞的單字尾（科學＋家、咖啡＋店）：只准這幾个當單字部件，免得任何字串攏湊會成
SUFFIXES = {"家", "店", "場", "員", "師", "器"}


def read_source() -> list[tuple[str, list[str], bool, list[str]]]:
    """(詞, emoji, 免查教育部詞目)。備註欄寫「常用詞組」的是辭典無獨立詞目的常用組合（食飯、好食）；
    寫「華台對照」的是教育部辭典無收、但盧廣誠《華台對照詞典》佮《新編華台語對照典》（國教院公開查詢）有的詞；
    寫「學科術語」的是教育部辭典無收、但教育部《學科術語臺灣台語對譯》有的詞（build 另外驗）；
    寫「組合=甲+乙」的是辭典無獨立詞目、由兩个有收的部件組成的詞（咖啡店＝咖啡＋店），部件逐个驗；
    組合詞愛閣寫「拍=拍法」，tests/test_real_rime 用真引擎、用獨特記號替換 emoji，確認整个詞出現佇候選的時 emoji 有綴著
    （部件 emoji 無算，Emoji 干焦會比對單一 candidate 的全文）。"""
    rows: list[tuple[str, list[str], bool, list[str]]] = []
    seen: set[str] = set()
    for line in SOURCE.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        word, emoji, *rest = line.split("\t")
        note = "\t".join(rest[1:])
        parts = note.split("組合=", 1)[1].split("\t")[0].split("+") if "組合=" in note else []
        if parts and "拍=" not in note:
            raise SystemExit(f"組合詞愛寫「拍=拍法」（tests/test_real_rime 靠這驗證整詞 emoji 有出現）：{word}")
        if parts and "".join(parts) != word:
            raise SystemExit(f"組合部件接起來毋是這个詞：{word} ≠ {'+'.join(parts)}")
        if word in seen:
            raise SystemExit(f"重複的詞：{word}")
        seen.add(word)
        rows.append(
            (
                word,
                emoji.split(),
                any(flag in note for flag in ("常用詞組", "華台對照", "學科術語", "台語台新詞")),
                parts,
            )
        )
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


def flagged(label: str) -> list[str]:
    """備註寫 label 的詞（要佇對應的來源表揣會著）。"""
    words = []
    for line in SOURCE.read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#") and label in line.split("\t", 3)[-1]:
            words.append(line.split("\t", 1)[0])
    return words


def taigitv_words() -> set[str] | None:
    if not TAIGITV_JSON.exists():
        return None  # data/ 無進 repo；CI 無就跳過這層檢查
    import json

    rows = json.loads(TAIGITV_JSON.read_text(encoding="utf-8"))
    return {row["title"].strip() for key, row in rows.items() if key != "_pages"}


def stti_words() -> set[str] | None:
    if not STTI_ODS.exists():
        return None  # data/ 無進 repo；CI 無就跳過這層檢查
    from parse_stti import parse_stti_ods

    entries, _ = parse_stti_ods(STTI_ODS)
    return {entry.han for entry in entries}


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
    stti = stti_words()
    taigitv = taigitv_words()
    problems: list[str] = []
    if stti is not None:
        problems += [
            f"{w}：備註寫「學科術語」，但教育部學科術語對譯表無這个詞" for w in flagged("學科術語") if w not in stti
        ]
    if taigitv is not None:
        problems += [
            f"{w}：備註寫「台語台新詞」，但公視台語台新詞辭庫無這个詞"
            for w in flagged("台語台新詞")
            if w not in taigitv
        ]
    lines: list[str] = []
    for word, emoji, phrase, parts in read_source():
        if word in skip:
            problems.append(f"{word}：rime-emoji 已經有（審核表免重複，請刪掉這行）")
            continue
        if parts:
            # 組合詞：辭典無獨立詞目，但引擎會用兩个部件組句拍出來；部件愛攏有收
            for part in parts:
                if part not in have or (len(part) < 2 and part not in SUFFIXES):
                    problems.append(f"{word}：部件「{part}」主字典無收（或單字毋是准用的詞尾）")
            lines.append(f"{word}\t{word} {' '.join(emoji)}")
            continue
        if word not in have:
            problems.append(f"{word}：主字典無這个詞（引擎拍袂出來）")
        if moe is not None and not phrase and word not in moe:
            problems.append(f"{word}：教育部常用詞辭典無這个詞目")
        lines.append(f"{word}\t{word} {' '.join(emoji)}")
    return "\n".join(lines) + "\n", problems


def verify_engine(text: str) -> int:
    """寫檔進前，用真引擎驗組合詞（tests/test_real_rime.py::taigi_compound_words）。

    候選檔（text）經 TAIGI_EMOJI_FILE 交予測試，毋是先寫入 opencc/ 才驗。
    RIME_SMOKE_REQUIRED=1：引擎環境缺席算失敗，毋是 skip。
    """
    import os
    import subprocess
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        candidate = Path(tmp) / "emoji_taigi.txt"
        candidate.write_text(text, encoding="utf-8")
        env = {**os.environ, "RIME_SMOKE_REQUIRED": "1", "TAIGI_EMOJI_FILE": str(candidate)}
        cmd = [sys.executable, "-m", "pytest", "tests/test_real_rime.py", "-m", "real_rime"]
        cmd += ["-k", "taigi_compound_words", "-q", "-o", "addopts="]
        result = subprocess.run(cmd, cwd=ROOT, env=env, check=False)
    if result.returncode != 0:
        print(
            "組合詞真引擎驗證失敗，或環境無齊（需要 g++、librime、librime-lua、librime-octagram）；"
            "毋寫檔 / 毋算 --check 通過",
            file=sys.stderr,
        )
    return result.returncode


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    text, problems = build()
    for p in problems:
        print(p, file=sys.stderr)
    if problems:
        return 1
    if any(parts for _, _, _, parts in read_source()):
        # 有組合詞就一定愛用真引擎驗過（無旁路）；驗袂過就毋寫檔
        rc = verify_engine(text)
        if rc != 0:
            return rc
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
