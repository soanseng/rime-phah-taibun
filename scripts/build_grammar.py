"""Octagram 搭配表 (Rime grammar, phah_taibun.gram) from aligned Taiwanese corpora.

librime-octagram scores sentence composition with collocations: when the
engine joins `word` after some text, it looks up "last 1-3 chars of the text
+ first chars of the word" (≤ 4 chars) and adds ln(count) on a hit. This
script builds that table from every corpus that pairs Han text with a
word-segmented romanization:

  1. read (Han, romanization) sentence pairs per source;
  2. align words by syllable count (romanized words in 漢羅 text break the run);
  3. respell each word to the dictionary's own text for that reading — the
     grammar sees dictionary texts, so 個/个-style variants must match;
  4. count keys across every word boundary (plus `word$` sentence ends);
  5. write the .gram file (Rime::Grammar/1.0 + darts-clone double array),
     byte-identical to lotem/librime-octagram tools/build_grammar.

NAER held-out sentences (typing benchmark) never enter the counts. NC
sources (台日大辭典, 甘字典) are not read: the .gram ships everywhere.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
import struct
import sys
import unicodedata
from collections import Counter
from collections.abc import Iterable, Iterator
from pathlib import Path

import dartsclone

try:
    from scripts.build_listen_data import parse_numbered, split_han_tl
    from scripts.extract_naer_freq import _aligned_words, is_holdout, read_xlsx_rows
    from scripts.tl_poj_convert import poj_diacritics_to_tone_numbers, poj_to_tl
except ModuleNotFoundError:
    from build_listen_data import parse_numbered, split_han_tl
    from extract_naer_freq import _aligned_words, is_holdout, read_xlsx_rows
    from tl_poj_convert import poj_diacritics_to_tone_numbers, poj_to_tl

MAX_KEY_CHARS = 4  # librime-octagram collocation_max_length default
CONTEXT_CHARS = MAX_KEY_CHARS - 1
GRAMMAR_FORMAT = b"Rime::Grammar/1.0"
VALUE_SCALE = 10000  # GramDb::kValueScale
_CJK = re.compile(r"^[\u3400-\u9fff\U00020000-\U0003ffff]+$")
_NUMBERING = re.compile(r"^\s*\d+\s*[.、]\s*")
_POJ_HINT = re.compile(r"(?:chh|ch[aeiou]|oa|oe|ou|ek\b|eng\b|ⁿ|o͘|\dN\b|N\d)", re.IGNORECASE)
_LATIN_TONE = re.compile(r"([A-Za-z])\d")
_GLUED_PUNCT = re.compile(r"([,.;:!?])(?=[^\W\d])")  # "su,toa3" → "su, toa3"
_TOKEN_EDGE = re.compile(r"^([^\w\u0300-\u036f\u207f\u0358-]*)(.*?)([^\w\u0300-\u036f\u207f\u0358-]*)$")


# ---------------------------------------------------------------- .gram file


def encode_key(text: str) -> bytes:
    """librime-octagram grammar::encode — CJK U+4000-U+9FFF in 2 bytes."""
    out = bytearray()
    for ch in text:
        u = ord(ch)
        if u < 0x80:
            out.append(u if u else 0xE0)
        elif 0x4000 <= u < 0xA000:
            if u & 0xFF == 0:
                out += bytes((0xE1, (u >> 8) + 0x40))
            else:
                out += bytes(((u >> 8) + 0x40, u & 0xFF))
        else:
            bits = 32
            while bits > 0 and u & 0xFE000000 == 0:
                bits -= 7
                u = (u << 7) & 0xFFFFFFFF
            count = (bits + 6) // 7
            out.append(0xE0 | count)
            for _ in range(count):
                out.append(((u >> 25) & 0x7F) | 0x80)
                u = (u << 7) & 0xFFFFFFFF
    return bytes(out)


def gram_image(counts: dict[str, float]) -> bytes:
    """Rime::Grammar/1.0 file bytes: 44-byte metadata + double-array image."""
    data = sorted((encode_key(key), value) for key, value in counts.items())
    trie = dartsclone.DoubleArray()
    trie.build([key for key, _ in data], values=[max(0, int(math.log(value) * VALUE_SCALE)) for _, value in data])
    # Metadata: format[32], db_checksum, double_array_size, OffsetPtr (relative
    # to its own field at byte 40; the array starts right after, at 44).
    header = GRAMMAR_FORMAT.ljust(32, b"\0") + struct.pack("<IIi", 0, trie.size(), 4)
    return header + bytes(trie.array())


def portable_keys(counts: dict[str, float]) -> dict[str, float]:
    """Keys made only of ASCII and U+4000-U+9FFF.

    librime-octagram before c030e30 (2026-07) dropped the low bits when
    encoding any other code point, and Debian/Ubuntu, Weasel and Squirrel
    still ship that encoder: such a key would miss on one runtime and collide
    with unrelated keys on the other. Only these two ranges encode the same
    in every version.
    """
    return {key: n for key, n in counts.items() if all(ord(ch) < 0x80 or 0x4000 <= ord(ch) < 0xA000 for ch in key)}


# ------------------------------------------------------------------ counting


class Glued(str):
    """A piece that belongs to the same corpus word as the piece before it.

    A hyphenated corpus word the dictionary lacks as a whole is split into its
    syllable characters (Respeller.pieces); the marker keeps those characters
    from looking like separate words. It is a plain str everywhere else.
    """

    __slots__ = ()


class BoundaryCounts:
    """Per multi-syllable dictionary text: times the corpus writes it as ONE
    word (hyphen-joined) vs across a word boundary (space-separated words).

    A corpus word boundary is a place a human annotator wrote a space, so 我欲
    (我 beh) counts `split` and 電影 (tian-iann) counts `joined`. Only texts in
    `words` are tracked, and only concatenations of up to MAX_SPAN corpus words.
    """

    MAX_SPAN = 4
    MAX_CHARS = 8

    def __init__(self, words: set[str]):
        self.words = words
        self.joined: Counter = Counter()
        self.split: Counter = Counter()

    def add(self, run: list[str]) -> None:
        groups: list[str] = []
        for piece in run:
            if groups and isinstance(piece, Glued):
                groups[-1] += piece
            else:
                groups.append(str(piece))
        for i, word in enumerate(groups):
            if len(word) >= 2 and word in self.words:
                self.joined[word] += 1
            text = word
            for nxt in groups[i + 1 : i + self.MAX_SPAN]:
                text += nxt
                if len(text) > self.MAX_CHARS:
                    break
                if text in self.words:
                    self.split[text] += 1

    def write(self, path: Path) -> None:
        names = sorted(set(self.joined) | set(self.split))
        path.write_text(
            "".join(f"{w}\t{self.joined[w]}\t{self.split[w]}\n" for w in names),
            encoding="utf-8",
        )


def grammar_keys(runs: Iterable[list[str]]) -> Counter:
    """Collocation keys at every word boundary, plus `word$` at run ends.

    A run is a punctuation-free sequence of Han words. At each boundary the
    key is (last c chars of the text so far) + (first m chars of the next
    word) for c in 1..3, c + m ≤ 4 — exactly what Octagram::Query looks up.
    """
    keys: Counter = Counter()
    for run in runs:
        text = ""
        for word in run:
            if text:
                for c in range(1, min(CONTEXT_CHARS, len(text)) + 1):
                    context = text[-c:]
                    for m in range(1, min(len(word), MAX_KEY_CHARS - c) + 1):
                        keys[context + word[:m]] += 1
            text += word
        if run and len(run[-1]) < MAX_KEY_CHARS:
            keys[run[-1] + "$"] += 1
    return keys


# ------------------------------------------------------------- respelling


class Respeller:
    """Map a corpus (Han, TL) word to dictionary texts for that reading.

    The engine only ever queries the grammar with dictionary texts, so a key
    built from anything else is dead weight — or worse, a misaligned pair
    (張 read tiong1) turning into a collocation that outranks the right word.
    """

    def __init__(self, dict_pairs: set[tuple[str, str]], ortho: dict[tuple[str, str], str]):
        self.dict_pairs = dict_pairs
        self.ortho = ortho
        self.char_map = _char_map(ortho)

    @classmethod
    def from_files(cls, dict_path: Path, ortho_path: Path | None) -> Respeller:
        pairs: set[tuple[str, str]] = set()
        with open(dict_path, encoding="utf-8") as f:
            body = False
            for line in f:
                if not body:
                    body = line.startswith("...")
                    continue
                parts = line.rstrip("\n").split("\t")
                if len(parts) >= 2 and parts[0] and not parts[0].startswith("#"):
                    pairs.add((parts[0], " ".join(parts[1].split())))
        ortho: dict[tuple[str, str], str] = {}
        if ortho_path is not None and ortho_path.exists():
            with open(ortho_path, encoding="utf-8") as f:
                for line in f:
                    parts = line.rstrip("\n").split("\t")
                    if len(parts) >= 3:
                        ortho[(parts[0], " ".join(parts[1].split()))] = parts[2]
        return cls(pairs, ortho)

    def pieces(self, han: str, tl: str) -> list[str] | None:
        """The word as one dictionary text, else its syllables; None if neither exists."""
        key = " ".join(tl.replace("-", " ").split())
        whole = self._text(han, key)
        if whole is not None:
            return [whole]
        syllables = key.split()
        if len(syllables) < 2 or len(syllables) != len(han):
            return None
        chars = [self._text(ch, syl) for ch, syl in zip(han, syllables, strict=True)]
        if None in chars:
            return None
        return [chars[0], *map(Glued, chars[1:])]

    def _text(self, han: str, key: str) -> str | None:
        # Recommended spelling first: the dictionary keeps old spellings as
        # lower candidates, and their counts belong to the recommended one.
        candidates = [self.ortho.get((han, key))]
        syllables = key.split()
        if len(syllables) == len(han):
            candidates.append("".join(self.char_map.get(pair, pair[0]) for pair in zip(han, syllables, strict=True)))
        candidates.append(han)
        return next((text for text in candidates if text and (text, key) in self.dict_pairs), None)


def _char_map(ortho: dict[tuple[str, str], str]) -> dict[tuple[str, str], str]:
    """(old char, syllable) → new char from word pairs differing in one char."""
    seen: dict[tuple[str, str], str] = {}
    conflicts: set[tuple[str, str]] = set()
    for (old, key), new in ortho.items():
        syllables = key.split()
        if not (len(old) == len(new) == len(syllables)):
            continue
        diff = [i for i in range(len(old)) if old[i] != new[i]]
        if len(diff) != 1:
            continue
        slot = (old[diff[0]], syllables[diff[0]])
        if seen.setdefault(slot, new[diff[0]]) != new[diff[0]]:
            conflicts.add(slot)
    return {slot: char for slot, char in seen.items() if slot not in conflicts}


# --------------------------------------------------------------- alignment


def poj_line_to_tl(line: str) -> str:
    """POJ (diacritic or numeric) → numeric TL, token by token, punctuation kept."""
    out = []
    for token in _GLUED_PUNCT.sub(r"\1 ", line).split():
        match = _TOKEN_EDGE.match(unicodedata.normalize("NFC", token))
        lead, core, tail = match.groups() if match else ("", token, "")
        if core:
            core = poj_to_tl(poj_diacritics_to_tone_numbers(core))
        out.append(lead + core + tail)
    return " ".join(out)


def aligned_runs(han: str, roman: str, respell: Respeller) -> list[list[str]] | None:
    """Han words (dictionary spelling) in punctuation-free runs; None if unaligned."""
    han = _LATIN_TONE.sub(r"\1", _NUMBERING.sub("", han))  # 漢羅 "toa3 ti7" → "toa ti"
    roman = _NUMBERING.sub("", roman)
    words = _aligned_words(han, roman)
    if not words:
        return None
    runs: list[list[str]] = [[]]
    last = None
    for text, tl, slot in words:
        pieces = respell.pieces(text, tl.replace("--", "-"))
        if pieces is None or (last is not None and slot != last + 1):
            runs.append([])
        if pieces is None:
            last = None
            continue
        runs[-1].extend(pieces)
        last = slot
    return [run for run in runs if run]


# ------------------------------------------------------------------ sources


def icorpus_runs(data: Path, respell: Respeller) -> Iterator[list[str]]:
    """iCorpus: Han and TL files are line- and token-aligned (CC BY 4.0)."""
    base = data / "icorpus_ka1_han3-ji7" / "語料"
    with (
        open(base / "自動標人工改漢字.txt", encoding="utf-8") as hf,
        open(base / "自動標人工改音標.txt", encoding="utf-8") as tf,
    ):
        for han_line, tl_line in zip(hf, tf, strict=False):
            han_tokens, tl_tokens = han_line.split(), tl_line.split()
            if len(han_tokens) != len(tl_tokens):
                continue
            run: list[str] = []
            for han, tl in zip(han_tokens, tl_tokens, strict=True):
                pieces = respell.pieces(han, tl.replace("--", "-")) if _CJK.match(han) else None
                if pieces is not None:
                    run.extend(pieces)
                    continue
                if run:
                    yield run
                run = []
            if run:
                yield run


def naer_pairs(data: Path) -> Iterator[tuple[str, str]]:
    """國教院 TAT_MOE: training split only (held-out = typing benchmark)."""
    for path in sorted((data / "naer").glob("*.xlsx")):
        for i, row in enumerate(read_xlsx_rows(path)):
            if i and len(row) >= 3 and not is_holdout(row[0]):
                yield row[1], row[2]


def kautian_pairs(data: Path) -> Iterator[tuple[str, str]]:
    """教育部台語辭典 例句 (newest mirror snapshot; CC BY-ND 3.0)."""
    paths = sorted(data.glob("KipSutianDataMirror/public/*/bunji/kautian.csv"))
    if not paths:
        return
    with open(paths[-1], encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            for text in parse_numbered(row.get("例句") or "").values():
                pair = split_han_tl(text)
                if pair:
                    yield pair


def textbook_pairs(data: Path) -> Iterator[tuple[str, str]]:
    """國校仔課本 (康軒、真平、巧兒、安可、翰林): TL numeric, syllables often glued."""
    for path in sorted((data / "kok4hau7-kho3pun2" / "JSON格式資料").glob("*/*.json")):
        for section in json.loads(path.read_text(encoding="utf-8")).get("資料", []):
            for han, tl, *_ in section.get("段", []):
                yield han, re.sub(r"(\d)(?=[A-Za-z])", r"\1 ", tl)


def leku900_pairs(data: Path) -> Iterator[tuple[str, str]]:
    path = data / "Sin1pak8tshi7_2015_900-le7ku3" / "minnan900.json"
    if path.exists():
        for item in json.loads(path.read_text(encoding="utf-8")).values():
            yield item.get("例句漢字", ""), item.get("例句臺羅", "")


def nmtl_pairs(data: Path) -> Iterator[tuple[str, str]]:
    """NMTL 台語文學: 漢羅 + POJ numeric."""
    path = data / "nmtl_2006_dadwt" / "nmtl.json"
    if path.exists():
        for article in json.loads(path.read_text(encoding="utf-8")):
            for han, poj, *_ in article.get("資料", []):
                if han:
                    yield han, poj_line_to_tl(poj)


def ungian_pairs(data: Path) -> Iterator[tuple[str, str]]:
    """楊允言 2009: 漢羅 + POJ or TL numeric (varies per file)."""
    for path in sorted((data / "Ungian_2009_KIPsupin" / "JSON格式資料").rglob("*.json")):
        sections = json.loads(path.read_text(encoding="utf-8")).get("資料", [])
        paragraphs = [p for s in sections for p in s.get("段", [])]
        poj = sum(bool(_POJ_HINT.search(p[1])) for p in paragraphs if len(p) > 1) * 2 > len(paragraphs)
        for han, roman, *_ in paragraphs:
            if han:
                yield han, poj_line_to_tl(roman) if poj else roman


def pojbh_pairs(data: Path) -> Iterator[tuple[str, str]]:
    """白話字文獻館 (pojbh): 漢羅 + POJ diacritic, line-aligned articles only."""
    path = data / "Khin-hoan_2010_pojbh" / "pojbh.json"
    if path.exists():
        for article in json.loads(path.read_text(encoding="utf-8")):
            hanlo, roman = article.get("hanlo") or [], article.get("tailo") or []
            if len(hanlo) == len(roman):
                for han, poj in zip(hanlo, roman, strict=True):
                    yield han, poj_line_to_tl(poj)


def article_runs(root: Path, respell: Respeller) -> Iterator[list[str]]:
    """教育部《讀文章蓋趣味》: word-segmented paragraphs (docs/read/data/roman.json)."""
    path = root / "docs" / "read" / "data" / "roman.json"
    if not path.exists():
        return
    for paragraphs in json.loads(path.read_text(encoding="utf-8"))["articles"].values():
        for paragraph in paragraphs:
            run: list[str] = []
            for word in paragraph.get("w", []):
                han, reading = word.get("h", ""), word.get("r", "")
                pieces = respell.pieces(han, reading) if _CJK.match(han) else None
                if pieces is not None:
                    run.extend(pieces)
                    continue
                if run:
                    yield run
                run = []
            if run:
                yield run


PAIR_SOURCES = {
    "naer": naer_pairs,
    "kautian": kautian_pairs,
    "textbook": textbook_pairs,
    "900leku": leku900_pairs,
    "nmtl": nmtl_pairs,
    "ungian": ungian_pairs,
    "pojbh": pojbh_pairs,
}


def corpus_runs(
    root: Path,
    data: Path,
    respell: Respeller,
    stats: dict[str, tuple[int, int]],
    boundaries: BoundaryCounts | None = None,
) -> Iterator[list[str]]:
    """Every source's runs; stats[source] = (aligned pairs or runs, total).

    `boundaries` counts word boundaries of the human-segmented corpora only: the
    articles' roman.json is dictionary auto-conversion, so counting it would
    reinforce the dictionary's own segmentation.
    """
    used = 0
    for run in icorpus_runs(data, respell):
        used += 1
        if boundaries:
            boundaries.add(run)
        yield run
    stats["icorpus"] = (used, used)
    for name, reader in PAIR_SOURCES.items():
        used = total = 0
        for han, roman in reader(data):
            total += 1
            runs = aligned_runs(han, roman, respell)
            if runs is None:
                continue
            used += 1
            for run in runs:
                if boundaries:
                    boundaries.add(run)
                yield run
        stats[name] = (used, total)
    used = 0
    for run in article_runs(root, respell):
        used += 1
        yield run
    stats["articles"] = (used, used)


def main(argv: list[str] | None = None) -> None:
    root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--data-dir", type=Path, default=root / "data")
    parser.add_argument("--dict", type=Path, default=root / "schema" / "phah_taibun.dict.yaml")
    parser.add_argument("--orthography", type=Path, default=root / "data" / "orthography_pairs.tsv")
    parser.add_argument("--output", type=Path, default=root / "schema" / "phah_taibun.gram")
    # 1 keeps every key: with collocation_penalty -4 a single sighting still
    # beats non_collocation_penalty -12. 國教院開發集 600 句 TL 第一候選漢字:
    # min 1 = 36.5% (13 MiB), min 2 = 34.0% (3.7 MiB), min 3 ≈ 2 points lower again.
    parser.add_argument("--min-count", type=int, default=1, help="drop keys seen fewer times (smaller file)")
    parser.add_argument(
        "--boundaries-out",
        type=Path,
        help="also write word<TAB>joined<TAB>split counts (build_wordlist reads them to tell words from phrases)",
    )
    args = parser.parse_args(argv)

    respell = Respeller.from_files(args.dict, args.orthography)
    stats: dict[str, tuple[int, int]] = {}
    boundaries = None
    if args.boundaries_out:
        boundaries = BoundaryCounts({text for text, _ in respell.dict_pairs if len(text) >= 2})
    runs = corpus_runs(root, args.data_dir, respell, stats, boundaries)
    keys = grammar_keys(runs)
    if boundaries:
        boundaries.write(args.boundaries_out)
    kept = portable_keys({key: count for key, count in keys.items() if count >= args.min_count})
    for name, (used, total) in stats.items():
        print(f"  {name}: {used}/{total}", file=sys.stderr)
    args.output.write_bytes(gram_image(kept))
    size = args.output.stat().st_size
    print(f"{args.output}: {len(kept)} keys (of {len(keys)}), {size / 1024:.0f} KiB", file=sys.stderr)


if __name__ == "__main__":
    main()
