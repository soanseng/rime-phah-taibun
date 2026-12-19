"""Words the curated sources write as ONE hyphenated word.

The wordlist (build_wordlist.py) tells dictionary words from corpus phrases
(我欲, 真好). The corpora's own word boundaries decide most texts; these
sources outrank them, because their editors wrote the hyphens on purpose:

  - 教育部台語辭典 (KipSutian) headwords        中央山脈 tiong-iong suan-me̍h
  - 教育部學科術語臺灣台語對譯 (STTI) terms     kháu-ho̍k io̍h-bu̍t
  - 教育部以本土語言標注臺灣地名                 Pak-káng Tiâu-thian-kiong
  - 台語台「台語新詞辭庫」                       nāi-bí
  - 教育部輸入法詞庫增補 (人名、行政區、數字等)  Ka-hô

A text is "joined" when a source writes every syllable with hyphens and no
space between: 一个 tsi̍t-ê is, 人工智慧 jîn-kang tì-huī (two words) is not.
General crowd dictionaries (iTaigi, ChhoeTaigi) are deliberately absent: they
hyphenate every combination (真好 tsin-hó), so they stay the default the
corpora can overrule.

Writes word<TAB>source lines.
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
import zipfile
from collections.abc import Iterable, Iterator
from pathlib import Path
from xml.etree import ElementTree as ET

try:
    from scripts import parse_placenames as pp
    from scripts import parse_stti as ps
    from scripts.build_dictionary_supplement import parse_supplement_rows, read_csv_rows
    from scripts.taigitv_words import read_snapshot
except ModuleNotFoundError:
    import parse_placenames as pp
    import parse_stti as ps
    from build_dictionary_supplement import parse_supplement_rows, read_csv_rows
    from taigitv_words import read_snapshot

_CJK_ONLY = re.compile(r"^[\u3400-\u9fff]+$")
_HYPHENS = re.compile(r"-+")


def is_joined(han: str, reading: str) -> bool:
    """True when `reading` writes all of `han`'s syllables hyphen-joined, no spaces."""
    reading = reading.strip().strip("-")
    if len(han) < 2 or not _CJK_ONLY.match(han) or not reading or re.search(r"\s", reading):
        return False
    return len(_HYPHENS.split(reading)) == len(han)


