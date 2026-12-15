"""Extract per-identity (hanzi word, TL reading) counts from NAER example sentences.

The NAER (國家教育研究院) corpus is a workbook of sentence pairs:
漢字句 + 臺羅句, one row per sentence, no word-level alignment. The TL side
is word-segmented (space between words, hyphen between syllables of a word),
so walking the hanzi characters against the TL syllable stream yields
(hanzi word, numeric TL) pairs. Those are word identities: they separate
作 tsoh4 from 作 tsok4, which TL-only frequency tables cannot.

Outputs:
  identity TSV  han<TAB>tl<TAB>count               (--identity-output; homograph hint examples)
  TL word TSV   tl<TAB>count                       (--freq-output; corpus weight boost, no light tone)
  bigram TSV    han1<TAB>tl1<TAB>han2<TAB>tl2<TAB>count (--bigram-output; attested phrases)

Source: 教育部閩南語語音語料庫建置計畫 (PI: 廖元甫), 國教院整理文字檔.
Cite: Liao, Y.-F. (2022). TAT_MOE Corpus [2022]. Ministry of Education.
(https://tggl.naer.edu.tw). Paper: Taiwanese Across Taiwan Corpus And Its Applications.

Sentences whose syllable counts do not line up are dropped whole.
"""

import argparse
import hashlib
import re
import sys
import unicodedata
import zipfile
from collections import Counter
from collections.abc import Iterator
from itertools import pairwise
from pathlib import Path
from xml.etree import ElementTree as ET

try:
    from scripts.convert_chhoetaigi import normalize_implicit_tone, unicode_tones_to_numeric
except ModuleNotFoundError:
    from convert_chhoetaigi import normalize_implicit_tone, unicode_tones_to_numeric

_CJK = re.compile(r"[\u3400-\u9fff\U00020000-\U0003ffff]")
_SYLLABLE_SPLIT = re.compile(r"-+")
HOLDOUT_MOD = 10


def is_holdout(naer_id: str) -> bool:
    """~1/HOLDOUT_MOD of sentences, by ID hash, reserved for the typing benchmark.

    They never reach the statistics, so scripts/naer_typing_bench.py measures
    typing on sentences the dictionary weights have not seen.
    """
    return int(hashlib.sha1(naer_id.encode()).hexdigest(), 16) % HOLDOUT_MOD == 0


_NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def _word_char(ch: str) -> bool:
    return ch.isalnum() or ch in "-\u207f" or bool(unicodedata.combining(ch))


def _tl_tokens(tl_line: str) -> tuple[list[str], set[int]]:
    """TL words (numeric tones, light-tone `--` kept) and punctuation breaks.

    Punctuation is dropped from the words; ``breaks`` holds every index i
    with punctuation between word i and word i + 1 (words on two sides of a comma are not a pair).
    """
    tokens: list[str] = []
    breaks: set[int] = set()
    for raw in tl_line.split():
        decomposed = unicodedata.normalize("NFD", raw)
        word = unicodedata.normalize("NFC", "".join(ch for ch in decomposed if _word_char(ch))).strip("-")
        if not word:
            if tokens:
                breaks.add(len(tokens) - 1)
            continue
        if tokens and not _word_char(decomposed[0]):
            breaks.add(len(tokens) - 1)
        tokens.append(normalize_implicit_tone(unicode_tones_to_numeric(word)))
        if not _word_char(decomposed[-1]):
            breaks.add(len(tokens) - 1)
    return tokens, breaks


def _han_units(han_line: str) -> list[str | None] | None:
    """One unit per syllable: the hanzi, or None for a romanized syllable."""
    units: list[str | None] = []
    run = ""

    def flush() -> None:
        nonlocal run
        if run:
            units.extend([None] * len([p for p in _SYLLABLE_SPLIT.split(run) if p]))
            run = ""

    for ch in han_line:
        if _CJK.match(ch):
            flush()
            units.append(ch)
        elif ch.isdigit():
            return None
        elif ch.isalpha() or (ch == "-" and run):
            run += ch
        else:
            flush()
    flush()
    return units


def align_sentence(han_line: str, tl_line: str) -> list[tuple[str, str]] | None:
    """Pair hanzi words with TL words; None when syllable counts disagree.

    Words containing a romanized (non-hanzi) syllable consume their syllables
    but yield no pair.
    """
    words = _aligned_words(han_line, tl_line)
    return None if words is None else [(han, tl) for han, tl, _ in words]


