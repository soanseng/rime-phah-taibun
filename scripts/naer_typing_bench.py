# ruff: noqa: RUF002
"""國教院 TAT_MOE 打字回歸基準：TL／POJ 免調連打，量整句第一候選。

Held-out sentences (is_holdout, ~10% by ID hash) never reach the corpus
statistics (extract_naer_freq skips them), so the benchmark measures typing
on text the dictionary weights have not seen.

Each benchmark row is typed twice, toneless with `-` between syllables:
TL keys (tsit-e-lang) and POJ keys (chit-e-lang; ⁿ typed nn, o͘ typed oo,
the way POJ users type it). Two scores per row and spelling:
  han   — the first candidate's text is the sentence's hanzi (臺 = 台)
  roman — the 全羅 commit of the same keys equals the corpus reading, tones
          included (the engine chose the right word *and* pronunciation);
          a light-tone syllable (after `--`) compares without its tone.
          Composed sentences carry no reading comment, so the commit is the
          only place the engine states its reading; the benchmark schema
          therefore runs with user-dictionary learning off.

A third score per spelling, *_seg, is the word-span F1 of that commit
against the corpus word segmentation (全羅 hyphenation, TL and POJ alike).
`--gold-out` exports the held-out sentences for the converter's
scripts/thak/segment-eval.mjs (漢→羅 斷詞).

The raw sentences stay under data/ (NAER terms: no redistribution); the
committed baseline holds only IDs, booleans and rates.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

try:
    from scripts.convert_chhoetaigi import normalize_implicit_tone, unicode_tones_to_numeric
    from scripts.extract_naer_freq import _han_units, _tl_tokens, is_holdout, read_xlsx_rows
    from scripts.tl_poj_convert import tl_to_poj
except ModuleNotFoundError:
    from convert_chhoetaigi import normalize_implicit_tone, unicode_tones_to_numeric
    from extract_naer_freq import _han_units, _tl_tokens, is_holdout, read_xlsx_rows
    from tl_poj_convert import tl_to_poj

DEFAULT_LIMIT = 600
MIN_SYLLABLES = 2
MAX_SYLLABLES = 16

_SEP = re.compile(r"(-+)")


def _sort_key(naer_id: str) -> str:
    return hashlib.sha1(("bench:" + naer_id).encode()).hexdigest()


def split_syllables(word_or_line: str) -> tuple[tuple[str, ...], tuple[bool, ...]]:
    """Numeric TL text → (syllables, light-tone flags); `--` marks the next syllable light."""
    syllables: list[str] = []
    light: list[bool] = []
    pending_light = False
    for part in _SEP.split(word_or_line):
        if not part:
            continue
        if set(part) == {"-"}:
            pending_light = len(part) >= 2
            continue
        syllables.append(part)
        light.append(pending_light)
        pending_light = False
    return tuple(syllables), tuple(light)


@dataclass(frozen=True)
class BenchRow:
    naer_id: str
    hanzi: str
    syllables: tuple[str, ...]
    light: tuple[bool, ...]
    words: tuple[int, ...] = ()  # syllables per corpus word (斷詞金標)


def bench_rows(rows, limit: int = DEFAULT_LIMIT, split: str = "dev") -> tuple[list[BenchRow], dict[str, int]]:
    """Held-out, all-hanzi sentences whose syllables align, in a stable order,
    plus coverage {held_out, eligible}: scores only speak for the eligible share.

    split "dev": the first `limit` (ratchet; failures get inspected and tuned
    against). split "test": the next `limit`, disjoint and never inspected,
    for a final generalization read."""
    picked: list[BenchRow] = []
    held_out = 0
    for i, row in enumerate(rows):
        if i == 0 or len(row) < 3 or not is_holdout(row[0]):
            continue
        held_out += 1
        units = _han_units(row[1])
        tokens, _ = _tl_tokens(row[2])
        if units is None or not tokens or any(u is None for u in units):
            continue
        syllables: list[str] = []
        light: list[bool] = []
        words: list[int] = []
        for token in tokens:
            s, lt = split_syllables(token)
            syllables += s
            light += lt
            words.append(len(s))
        if len(syllables) != len(units) or not MIN_SYLLABLES <= len(syllables) <= MAX_SYLLABLES:
            continue
        if not all(re.fullmatch(r"[a-z]+[1-9]", s) for s in syllables):
            continue
        picked.append(BenchRow(row[0], "".join(units), tuple(syllables), tuple(light), tuple(words)))  # type: ignore[arg-type]
    picked.sort(key=lambda r: _sort_key(r.naer_id))
    start = 0 if split == "dev" else limit
    return picked[start : start + limit], {"held_out": held_out, "eligible": len(picked)}


# Syllables are typed apostrophe-separated: a typed "-" is kept as a hyphen in the
# 全羅 output (the user's own word boundary), which would answer the segmentation
# metric with the typing instead of the segmenter.
def keys_tl(row: BenchRow) -> str:
    return "'".join(re.sub(r"\d", "", s) for s in row.syllables)


def keys_poj(row: BenchRow) -> str:
    out = []
    for s in row.syllables:
        poj = tl_to_poj(s).replace("ⁿ", "nn").replace("o\u0358", "oo")
        out.append(re.sub(r"\d", "", poj))
    return "'".join(out)


def text_reading(text: str) -> tuple[tuple[str, ...], tuple[bool, ...]] | None:
    """全羅 TL commit (Tsi̍t-ê lâng, light tone `--`) → numeric syllables."""
    words = re.sub(r"[^\w\s\-\u0300-\u036f\u207f]", " ", text.lower()).split()
    if not words:
        return None
    numeric = unicode_tones_to_numeric(" ".join(words))
    parts = []
    for part in _SEP.split(numeric):
        parts.append(part if not part or set(part) == {"-"} else normalize_implicit_tone(part))
    return split_syllables("".join(parts))


def reading_matches(row: BenchRow, got: tuple[tuple[str, ...], tuple[bool, ...]] | None) -> bool:
    if got is None:
        return False
    syllables, light = got
    if len(syllables) != len(row.syllables):
        return False
    for want, have, lt1, lt2 in zip(row.syllables, syllables, row.light, light, strict=True):
        if lt1 or lt2:
            if re.sub(r"\d", "", want) != re.sub(r"\d", "", have):
                return False
        elif want != have:
            return False
    return True


def _spans(lengths) -> set[tuple[int, int]]:
    spans, start = set(), 0
    for n in lengths:
        spans.add((start, start + n))
        start += n
    return spans


def word_spans(text: str) -> tuple[int, ...]:
    """Syllables per word of a 全羅 commit (words split by spaces, syllables by -)."""
    words = re.sub(r"[^\w\s\-\u0300-\u036f\u207f]", " ", text.lower()).split()
    return tuple(len(split_syllables(w)[0]) for w in words)


def segment_counts(row: BenchRow, text: str) -> tuple[int, int, int]:
    """(matching word spans, predicted spans, gold spans); a commit whose
    syllable count differs matches nothing, and its spans still count as
    predicted (false positives)."""
    predicted = word_spans(text)
    if sum(predicted) != len(row.syllables):
        return (0, len(predicted), len(row.words))
    gold = _spans(row.words)
    return (len(_spans(predicted) & gold), len(predicted), len(row.words))


def same_hanzi(a: str, b: str) -> bool:
    return a.replace("臺", "台") == b.replace("臺", "台")


_ROMAN_LETTERS = r"[A-Za-z\u00C0-\u024F\u0300-\u036f\u0358\u207f]+"
_ROMAN_RUN = re.compile(rf"{_ROMAN_LETTERS}(?:-+{_ROMAN_LETTERS})*")


def same_hanlo(text: str, row: BenchRow) -> bool:
    """漢羅 candidate vs the gold sentence: hanzi must match; an LKK roman
    word (一tú著) must spell the gold syllables, tones included (light-tone
    syllables compare without tone). The light-tone marker (講--矣) is
    notation, not a different word."""
    text = unicodedata.normalize("NFC", text).replace("--", "")
    pos = 0
    i = 0
    while i < len(text):
        run = _ROMAN_RUN.match(text, i)
        if run:
            got = text_reading(run.group())
            if got is None:
                return False
            n = len(got[0])
            gold = BenchRow(row.naer_id, "", row.syllables[pos : pos + n], row.light[pos : pos + n])
            if n == 0 or pos + n > len(row.syllables) or not reading_matches(gold, got):
                return False
            pos += n
            i = run.end()
            continue
        if pos >= len(row.hanzi) or not same_hanzi(text[i], row.hanzi[pos]):
            return False
        pos += 1
        i += 1
    return pos == len(row.syllables)


def corpus_tsv_lines(rows: list[BenchRow]) -> list[str]:
    """rime_smoke corpus rows: page-1 menu dump, then a 全羅 commit of the same keys."""
    lines = []
    for row in rows:
        lines.append(f"{row.naer_id}#tl\t{row.hanzi}\t{keys_tl(row)}")
        lines.append(f"{row.naer_id}#poj\t{row.hanzi}\t{keys_poj(row)}")
    return lines


def score(rows: list[BenchRow], states: dict[str, dict]) -> dict[str, dict[str, bool]]:
    """Per row: tl_han, tl_roman, poj_han, poj_roman from parsed rime_smoke states."""
    results: dict[str, dict[str, bool]] = {}
    for row in rows:
        entry = {}
        for spelling in ("tl", "poj"):
            state = states.get(f"{row.naer_id}#{spelling}", {})
            cands = state.get("candidates", [])
            top = cands[0]["text"] if cands else ""
            # strict: the hanzi themselves; hanlo: an LKK roman word that
            # spells the gold reading also counts (could hide a homophone)
            entry[f"{spelling}_han"] = bool(cands) and same_hanzi(top, row.hanzi)
            entry[f"{spelling}_hanlo"] = bool(cands) and same_hanlo(top, row)
            entry[f"{spelling}_roman"] = reading_matches(row, text_reading(state.get("commit", "")))
            entry[f"{spelling}_seg"] = list(segment_counts(row, state.get("commit", "")))
        results[row.naer_id] = entry
    return results


def rates(results: dict[str, dict]) -> dict[str, float]:
    """Hit rates for *_han / *_hanlo / *_roman; micro word-span F1 for *_seg (全羅 斷詞)."""
    keys = ("tl_han", "tl_hanlo", "tl_roman", "poj_han", "poj_hanlo", "poj_roman")
    n = len(results) or 1
    out = {k: round(sum(r[k] for r in results.values()) / n, 4) for k in keys}
    for spelling in ("tl", "poj"):
        tp, np_, ng = (sum(r[f"{spelling}_seg"][i] for r in results.values()) for i in range(3))
        out[f"{spelling}_seg"] = round(2 * tp / (np_ + ng), 4) if np_ + ng else 0.0
    return out


CHAIN_FILTER = "lua_filter@*phah_taibun_chain"


def chain_stages() -> list[str]:
    source = (Path(__file__).resolve().parent.parent / "lua" / "phah_taibun_chain.lua").read_text(encoding="utf-8")
    block = re.search(r"local STAGES = \{(.*?)\}", source, re.S)
    assert block, "phah_taibun_chain.lua: STAGES not found"
    return re.findall(r'"(\w+)"', block.group(1))


def learning_off_patch(schema_yaml: str) -> dict:
    """phah_taibun.custom.yaml patch: no user dictionary, no learn filter.

    Every row commits (全羅); with learning on, later rows would rank by
    earlier rows' picks and the score would depend on row order.
    phah_taibun_chain runs the learn stage inside itself, so it is expanded
    back into its separate stages (same output, tests/test_lua_chain.py).
    """
    import yaml

    filters: list[str] = []
    for entry in yaml.safe_load(schema_yaml)["engine"]["filters"]:
        filters += [f"lua_filter@*{s}" for s in chain_stages()] if entry == CHAIN_FILTER else [entry]
    return {
        "patch": {
            "translator/enable_user_dict": False,
            "engine/filters": [f for f in filters if f != "lua_filter@*phah_taibun_learn"],
        }
    }


def source_digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_bench(path: Path, limit: int = DEFAULT_LIMIT, split: str = "dev") -> tuple[list[BenchRow], dict[str, int]]:
    return bench_rows(read_xlsx_rows(path), limit, split)


def held_out_pairs(rows) -> list[tuple[str, str]]:
    """Every held-out (漢字句, 臺羅句): 斷詞金標 for the converter's segment-eval."""
    return [(r[1], r[2]) for i, r in enumerate(rows) if i and len(r) >= 3 and is_holdout(r[0])]


def main(argv: list[str] | None = None) -> None:
    import argparse
    import sys

    parser = argparse.ArgumentParser(description="Export held-out NAER gold for scripts/thak/segment-eval.mjs")
    parser.add_argument("--input", type=Path, required=True, help="data/naer/apply-template.xlsx")
    parser.add_argument("--gold-out", type=Path, required=True, help="TSV 漢字句<TAB>臺羅句 (stays under data/)")
    args = parser.parse_args(argv)
    pairs = held_out_pairs(read_xlsx_rows(args.input))
    args.gold_out.write_text("".join(f"{h}\t{t}\n" for h, t in pairs), encoding="utf-8")
    print(f"NAER held-out gold: {len(pairs)} sentences -> {args.gold_out}", file=sys.stderr)


if __name__ == "__main__":
    main()
