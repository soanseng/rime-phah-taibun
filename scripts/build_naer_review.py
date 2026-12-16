# ruff: noqa: RUF001, RUF002
"""國教院 TAT_MOE 詞條審核表：字典欠的讀音佮新詞。

The NAER corpus records how sentences are actually read, so it shows
readings the dictionary lacks for words it has (就是 tio̍h-sī, 你 lír) and
words it lacks entirely (雙語, 想袂到). Both kinds need a decision before
they reach the dictionary, so this script keeps a review table:

    scripts/naer_lexicon_review.tsv
    漢字<TAB>讀音(numeric TL, space)<TAB>類型(讀音|新詞)<TAB>次數<TAB>決定<TAB>依據

`candidates` adds unseen candidates (count >= MIN_COUNT, no light tone) as
`pending` and refreshes counts; decided rows are never touched. `entries`
writes the `apply` rows as dictionary source rows for build_all Step 3d.
Light-tone readings are left to the light-tone pipeline.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

MIN_COUNT = 3
ENTRY_WEIGHT = 600
DECISIONS = ("apply", "deny", "pending")
HEADER = """# 國教院 TAT_MOE 詞條審核表 — scripts/build_naer_review.py 產生候選，決定由人審。
# 欄位：漢字<TAB>讀音<TAB>類型<TAB>次數<TAB>決定<TAB>依據
#   類型 讀音：字典有這个詞、無這个讀音（講法／腔口）；新詞：字典無這个詞
#   決定 apply：build_all Step 3d 加入主字典（權重 600）；deny：毋加；pending：未審
#   依據「AI 建議 …」是模型先分的參考，決定猶原 pending；人審了後改決定佮依據
#   apply 列攏愛有辭典佐證（教典、台華線頂、iTaigi、台日大辭典有收仝款漢字＋讀音），依據欄寫出處
# 次數 = 國教院整理文字檔（held-out 基準句以外）的出現次數。
"""

_CJK = re.compile(r"^[\u3400-\u9fff\U00020000-\U0003ffff]+$")


def _norm(text: str) -> str:
    return text.replace("臺", "台")


def load_review(path: Path) -> dict[tuple[str, str], list[str]]:
    rows: dict[tuple[str, str], list[str]] = {}
    if not path.exists():
        return rows
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        cols = line.split("\t")
        if len(cols) == 6 and cols[4] in DECISIONS:
            rows[(cols[0], cols[1])] = cols
    return rows


def write_review(path: Path, rows: dict[tuple[str, str], list[str]]) -> None:
    ordered = sorted(rows.values(), key=lambda c: (c[2], -int(c[3]), c[0], c[1]))
    path.write_text(HEADER + "".join("\t".join(c) + "\n" for c in ordered), encoding="utf-8")


def find_candidates(
    identity: list[tuple[str, str, int]],
    dict_rows: list[tuple[str, str, int]],
) -> list[tuple[str, str, str, int]]:
    """(漢字, 讀音, 類型, 次數) for readings and words the dictionary lacks."""
    readings: dict[str, set[str]] = {}
    for text, code, _w in dict_rows:
        readings.setdefault(_norm(text), set()).add(" ".join(code.split()))
    found = []
    for han, tl, count in identity:
        if count < MIN_COUNT or "--" in tl or not _CJK.match(han):
            continue
        code = tl.replace("-", " ")
        known = readings.get(_norm(han))
        if known is None:
            if len(han) >= 2:
                found.append((han, code, "新詞", count))
        elif code not in known:
            found.append((han, code, "讀音", count))
    return found


def merge_candidates(
    review: dict[tuple[str, str], list[str]],
    candidates: list[tuple[str, str, str, int]],
) -> int:
    """Add new candidates as pending, refresh counts; return how many were added."""
    added = 0
    for han, code, kind, count in candidates:
        row = review.get((han, code))
        if row is None:
            review[(han, code)] = [han, code, kind, str(count), "pending", ""]
            added += 1
        else:
            row[3] = str(count)
    return added


def entries(review: dict[tuple[str, str], list[str]]) -> list[str]:
    """Step 3d source rows (source<TAB>漢字<TAB>讀音<TAB>權重) for `apply` decisions."""
    return [f"naer\t{c[0]}\t{c[1]}\t{ENTRY_WEIGHT}" for c in review.values() if c[4] == "apply"]


def _load_identity(path: Path) -> list[tuple[str, str, int]]:
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        cols = line.split("\t")
        if len(cols) == 3 and cols[2].isdigit():
            rows.append((cols[0], cols[1], int(cols[2])))
    return rows


def main(argv: list[str] | None = None) -> None:
    try:
        from scripts.build_homograph_hints import load_dict_rows
    except ModuleNotFoundError:
        from build_homograph_hints import load_dict_rows

    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    cand = sub.add_parser("candidates", help="add new candidates to the review table")
    cand.add_argument("--identity", type=Path, required=True, help="data/naer_identity.tsv")
    cand.add_argument("--dict", type=Path, required=True)
    cand.add_argument("--review", type=Path, required=True)
    ent = sub.add_parser("entries", help="write apply rows as Step 3d dictionary source")
    ent.add_argument("--review", type=Path, required=True)
    ent.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)

    review = load_review(args.review)
    if args.cmd == "candidates":
        added = merge_candidates(review, find_candidates(_load_identity(args.identity), load_dict_rows(args.dict)))
        write_review(args.review, review)
        print(f"NAER review: +{added} candidates, {len(review)} rows -> {args.review}", file=sys.stderr)
    else:
        lines = entries(review)
        args.output.write_text("".join(line + "\n" for line in lines), encoding="utf-8")
        print(f"NAER review: {len(lines)} apply rows -> {args.output}", file=sys.stderr)


if __name__ == "__main__":
    main()