def _aligned_words(han_line: str, tl_line: str) -> list[tuple[str, str, int]] | None:
    """(hanzi word, TL, phrase position) for words made only of hanzi.

    Positions are consecutive within a punctuation-free stretch and jump by
    2 across punctuation, so position adjacency means real adjacency.
    """
    units = _han_units(han_line)
    tokens, breaks = _tl_tokens(tl_line)
    if units is None or not tokens:
        return None
    counts = [len([s for s in _SYLLABLE_SPLIT.split(t) if s]) for t in tokens]
    if sum(counts) != len(units):
        return None
    words = []
    pos = 0
    slot = 0
    for index, (token, n) in enumerate(zip(tokens, counts, strict=True)):
        chunk = units[pos : pos + n]
        pos += n
        if all(c is not None for c in chunk):
            words.append(("".join(chunk), token, slot))
        slot += 2 if index in breaks else 1
    return words


def read_xlsx_rows(path: Path) -> Iterator[tuple[str, ...]]:
    """Yield the first worksheet's rows as string tuples (stdlib only)."""
    with zipfile.ZipFile(path) as z:
        shared: list[str] = []
        if "xl/sharedStrings.xml" in z.namelist():
            root = ET.fromstring(z.read("xl/sharedStrings.xml"))
            for si in root.findall("m:si", _NS) or root.findall("si"):
                shared.append("".join(t.text or "" for t in si.iter() if t.tag.endswith("}t") or t.tag == "t"))
        with z.open("xl/worksheets/sheet1.xml") as sheet:
            for _event, row in ET.iterparse(sheet, events=("end",)):
                if not row.tag.endswith("row"):
                    continue
                values = []
                for c in row:
                    v = next((e for e in c if e.tag.endswith("v")), None)
                    inline = next((e for e in c if e.tag.endswith("is")), None)
                    if c.get("t") == "s" and v is not None:
                        values.append(shared[int(v.text)])
                    elif inline is not None:
                        values.append("".join(t.text or "" for t in inline.iter() if t.tag.endswith("t")))
                    else:
                        values.append(v.text if v is not None and v.text else "")
                yield tuple(values)
                row.clear()


def extract(rows) -> tuple[Counter, Counter, Counter, int, int]:
    """Count identities, TL words and adjacent identity pairs over data rows.

    The header row (first) is skipped. Adjacent pairs feed the phrase miner
    as attested word identities (予 hoo7 + 我 gua2 → 予我), the same format
    as extract_identity_freq --bigram-output; a romanized chunk between two
    words breaks adjacency. Only single-syllable pairs count: longer ones
    turn sentence fragments into dictionary words (的 + 重要性 → 的重要性,
    which full-roman output would then hyphenate as one word).

    Returns (identity, TL words, bigrams, aligned sentences, total sentences).
    """
    identity: Counter = Counter()
    words: Counter = Counter()
    bigrams: Counter = Counter()
    used = total = 0
    for i, row in enumerate(rows):
        if i == 0 or len(row) < 3 or is_holdout(row[0]):
            continue
        total += 1
        aligned = _aligned_words(row[1], row[2])
        if aligned is None:
            continue
        used += 1
        for han, tl, _ in aligned:
            identity[(han, tl)] += 1
            # Light-tone words stay out of the TL table: its `--` tokens feed
            # build_lighttone_entries, and NAER marks a light 的 after most
            # modifiers (造成--的, 平安--的) — mined as words, 造成--的 broke
            # whole-sentence composition of 這主要是酒精造成的 (real librime).
            if "--" not in tl:
                words[tl] += 1
        for (h1, t1, i1), (h2, t2, i2) in pairwise(aligned):
            if i2 == i1 + 1 and "-" not in t1 + t2:
                bigrams[((h1, t1), (h2, t2))] += 1
    return identity, words, bigrams, used, total


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="NAER workbook (.xlsx)")
    parser.add_argument("--identity-output", type=Path, required=True)
    parser.add_argument("--freq-output", type=Path, required=True)
    parser.add_argument("--bigram-output", type=Path, required=True, help="han1\\ttl1\\than2\\ttl2\\tcount")
    args = parser.parse_args(argv)

    identity, words, bigrams, used, total = extract(read_xlsx_rows(args.input))
    with open(args.identity_output, "w", encoding="utf-8", newline="\n") as f:
        for (han, tl), n in sorted(identity.items(), key=lambda kv: (-kv[1], kv[0])):
            f.write(f"{han}\t{tl}\t{n}\n")
    with open(args.freq_output, "w", encoding="utf-8", newline="\n") as f:
        for tl, n in sorted(words.items(), key=lambda kv: (-kv[1], kv[0])):
            f.write(f"{tl}\t{n}\n")
    with open(args.bigram_output, "w", encoding="utf-8", newline="\n") as f:
        for ((h1, t1), (h2, t2)), n in sorted(bigrams.items(), key=lambda kv: (-kv[1], kv[0])):
            f.write(f"{h1}\t{t1}\t{h2}\t{t2}\t{n}\n")
    print(
        f"NAER: {used}/{total} sentences aligned, {len(identity)} identities, {len(words)} TL words",
        file=sys.stderr,
    )


if __name__ == "__main__":
    main()
