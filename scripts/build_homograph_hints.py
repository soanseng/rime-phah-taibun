"""Build homograph_hints.txt: 同字異音提示 (作 tsoh / tsok).

A hanzi with two or more single-syllable readings in the dictionary is a
homograph. The candidate window already shows each reading, but not what
separates them. This script emits, per (hanzi, reading), a short hint:
the 文/白 tag from the 教典 (when it has one) and two example words whose
syllable at that position carries that reading, picked by corpus usage
(iCorpus / 國教院 TAT_MOE identity counts) before dictionary weight.

Output TSV (read by lua/phah_taibun_data.lua), readings of one hanzi
strongest first:
    hanzi<TAB>reading(numeric TL)<TAB>文/白 or empty<TAB>examples (、-joined)
"""

import argparse
import csv
import re
import sys
from collections import defaultdict
from pathlib import Path

try:
    from scripts.convert_chhoetaigi import normalize_implicit_tone
except ModuleNotFoundError:
    from convert_chhoetaigi import normalize_implicit_tone

EXAMPLES_PER_READING = 2
MIN_READING_WEIGHT = 1000

_CJK_RE = re.compile(r"^[\u3400-\u9fff\U00020000-\U0003ffff]$")
_TAG_RE = re.compile(r"^([a-z]+\d?)\(([文白])\)$")


def _is_han(text: str) -> bool:
    return bool(_CJK_RE.match(text))


def load_dict_rows(dict_path: Path) -> list[tuple[str, str, int]]:
    """Read (text, code, weight) rows after the YAML header's `...` line."""
    rows = []
    in_body = False
    with open(dict_path, encoding="utf-8") as f:
        for line in f:
            if not in_body:
                in_body = line.startswith("...")
                continue
            parts = line.rstrip("\n").split("\t")
            if len(parts) >= 3 and parts[2].isdigit():
                rows.append((parts[0], parts[1], int(parts[2])))
    return rows


def load_kipsutian_tags(csv_path: Path) -> dict[tuple[str, str], str]:
    """(hanzi, numeric reading) -> 文/白 for single-char 教典 rows."""
    tags: dict[tuple[str, str], str] = {}
    with open(csv_path, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            han = row.get("HanLoTaibunKip", "")
            match = _TAG_RE.match(row.get("KipInput", "").strip())
            if not match or not _is_han(han):
                continue
            reading = normalize_implicit_tone(match.group(1))
            tags.setdefault((han, reading), match.group(2))
    return tags


def load_identity_counts(paths: list[Path]) -> dict[tuple[str, str], int]:
    """(hanzi word, space-separated numeric TL) -> corpus count, summed over files."""
    counts: dict[tuple[str, str], int] = defaultdict(int)
    for path in paths:
        with open(path, encoding="utf-8") as f:
            for line in f:
                parts = line.rstrip("\n").split("\t")
                if len(parts) >= 3 and parts[2].isdigit() and "--" not in parts[1]:
                    counts[(parts[0], parts[1].replace("-", " "))] += int(parts[2])
    return counts


def build_hints(
    rows: list[tuple[str, str, int]],
    tags: dict[tuple[str, str], str],
    corpus: dict[tuple[str, str], int] | None = None,
) -> list[tuple[str, str, str, str]]:
    """Return (hanzi, reading, 文白 tag, examples) for every homograph reading.

    A reading counts when its single-char dictionary weight reaches
    MIN_READING_WEIGHT (rare readings like 重 thiann7 are noise). Rows are
    grouped by hanzi, readings strongest first, so the Lua side can list the
    other readings in that order. Examples are two-char words whose syllable
    at the hanzi's position carries the reading, ordered by corpus count
    (real usage), then dictionary weight.
    """
    corpus = corpus or {}
    weights: dict[str, dict[str, int]] = defaultdict(dict)
    for text, code, weight in rows:
        if _is_han(text) and " " not in code and "-" not in code and weight >= MIN_READING_WEIGHT:
            weights[text][code] = max(weight, weights[text].get(code, 0))
    homographs = {c: w for c, w in weights.items() if len(w) >= 2}

    examples: dict[tuple[str, str], dict[str, tuple[int, int]]] = defaultdict(dict)
    for text, code, weight in rows:
        syllables = code.split(" ")
        if len(text) != 2 or len(syllables) != 2 or "-" in code or not all(_is_han(c) for c in text):
            continue
        rank = (corpus.get((text, code), 0), weight)
        for char, syllable in zip(text, syllables, strict=True):
            if syllable in homographs.get(char, ()):
                slot = examples[(char, syllable)]
                slot[text] = max(rank, slot.get(text, (0, 0)))

    hints = []
    for char in sorted(homographs):
        readings = homographs[char]
        for code in sorted(readings, key=lambda c: (-readings[c], c)):
            slot = examples.get((char, code), {})
            words = sorted(slot, key=lambda w: (-slot[w][0], -slot[w][1], w))[:EXAMPLES_PER_READING]
            hints.append((char, code, tags.get((char, code), ""), "、".join(words)))
    return hints


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dict", type=Path, required=True, help="phah_taibun.dict.yaml")
    parser.add_argument("--output", type=Path, required=True, help="homograph_hints.txt")
    parser.add_argument(
        "--wenbai-csv", type=Path, help="ChhoeTaigi_KauiokpooTaigiSutian.csv (教典 文/白 tags in KipInput)"
    )
    parser.add_argument(
        "--identity-freq", type=Path, nargs="*", default=[], help="identity TSVs (han, tl, count) ranking examples"
    )
    args = parser.parse_args(argv)

    tags = {}
    if args.wenbai_csv and args.wenbai_csv.exists():
        tags = load_kipsutian_tags(args.wenbai_csv)
    corpus = load_identity_counts([p for p in args.identity_freq if p.exists()])
    hints = build_hints(load_dict_rows(args.dict), tags, corpus)
    with open(args.output, "w", encoding="utf-8", newline="\n") as f:
        for row in hints:
            f.write("\t".join(row) + "\n")
    print(f"homograph hints: {len(hints)} readings -> {args.output}", file=sys.stderr)


if __name__ == "__main__":
    main()