def kipsutian_words(kautian_csv: Path) -> Iterator[str]:
    """Headwords (主詞目、臺華共同詞) the 教典 writes with hyphens."""
    with open(kautian_csv, encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            if row["詞目類型"] in ("主詞目", "臺華共同詞") and any(
                is_joined(row["漢字"], reading) for reading in row["羅馬字"].split("/")
            ):
                yield row["漢字"]


def taigitv_words(snapshot: Path) -> Iterator[str]:
    for word in read_snapshot(snapshot):
        if any(is_joined(word.han, reading) for reading in word.readings):
            yield word.han


def supplement_words(supplement_dir: Path) -> Iterator[str]:
    for path in sorted(supplement_dir.glob("*.csv")):
        entries, _ = parse_supplement_rows(read_csv_rows(path), path.stem)
        for entry in entries:
            if is_joined(entry.text, entry.romanization):
                yield entry.text


def stti_words(ods: Path) -> Iterator[str]:
    """STTI rows are paired like ps.parse_stti_ods: positionally, or one 詞彙 with every 臺羅."""
    with zipfile.ZipFile(ods) as archive:
        root = ET.fromstring(archive.read("content.xml"))
    table = next(root.iter(f"{ps._Q_TABLE}table"))
    han_i = lo_i = -1
    for row in table.findall(f"{ps._Q_TABLE}table-row"):
        cells = ps._row_cells(row)
        if not any(cells):
            continue
        if han_i < 0:
            _, han_i, lo_i = ps._column_indices(cells)
            continue
        if max(han_i, lo_i) >= len(cells):
            continue
        hans = [ps._NOTE_RE.sub("", han).strip() for han in cells[han_i]]
        los = cells[lo_i]
        if len(hans) == len(los):
            pairs = zip(hans, los, strict=True)
        elif len(hans) == 1:
            pairs = ((hans[0], lo) for lo in los)
        else:
            continue
        for han, lo in pairs:
            if is_joined(han, lo):
                yield han


def placename_words(odt_dir: Path) -> Iterator[str]:
    """Same table walk as pp.parse_placename_dir, keeping the raw reading."""
    for odt_path in sorted(odt_dir.glob("*.odt")):
        with zipfile.ZipFile(odt_path) as archive:
            root = ET.fromstring(archive.read("content.xml"))
        for table in root.iter(f"{pp._Q_TABLE}table"):
            rows = table.findall(f"{pp._Q_TABLE}table-row")
            first = next((pp._row_cells(r) for r in rows if any(pp._row_cells(r))), None)
            layout = pp._detect_layout(pp._header_names(first)) if first else None
            if layout is None:
                continue
            if layout[0] == "stage1":
                yield from _station_words(rows)
            else:
                yield from _list_words(rows, layout)


def _station_words(rows: list[ET.Element]) -> Iterator[str]:
    for row in rows[2:]:
        cells = pp._row_cells(row)
        if len(cells) <= max(pp._STATION_HANJI, pp._STATION_SECONDARY) or not cells[pp._STATION_HUA]:
            continue
        hua = cells[pp._STATION_HUA][0]
        readings = [cells[pp._STATION_PRIMARY][0]] if cells[pp._STATION_PRIMARY] else []
        if cells[pp._STATION_SECONDARY]:
            readings.append(pp._unwrap_variant(cells[pp._STATION_SECONDARY][0]))
        for han in [hua, *cells[pp._STATION_HANJI]]:
            if any(is_joined(han, reading) for reading in readings):
                yield han


def _list_words(rows: list[ET.Element], layout: tuple[str, int, int]) -> Iterator[str]:
    _, han_col, code_col = layout
    header_seen = False
    for row in rows:
        cells = pp._row_cells(row)
        if not any(cells):
            continue
        if not header_seen:
            header_seen = True
            continue
        if len(cells) <= max(han_col, code_col) or not cells[han_col] or not cells[code_col]:
            continue
        han_main, han_alts = pp._split_hanji(cells[han_col][0])
        readings = pp._expand_reading(cells[code_col][0])
        if han_alts and len(readings) == len(han_alts) + 1:
            pairs = [(han_main, readings[0]), *zip(han_alts, readings[1:], strict=True)]
        else:
            pairs = [(han_main, reading) for reading in readings]
        for han, reading in pairs:
            if is_joined(han, reading):
                yield han


def write_joined_words(path: Path, sources: Iterable[tuple[str, Iterable[str]]]) -> dict[str, int]:
    """word<TAB>first source, sorted; returns the per-source word counts."""
    first: dict[str, str] = {}
    counts: dict[str, int] = {}
    for name, words in sources:
        seen = set(words)
        counts[name] = len(seen)
        for word in seen:
            first.setdefault(word, name)
    path.write_text("".join(f"{w}\t{first[w]}\n" for w in sorted(first)), encoding="utf-8")
    return counts


def read_joined_words(path: Path) -> set[str]:
    return {line.split("\t")[0] for line in path.read_text(encoding="utf-8").splitlines() if line}


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--kipsutian-csv", type=Path)
    parser.add_argument("--stti-ods", type=Path)
    parser.add_argument("--placename-dir", type=Path)
    parser.add_argument("--taigitv-snapshot", type=Path)
    parser.add_argument("--supplement-dir", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    sources = [
        ("教典", args.kipsutian_csv, kipsutian_words),
        ("STTI", args.stti_ods, stti_words),
        ("地名", args.placename_dir, placename_words),
        ("台語台新詞", args.taigitv_snapshot, taigitv_words),
        ("增補詞庫", args.supplement_dir, supplement_words),
    ]
    counts = write_joined_words(
        args.output, [(name, reader(path)) for name, path, reader in sources if path is not None and path.exists()]
    )
    for name, count in counts.items():
        print(f"  {name}: {count} joined words", file=sys.stderr)


if __name__ == "__main__":
    main()
