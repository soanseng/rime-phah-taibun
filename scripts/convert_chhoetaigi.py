"""Convert ChhoeTaigi CSV dictionaries to Rime dict.yaml format.

Reads 台華線頂 (CC BY-SA) and additional ChhoeTaigi CSVs,
extracts pronunciation and Han-Lo writing data, and outputs Rime-compatible
dictionary entries.
"""

import argparse
import csv
import json
import re
import sys
import unicodedata
from pathlib import Path
from typing import TextIO

try:
    from scripts.tl_poj_convert import poj_to_tl, tl_to_poj
except ModuleNotFoundError:
    from tl_poj_convert import poj_to_tl, tl_to_poj

CSV_SOURCE_MAP = {
    "TaihoaSoanntengTuichiautian": "taihoa",
    "KauiokpooTaigiSutian": "moe",
    "TaijitToaSutian": "taijit",
    "KamJitian": "kamjitian",
}

COMBINING_TONE_TO_NUMBER = {
    "\u0301": "2",  # acute accent
    "\u0300": "3",  # grave accent
    "\u0302": "5",  # circumflex
    "\u0304": "7",  # macron
    "\u030d": "8",  # vertical line above
    "\u030b": "9",  # double acute accent
    "\u0306": "9",  # breve
}

EDITORIAL_MARKER_RE = re.compile(r"[\uff08(](?:替|文)[\uff09)]")


def unicode_tones_to_numeric(text: str) -> str:
    """Normalize Unicode TL/POJ tone marks to syllable-final tone numbers."""
    if not text:
        return text

    text = text.replace("\u3000", " ").replace("ⁿ", "nn")
    text = re.sub(r"\s+", "-", text.strip())

    parts = re.split(r"(-+)", text)
    normalized_parts: list[str] = []
    for part in parts:
        if not part or set(part) == {"-"}:
            normalized_parts.append(part)
            continue

        decomposed = unicodedata.normalize("NFD", part)
        tone = ""
        chars = []
        for ch in decomposed:
            if ch in COMBINING_TONE_TO_NUMBER:
                tone = COMBINING_TONE_TO_NUMBER[ch]
            else:
                chars.append(ch)
        base = unicodedata.normalize("NFC", "".join(chars)).replace("\u0131", "i").lower()
        base = base.replace("o\u0358", "oo")
        if tone and not re.search(r"[1-9]$", base):
            base += tone
        normalized_parts.append(base)

    return "".join(normalized_parts)


def is_valid_kip_input(kip_input: str) -> bool:
    """Return whether a normalized KipInput variant is usable as a Rime key."""
    return bool(re.fullmatch(r"[a-z0-9]+(?:-+[a-z0-9]+)*", kip_input))


def clean_hanlo_text(text: str) -> str:
    """Canonicalize to NFC, then remove editorial labels and TSV-breaking
    whitespace.

    Upstream sources sometimes encode hanlo/TL text as NFD; without
    canonicalization one identity can split into two byte-different rows
    that both dedup_entries and validate_dict's duplicate-pair check miss
    (romanization components are NFC-normalized separately).
    """
    text = unicodedata.normalize("NFC", text)
    text = EDITORIAL_MARKER_RE.sub("", text)
    # Light-tone marker typos upstream (台日大辭典 寒---人, kuann5--lang5)
    text = re.sub(r"-{3,}", "--", text)
    return re.sub(r"[\t\r\n]+", "", text).strip()


def has_word_content(text: str) -> bool:
    """Return whether hanlo text carries a letter/ideograph and no PUA glyph.

    Source corpora leak punctuation/placeholder-only rows ("?", "○", "-")
    and font-specific private-use glyphs (無\\ue35c款). They match real
    readings, render as tofu and pollute composition, so they are dropped at
    import — including PUA mixed with real hanzi.
    """
    if any(unicodedata.category(ch) == "Co" for ch in text):
        return False
    return any(unicodedata.category(ch).startswith("L") for ch in text)


def normalize_implicit_tone(kip_input: str) -> str:
    """Add explicit tone numbers to syllables that have no tone number.

    ChhoeTaigi stores default tones as bare syllables:
    - 舒聲 (open/nasal ending: vowel, m, n, ng) → tone 1 (陰平)
    - 入聲 (checked ending: p, t, k, h) → tone 4 (陰入)

    Rime needs explicit tone numbers so users can type "to1" or "tsit4"
    to narrow candidates to a specific tone.

    Args:
        kip_input: KipInput string like "to-sit" or "tua7-lang5"

    Returns:
        String with implicit tones made explicit: "to1-sit4" or "tua7-lang5"
    """
    syllables = kip_input.split("-")
    result = []
    for s in syllables:
        if s and re.match(r"^[a-z]+$", s):
            # 入聲: ends in p, t, k, h → tone 4
            if re.search(r"[ptkh]$", s):
                result.append(s + "4")
            # 舒聲: ends in vowel, m, n, ng → tone 1
            else:
                result.append(s + "1")
        else:
            result.append(s)
    return "-".join(result)


def strip_tone_numbers(kip_input: str, delimiter: str = "-") -> str:
    """Remove tone number suffixes (1-9) from each syllable in KipInput.

    Args:
        kip_input: KipInput string like "tua7-lang5" or "tsit8"
        delimiter: Output delimiter between syllables (default "-", use " " for Rime)

    Returns:
        Toneless string like "tua-lang" or "tsit"
    """
    syllables = kip_input.split("-")
    stripped = [re.sub(r"[1-9]$", "", s) for s in syllables]
    return delimiter.join(stripped)


HAN_WORD_RE = re.compile(r"[\u3400-\u9fff\uf900-\ufaff\U00020000-\U0003ffff]+")
TL_INITIAL_RE = re.compile(r"(tsh|ts|ph|th|kh|ng|[pbmtnlkghsj])?")


def _syllable_count(kip: str) -> int:
    return len([s for s in re.split(r"[-\s]+", kip) if s])


def _expand_slash_chunk(chunk: str) -> list[str] | None:
    """Expand one whitespace-delimited chunk whose slash alternates only part
    of the reading (`mue5-a2-ke/kue` → `mue5-a2-kue`). A shorter alternative
    borrows the missing syllables (with their separators) from a full-length
    one; it must keep the initial of every syllable it replaces (ke/kue,
    guan/gun, bue/be), otherwise the slash is a whole-reading alternative
    and None is returned. Dialect/editorial labels `(漳)` also return None."""
    if "/" not in chunk:
        return [chunk]
    parts = [p for p in chunk.split("/") if p]
    if not parts or any(re.search(r"[()\uff08\uff09]", p) for p in parts):
        return None
    tokens = [re.split(r"(-+)", p) for p in parts]
    counts = [(len(t) + 1) // 2 for t in tokens]
    full = max(counts)
    longest = tokens[counts.index(full)]
    expanded = []
    for idx, (toks, n) in enumerate(zip(tokens, counts, strict=True)):
        if n == full:
            expanded.append("".join(toks))
            continue
        if idx == 0:
            ref = longest
            new = toks + ref[2 * n - 1 :]
            replaced = range(n)
        else:
            ref = tokens[0] if counts[0] == full else longest
            new = ref[: 2 * (full - n)] + toks
            replaced = range(full - n, full)
        for pos in replaced:
            if TL_INITIAL_RE.match(new[2 * pos].lower())[0] != TL_INITIAL_RE.match(ref[2 * pos].lower())[0]:
                return None
        expanded.append("".join(new))
    return list(dict.fromkeys(expanded))


def _expand_syllable_local_slashes(text: str) -> list[str] | None:
    """Cartesian product of per-chunk expansions (measured ≤10 combinations
    across all ChhoeTaigi CSVs), or None when any chunk is not
    syllable-local."""
    combos = [""]
    for chunk in text.split():
        options = _expand_slash_chunk(chunk)
        if options is None:
            return None
        combos = [f"{c} {o}".strip() for c in combos for o in options]
    return combos


def clean_kip_input(kip_input: str, hanlo: str | None = None) -> list[str]:
    """Clean and split KipInput into individual pronunciation variants.

    Handles:
    - (替) marker removal
    - Slash-separated multiple readings split into separate entries
    - Syllable-local slashes (`mue5-a2-ke/kue` for 梅子雞): when the
      whole-reading split contradicts a pure-Hanzi word's character count
      and the syllable-local expansion matches it, the expansion wins.
      Anything the Hanzi count cannot confirm keeps the whole-reading split
      (contractions like 今仔日 kiann9 jit8 never reach this path: no slash).
    - Empty/whitespace inputs

    Args:
        kip_input: Raw KipInput string from ChhoeTaigi CSV
        hanlo: The row's Han-Lo text, used only to confirm slash expansion

    Returns:
        List of cleaned KipInput strings (may be multiple for slash-separated)
    """
    text = kip_input.strip()
    if not text:
        return []
    # Remove (替) marker
    text = re.sub(r"\(替\)", "", text)

    def _normalize(raw: list[str]) -> list[str]:
        result = []
        # 教典 headwords of standalone light-tone words (矣 `--ah`) carry a
        # leading `--`: not part of the typable key, so drop it (the marked
        # form is still emitted as the moe_tl/moe_poj output text).
        for variant in (re.sub(r"^--(?!-)", "", unicode_tones_to_numeric(v.strip())) for v in raw if v.strip()):
            if is_valid_kip_input(variant) and variant not in result:
                result.append(variant)
        return result

    # Split on "/" for multiple readings
    variants = _normalize(text.split("/"))
    # Only a single clean Han word gives a trustworthy syllable target: a
    # slashed headword (馬仔英九/馬英九), spaces, punctuation or Latin text
    # pair whole readings with whole spellings instead.
    if "/" not in text or not hanlo or not HAN_WORD_RE.fullmatch(hanlo):
        return variants
    target = len(hanlo)
    if not target or all(_syllable_count(v) == target for v in variants):
        return variants
    expanded = _expand_syllable_local_slashes(text)
    if expanded:
        confirmed = _normalize(expanded)
        if confirmed and len(confirmed) == len(expanded) and all(_syllable_count(v) == target for v in confirmed):
            return confirmed
    return variants


def parse_itaigi_csv(csvfile: TextIO) -> list[dict]:
    """Parse iTaigi CSV into structured dictionary entries.

    Only the web tools (scripts/thak/build.py) read iTaigi; the IME
    dictionary dropped it (2026-11 owner decision), so main() never
    calls this.

    Args:
        csvfile: File-like object containing iTaigi CSV data

    Returns:
        List of dicts with keys: hanlo, kip_input, rime_key, hoabun, source
    """
    entries = []
    reader = csv.DictReader(csvfile)
    for row in reader:
        kip_raw = row.get("KipInput", "").strip()
        hanlo = clean_hanlo_text(row.get("HanLoTaibunKip", ""))
        hoabun = row.get("HoaBun", "").strip()
        if not kip_raw or not hanlo:
            continue
        for kip in clean_kip_input(kip_raw, hanlo=hanlo):
            entries.append(
                {
                    "hanlo": hanlo,
                    "kip_input": kip,
                    "rime_key": normalize_implicit_tone(kip).replace("-", " "),
                    "hoabun": hoabun,
                    "source": "itaigi",
                }
            )
    return entries


def parse_taihoa_csv(csvfile: TextIO) -> list[dict]:
    """Parse 台華線頂 CSV into structured dictionary entries.

    Handles KipInputOthers column for variant pronunciations.

    Args:
        csvfile: File-like object containing 台華線頂 CSV data

    Returns:
        List of dicts with keys: hanlo, kip_input, rime_key, hoabun, source
    """
    entries = []
    reader = csv.DictReader(csvfile)
    for row in reader:
        kip_raw = row.get("KipInput", "").strip()
        kip_others = row.get("KipInputOthers", "").strip()
        hanlo = clean_hanlo_text(row.get("HanLoTaibunKip", ""))
        hoabun = row.get("HoaBun", "").strip()
        if not hanlo:
            continue
        # Process main KipInput
        if kip_raw:
            for kip in clean_kip_input(kip_raw, hanlo=hanlo):
                entries.append(
                    {
                        "hanlo": hanlo,
                        "kip_input": kip,
                        "rime_key": normalize_implicit_tone(kip).replace("-", " "),
                        "hoabun": hoabun,
                        "source": "taihoa",
                    }
                )
        # Process Others variants
        if kip_others:
            for kip in clean_kip_input(kip_others, hanlo=hanlo):
                entries.append(
                    {
                        "hanlo": hanlo,
                        "kip_input": kip,
                        "rime_key": normalize_implicit_tone(kip).replace("-", " "),
                        "hoabun": hoabun,
                        "source": "taihoa",
                    }
                )
    return entries


def parse_generic_csv(csvfile: TextIO, source_name: str) -> list[dict]:
    """Parse a generic ChhoeTaigi CSV into structured dictionary entries.

    Handles CSVs with varying column names by trying KipInput first,
    then falling back to PojInput. Similarly tries HanLoTaibunKip
    before HanLoTaibunPoj.

    Args:
        csvfile: File-like object containing CSV data
        source_name: Source identifier for the entries (e.g. "kamjitian")

    Returns:
        List of dicts with keys: hanlo, kip_input, rime_key, hoabun, source
    """
    entries = []
    reader = csv.DictReader(csvfile)
    for row in reader:
        # Try KipInput, fall back to PojInput
        kip_raw = row.get("KipInput", "").strip()
        is_poj_input = False
        if not kip_raw:
            kip_raw = row.get("PojInput", "").strip()
            is_poj_input = True
        # Try HanLoTaibunKip, fall back to HanLoTaibunPoj
        hanlo = clean_hanlo_text(row.get("HanLoTaibunKip", ""))
        if not hanlo:
            # PojUnicode prose can arrive in the historical mark placement
            # (oa/oe marking the a/e). Placement is not word identity
            # (INV-17): canonicalize to the modern rule so corpus rows and
            # the generated moe_poj candidates dedup into one row instead
            # of shipping near-duplicate romanization candidates. On POJ
            # text tl_to_poj is a no-op on letters; it only moves marks.
            hanlo = clean_hanlo_text(tl_to_poj(row.get("HanLoTaibunPoj", "")))
        hoabun = row.get("HoaBun", "").strip()
        if not kip_raw or not hanlo:
            continue
        # Upstream prose 本辭典使用「X」來表示 marks variant headwords the
        # dictionary itself declines to use (e.g. 事志 vs canonical 代誌).
        # Demote them below the canonical form via a lower-weight source.
        entry_source = source_name
        description = row.get("KaisoehHanLoKip", "") or row.get("KaisoehHanLoPoj", "")
        if "本辭典使用" in description:
            entry_source = "moe_variant"
        for kip in clean_kip_input(kip_raw, hanlo=hanlo):
            if is_poj_input:
                kip = poj_to_tl(kip)
            entries.append(
                {
                    "hanlo": hanlo,
                    "kip_input": kip,
                    "rime_key": normalize_implicit_tone(kip).replace("-", " "),
                    "hoabun": hoabun,
                    "source": entry_source,
                }
            )
    return entries


def _clean_kipsutian_reading(reading: str) -> str:
    reading = re.sub(r"[\uFF08(][^\uFF09)]*[\uFF09)]", "", reading)
    reading = re.sub(r"\u3010[^\u3011]*\u3011", "", reading)
    return reading.strip()


def _kipsutian_alternate_readings(row: dict, hanlo: str) -> list[str]:
    """教典「又唸作」「俗唸作」(JSON 陣列) 內底仝漢字的讀音 (家己 ka-tī)."""
    readings = []
    for column in ("又唸作", "俗唸作"):
        raw = (row.get(column) or "").strip()
        if not raw:
            continue
        for item in json.loads(raw):
            if clean_hanlo_text(item.get("漢字", "")) == hanlo and item.get("羅馬字", "").strip():
                readings.append(item["羅馬字"].strip())
    return readings


def parse_kipsutian_main_csv(csvfile: TextIO, include_roman_outputs: bool = True) -> list[dict]:
    """Parse MOE KipSutian CSV into main input dictionary entries.

    The upstream ``漢字`` field is kept as the primary candidate, including
    Han-Lo mixed entries when the source uses them. Full romanization TL and
    POJ candidates are added as selectable output forms for the same input key.
    「又唸作」「俗唸作」 readings of the same headword are added as readings too.
    """
    entries = []
    reader = csv.DictReader(csvfile)
    for row in reader:
        hanlo = clean_hanlo_text(row.get("漢字", ""))
        reading_raw = row.get("羅馬字", "").strip()
        if not hanlo or not reading_raw:
            continue

        raw_variants = [v for v in reading_raw.split("/") if v.strip()]
        for alternate in _kipsutian_alternate_readings(row, hanlo):
            raw_variants += [v for v in alternate.split("/") if v.strip()]
        reading_variants = [_clean_kipsutian_reading(v) for v in raw_variants]
        for reading_variant in reading_variants:
            for kip in clean_kip_input(reading_variant):
                rime_key = normalize_implicit_tone(kip).replace("-", " ")
                entries.append(
                    {
                        "hanlo": hanlo,
                        "kip_input": kip,
                        "rime_key": rime_key,
                        "hoabun": "",
                        "source": "moe",
                    }
                )
                # A leading `--` is stripped from the key, so a marked
                # `--ah` output row would share kip `ah` with 鴨's `ah` and
                # trip the kip-keyed TL/POJ integrity gate; skip it.
                if include_roman_outputs and not reading_variant.startswith("--"):
                    tl_output = clean_hanlo_text(reading_variant)
                    poj_output = clean_hanlo_text(tl_to_poj(reading_variant))
                    entries.append(
                        {
                            "hanlo": tl_output,
                            "kip_input": kip,
                            "rime_key": rime_key,
                            "hoabun": "",
                            "source": "moe_tl",
                        }
                    )
                    entries.append(
                        {
                            "hanlo": poj_output,
                            "kip_input": kip,
                            "rime_key": rime_key,
                            "hoabun": "",
                            "source": "moe_poj",
                        }
                    )
    return entries


# Pure-Han spelling (no romanization, no punctuation) with one hanzi per syllable.
_HAN_ONLY_RE = re.compile(r"^[\u3400-\u9fff\U00020000-\U0003ffff]+$")

# Reviewed orthography decisions (tracked, auditable): one row per word
# identity `old<TAB>rime_key<TAB>new<TAB>apply|deny<TAB>basis`. `apply`
# adds `new` as the recommended spelling even when 教典 異用字 does not
# teach the map (e.g. 合房 → 敆房, kap 接合); `deny` blocks an automatic
# rewrite that changes the word (e.g. 敆紃 ↛ 敆巡).
OVERRIDES_PATH = Path(__file__).with_name("orthography_overrides.tsv")
WEIGHT_OVERRIDES_PATH = Path(__file__).with_name("weight_overrides.tsv")
# 文法虛詞組合 (V甲 程度補語、句尾 矣) 語料排袂著的選字, 人工審: Step 8b 確保有詞、權重袂低過。
GRAMMAR_ENTRIES_PATH = Path(__file__).with_name("grammar_entries.tsv")


def apply_weight_overrides(entries: list[dict], path: Path | None) -> int:
    """Set curated weights from `hanlo<TAB>rime_key<TAB>weight<TAB>basis` rows.

    Every row must hit an existing (hanlo, rime_key) entry: a stale row fails
    the build instead of silently doing nothing. Weight 0 rows (removals) are
    skipped here: phrases are appended later, so `remove_overridden_entries`
    enforces them at Step 8b. Returns rows applied.
    """
    applied = 0
    index = {(e["hanlo"], e["rime_key"]): e for e in entries}
    for hanlo, key, weight in _weight_override_rows(path):
        if weight == 0:
            continue
        entry = index.get((hanlo, key))
        if entry is None:
            raise ValueError(f"weight_overrides: no dictionary entry {hanlo}\t{key}")
        entry["weight"] = weight
        applied += 1
    return applied


def remove_overridden_entries(entries: list[dict], path: Path | None) -> int:
    """Drop identities whose weight_overrides row says 0 (other readings stay).

    Runs on the assembled dictionary (Step 8b), after phrase and light-tone
    rows exist; a row matching nothing fails the build. Returns rows removed.
    """
    removals = {(hanlo, key) for hanlo, key, weight in _weight_override_rows(path) if weight == 0}
    present = {(e["hanlo"], e["rime_key"]) for e in entries}
    missing = removals - present
    if missing:
        raise ValueError(f"weight_overrides: no dictionary entry {sorted(missing)}")
    entries[:] = [e for e in entries if (e["hanlo"], e["rime_key"]) not in removals]
    return len(removals)


def _weight_override_rows(path: Path | None) -> list[tuple[str, str, int]]:
    if path is None or not path.exists():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) < 3:
            raise ValueError(f"weight_overrides: bad row {line!r}")
        rows.append((parts[0], parts[1], int(parts[2])))
    return rows


def apply_grammar_entries(entries: list[dict], path: Path | None) -> int:
    """Ensure curated `hanlo<TAB>rime_key<TAB>weight<TAB>basis` identities exist.

    An existing (hanlo, rime_key) entry is raised to `weight` (never lowered);
    a missing one is appended at `weight`. Runs at Step 8b, after phrase and
    light-tone rows exist, so it can outrank derived rows too; weight 0 rows
    rely on Step 9 (long-word invariant) for their final weight. Returns rows
    that changed the entry list (raised or appended).
    """
    if path is None or not path.exists():
        return 0
    index = {(e["hanlo"], e["rime_key"]): e for e in entries}
    changed = 0
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) < 3 or not parts[2].isdigit():
            raise ValueError(f"grammar_entries: bad row {line!r}")
        hanlo, key, weight = parts[0], parts[1], int(parts[2])
        entry = index.get((hanlo, key))
        if entry is None:
            entry = {"hanlo": hanlo, "rime_key": key, "weight": weight, "source": ""}
            entries.append(entry)
            index[(hanlo, key)] = entry
            changed += 1
        elif entry["weight"] < weight:
            entry["weight"] = weight
            changed += 1
    return changed


def learn_variant_char_maps(
    kipsutian_paths: list[Path] | None,
) -> tuple[dict[tuple[str, str], str], set[tuple[str, str, str]]]:
    """教典詞目 x 異用字 → 逐字映射佮整詞對.

    A word pair whose spellings differ in exactly one hanzi (both pure Han,
    one hanzi per syllable, more than one syllable) teaches a
    (variant char, syllable) -> recommended char map. A map is dropped when
    another pair recommends a different char for the same key, or when any
    教典 compound itself spells that syllable with the variant char (the
    variant is a legitimate spelling there, not a substitution).

    Returns:
        (char_maps, exact_pairs): char_maps maps (variant, syllable) to the
        recommended char; exact_pairs holds (rime_key, headword, variant)
        for every whole-word 異用字 pair.
    """
    recommendations: dict[tuple[str, str], str] = {}
    conflicts: set[tuple[str, str]] = set()
    moe_uses: set[tuple[str, str]] = set()
    exact_pairs: set[tuple[str, str, str]] = set()
    for path in kipsutian_paths or []:
        with open(path, encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                hanlo = clean_hanlo_text(row.get("漢字", ""))
                reading = row.get("羅馬字", "")
                if not hanlo or not reading or not _HAN_ONLY_RE.match(hanlo):
                    continue
                keys = []
                for reading_variant in reading.split("/"):
                    for kip in clean_kip_input(_clean_kipsutian_reading(reading_variant)):
                        keys.append(normalize_implicit_tone(kip).replace("-", " "))
                for key in keys:
                    syllables = key.split()
                    if len(syllables) > 1 and len(hanlo) == len(syllables):
                        moe_uses.update(zip(hanlo, syllables, strict=True))
                for variant in (row.get("異用字") or "").split("/"):
                    variant = clean_hanlo_text(variant)
                    if not variant or variant == hanlo:
                        continue
                    for key in keys:
                        exact_pairs.add((key, hanlo, variant))
                    syllables = key.split()
                    if len(syllables) < 2 or len(hanlo) != len(variant) or len(variant) != len(syllables):
                        continue
                    if not _HAN_ONLY_RE.match(variant):
                        continue
                    diff = [i for i in range(len(hanlo)) if hanlo[i] != variant[i]]
                    if len(diff) != 1:
                        continue
                    i = diff[0]
                    slot = (variant[i], syllables[i])
                    recommended = hanlo[i]
                    if slot in recommendations and recommendations[slot] != recommended:
                        conflicts.add(slot)
                    else:
                        recommendations[slot] = recommended
    char_maps = {
        slot: recommended
        for slot, recommended in recommendations.items()
        if slot not in conflicts and slot not in moe_uses and recommended != slot[0]
    }
    return char_maps, exact_pairs


def load_orthography_overrides(
    path: Path | None,
) -> tuple[dict[tuple[str, str], str], dict[tuple[str, str], set[str]]]:
    """Read reviewed decisions → (apply: (old, key) → new, deny: (old, key) → {new}).

    A deny row blocks only the rewrite to its own `new` spelling; a word may
    carry several denied targets, and any other rewrite (e.g. a valid 教典
    char map) still applies. Rejected as duplicates: a second `apply` for the
    same word (one recommended spelling), a repeated old→new decision.
    """
    apply: dict[tuple[str, str], str] = {}
    deny: dict[tuple[str, str], set[str]] = {}
    if path is None or not path.exists():
        return apply, deny
    with open(path, encoding="utf-8") as f:
        for line in f:
            if not line.strip() or line.startswith("#"):
                continue
            old, key, new, decision = line.rstrip("\n").split("\t")[:4]
            if apply.get((old, key)) == new or new in deny.get((old, key), ()):
                raise ValueError(f"{path}: duplicate decision for {old}→{new} [{key}]")
            if decision == "apply":
                if (old, key) in apply:
                    raise ValueError(f"{path}: duplicate apply for {old} [{key}]")
                apply[(old, key)] = new
            elif decision == "deny":
                deny.setdefault((old, key), set()).add(new)
            else:
                raise ValueError(f"{path}: unknown decision {decision!r} in {line!r}")
    return apply, deny


def load_attested_identities(paths: list[Path] | None) -> set[tuple[str, str]]:
    """(hanlo, single-spaced code) pairs seen in 教典-orthography parallel corpora."""
    attested: set[tuple[str, str]] = set()
    for path in paths or []:
        with open(path, encoding="utf-8") as f:
            for line in f:
                parts = line.rstrip("\n").split("\t")
                if len(parts) >= 3 and parts[2].isdigit() and int(parts[2]) > 0:
                    attested.add((parts[0], " ".join(parts[1].replace("-", " ").split())))
    return attested


def _recommended_spelling(hanlo: str, rime_key: str, char_maps: dict[tuple[str, str], str]) -> str | None:
    """Rewrite variant hanzi to their recommended chars; None if not applicable.

    Light-tone markers (`--`) are kept in place: the hanzi are aligned with
    the syllables of the code (`打鑼--的` ↔ `phah4 lo5  e5`).
    """
    syllables = rime_key.split()
    core = hanlo.replace("--", "")
    if len(syllables) < 2 or len(core) != len(syllables) or not _HAN_ONLY_RE.match(core):
        return None
    replaced = iter(char_maps.get((char, syllable), char) for char, syllable in zip(core, syllables, strict=True))
    result = "".join(next(replaced) if char != "-" else char for char in hanlo)
    return result if result != hanlo else None


# One syllable unit of a hanlo spelling: a hanzi, or a run of roman letters (mixed 漢羅 rows).
_SYLLABLE_UNIT_RE = re.compile(r"[\u3400-\u9fff\U00020000-\U0003ffff]|[A-Za-z\u00c0-\u024f\u0300-\u036f\u1e00-\u1eff]+")


def _particle_e_spelling(hanlo: str, rime_key: str) -> str | None:
    """「的」讀 e5 → 「ê」 (漢羅照 LKK: 助詞 ê 寫羅馬字, 「的」是華語寫法); None if none.

    Units (a hanzi, or a roman run in mixed rows like `tshuā路的`) must align
    one-to-one with the syllables of the code, so a 「的」 read tik4 (目的) is
    left alone and a row that cannot be aligned is never guessed at.
    """
    if "的" not in hanlo:
        return None
    syllables = rime_key.split()
    units = list(_SYLLABLE_UNIT_RE.finditer(hanlo))
    if len(units) != len(syllables):
        return None
    out = hanlo
    for unit, syllable in reversed(list(zip(units, syllables, strict=True))):
        if unit.group() == "的" and syllable == "e5":
            out = out[: unit.start()] + "ê" + out[unit.end() :]
    return out if out != hanlo else None


def apply_orthography(
    entries: list[dict],
    char_maps: dict[tuple[str, str], str],
    exact_pairs: set[tuple[str, str, str]],
    overrides: dict[tuple[str, str], str] | None = None,
    deny: dict[tuple[str, str], set[str]] | None = None,
    attested: set[tuple[str, str]] | None = None,
    applied: list[tuple[str, str, str]] | None = None,
) -> tuple[list[dict], int, int, int]:
    """推薦寫法排頭前 (詞身份不變: 舊寫法留做後選).

    * Exact 教典 異用字 pairs (multi-syllable): the headword outranks its
      variant at the same key (ties broken +1).
    * Reviewed overrides: `apply` rows add their spelling (any length);
      `deny` rows block only the rewrite to their own target spelling.
    * Char substitution: a multi-syllable non-教典 entry (light-tone rows
      included) whose spelling uses a variant char at a mapped syllable
      gains a recommended-spelling sibling at weight+1, or boosts an
      existing one above it.
    * Corpus guard: when the old spelling is attested in the 教典-
      orthography corpus and the new one is not, nothing changes — the
      corpus already shows the accepted spelling of that word.

    Returns:
        (entries, added, reranked, guarded). When `applied` is given, every
        (old, rime_key, recommended) pair now ranked recommended-first is
        appended to it (consumed by the web tools' converter build).
    """
    overrides = overrides or {}
    deny = deny or {}
    attested = attested or set()

    def guarded_out(old: str, new: str, key: str) -> bool:
        code = " ".join(key.split())
        return (old, code) in attested and (new, code) not in attested

    by_id = {(e["hanlo"], e["rime_key"]): e for e in entries}
    reranked = guarded = 0
    for key, headword, variant in sorted(exact_pairs):
        if len(key.split()) < 2 or headword in deny.get((variant, key), ()):
            continue
        head_entry = by_id.get((headword, key))
        variant_entry = by_id.get((variant, key))
        if head_entry is None or variant_entry is None:
            continue
        if guarded_out(variant, headword, key):
            guarded += 1
            continue
        if head_entry["weight"] <= variant_entry["weight"]:
            head_entry["weight"] = variant_entry["weight"] + 1
            reranked += 1
        if applied is not None:
            applied.append((variant, key, headword))
    # 教典主詞目袂使改做伊家己列的異用字 (某乜人 ↛ 某物人), 毋管讀音。
    listed_variants = {(headword, variant) for _key, headword, variant in exact_pairs}
    added = 0
    additions = []
    for entry in entries:
        hanlo, key = entry["hanlo"], entry["rime_key"]
        if (hanlo, key) in overrides:
            recommended = overrides[(hanlo, key)]
        elif entry.get("source") == "moe":
            continue
        else:
            recommended = _recommended_spelling(hanlo, key, char_maps)
        if recommended is None or recommended == hanlo or recommended in deny.get((hanlo, key), ()):
            continue
        if (hanlo, recommended) in listed_variants:
            continue
        if guarded_out(hanlo, recommended, key):
            guarded += 1
            continue
        existing = by_id.get((recommended, key))
        if existing is not None:
            if existing["weight"] <= entry["weight"]:
                existing["weight"] = entry["weight"] + 1
                reranked += 1
            if applied is not None:
                applied.append((hanlo, key, recommended))
            continue
        sibling = entry.copy()
        sibling["hanlo"] = recommended
        sibling["weight"] = entry["weight"] + 1
        by_id[(recommended, key)] = sibling
        additions.append(sibling)
        added += 1
        if applied is not None:
            applied.append((hanlo, key, recommended))
    entries.extend(additions)
    # 助詞 ê: 「的」(e5) 一律加「ê」寫法排頭前, 舊寫法留做後選。語料猶是寫「的」,
    # 所以免問 corpus guard (干焦 deny 擋會著)。
    additions = []
    for entry in entries:
        hanlo, key = entry["hanlo"], entry["rime_key"]
        recommended = _particle_e_spelling(hanlo, key)
        if recommended is None or recommended in deny.get((hanlo, key), ()):
            continue
        existing = by_id.get((recommended, key))
        if existing is not None:
            if existing["weight"] <= entry["weight"]:
                existing["weight"] = entry["weight"] + 1
                reranked += 1
        else:
            sibling = entry.copy()
            sibling["hanlo"] = recommended
            sibling["weight"] = entry["weight"] + 1
            by_id[(recommended, key)] = sibling
            additions.append(sibling)
            added += 1
        if applied is not None:
            applied.append((hanlo, key, recommended))
    entries.extend(additions)
    return entries, added, reranked, guarded


def source_name_from_filename(filename: str) -> str | None:
    """Extract the source name from a ChhoeTaigi CSV filename.

    Args:
        filename: CSV filename like "ChhoeTaigi_KamJitian.csv"

    Returns:
        Source name string or None if filename doesn't match any known CSV
    """
    for key, source in CSV_SOURCE_MAP.items():
        if key in filename:
            return source
    return None


def dedup_entries(entries: list[dict]) -> list[dict]:
    """Remove duplicate entries with same hanlo and rime_key.

    Args:
        entries: List of dictionary entries

    Returns:
        Deduplicated list
    """
    seen: set[tuple[str, str]] = set()
    result = []
    for entry in entries:
        key = (entry["hanlo"], entry["rime_key"])
        if key not in seen:
            seen.add(key)
            result.append(entry)
    return result


def write_rime_dict(entries: list[dict], output_path: Path) -> None:
    """Write dictionary entries to Rime dict.yaml format.

    Args:
        entries: List of dicts with keys: hanlo, rime_key, weight
        output_path: Path to write the dict.yaml file
    """
    with open(output_path, "w", encoding="utf-8") as f:
        f.write("---\n")
        f.write("name: phah_taibun\n")
        f.write('version: "1.0.1"\n')
        f.write("sort: by_weight\n")
        f.write("use_preset_vocabulary: false\n")
        f.write("...\n")
        for entry in entries:
            weight = entry.get("weight", 0)
            # Tabs and 3+ space runs are source noise; a single double
            # space encodes the light-tone marker and must survive.
            rime_key = entry["rime_key"].replace("\t", " ").strip()
            while "   " in rime_key:
                rime_key = rime_key.replace("   ", "  ")
            f.write(f"{entry['hanlo']}\t{rime_key}\t{weight}\n")


def convert_chhoetaigi(
    taihoa_paths: list[Path],
    output_path: Path,
    corpus_freq: dict[str, int] | None = None,
    identity_freq: dict[tuple[str, str], int] | None = None,
    generic_paths: list[tuple[Path, str]] | None = None,
    kipsutian_paths: list[Path] | None = None,
    weight_overrides_path: Path | None = None,
) -> None:
    """Convert ChhoeTaigi CSV files to Rime dict.yaml.

    Uses heuristic frequency weighting from build_frequency module.

    Args:
        taihoa_paths: Paths to 台華線頂 CSV files
        output_path: Path to write output dict.yaml
        corpus_freq: Optional merged corpus frequency dict (kip_input → count)
        identity_freq: Optional per-identity counts ((hanlo, kip_input) → count)
            from aligned parallel corpora; ranks same-code homophones
        generic_paths: Optional list of (path, source_name) tuples for additional CSVs
        kipsutian_paths: Optional KipSutian kautian.csv files to include in the main dictionary
        weight_overrides_path: Optional curated weights, applied before any derived step reads weights
    """
    try:
        from scripts.build_frequency import compute_weights, enforce_long_word_invariant
    except ModuleNotFoundError:
        from build_frequency import compute_weights, enforce_long_word_invariant

    try:
        from scripts.validate_dict import verify_poj_integrity
    except ModuleNotFoundError:
        from validate_dict import verify_poj_integrity

    all_entries = []
    for path in taihoa_paths:
        with open(path, encoding="utf-8-sig") as f:
            all_entries.extend(parse_taihoa_csv(f))
    for path, source_name in generic_paths or []:
        with open(path, encoding="utf-8-sig") as f:
            all_entries.extend(parse_generic_csv(f, source_name))
    for path in kipsutian_paths or []:
        with open(path, encoding="utf-8-sig") as f:
            all_entries.extend(parse_kipsutian_main_csv(f))

    before_count = len(all_entries)
    all_entries = [e for e in all_entries if has_word_content(e["hanlo"])]
    if len(all_entries) != before_count:
        print(f"Filtered {before_count - len(all_entries)} no-content entries")

    poj_errors = verify_poj_integrity(all_entries)
    if poj_errors:
        for error in poj_errors[:10]:
            print(f"  POJ INTEGRITY: {error}")
        raise SystemExit(f"TL→POJ integrity gate failed: {len(poj_errors)} errors")
    weighted = compute_weights(all_entries, corpus_freq=corpus_freq, identity_freq=identity_freq)
    weighted, raised = enforce_long_word_invariant(weighted)
    print(f"Long-word invariant raised {raised} entries")
    apply_weight_overrides(weighted, weight_overrides_path)
    write_rime_dict(weighted, output_path)


def normalize_dict_file(
    dict_path: Path,
    kipsutian_paths: list[Path] | None,
    identity_freq_paths: list[Path] | None = None,
    overrides_path: Path | None = OVERRIDES_PATH,
    pairs_out: Path | None = None,
    grammar_entries_path: Path | None = GRAMMAR_ENTRIES_PATH,
    weight_overrides_path: Path | None = None,
) -> tuple[int, int, int]:
    """Apply orthography normalization to an assembled dict.yaml in place.

    Runs AFTER derived-data steps (phrases, light-tone) so their generators
    keep seeing pre-normalization weights: build_phrases._pick_entry and
    build_lighttone_entries._top_weight_prefixes break near-ties, and a +1
    sibling would silently drop their output (89 phrase + 4 light-tone rows
    in the 0.12.0 cycle). Rows keep their identity; recommended spellings
    are added as siblings one weight above, exact 教典 pairs re-ranked.

    Returns:
        (added, reranked, guarded) — guarded counts rewrites skipped
        because the 教典-orthography corpus attests only the old spelling.
        `pairs_out` receives the sorted, de-duplicated `old<TAB>key<TAB>new`
        pairs now ranked recommended-first (docs/thak converter build input).
    """
    header: list[str] = []
    rows: list[tuple[str, str, str]] = []
    with open(dict_path, encoding="utf-8") as f:
        for line in f:
            stripped = line.rstrip("\n")
            if not rows and stripped.startswith(("---", "...", "name:", "version:", "sort:", "use_")):
                header.append(stripped)
                continue
            parts = stripped.split("\t")
            if len(parts) >= 3:
                rows.append((parts[0], parts[1], parts[2]))
            elif stripped:
                header.append(stripped)
    entries = [{"hanlo": h, "rime_key": k, "weight": int(w), "source": ""} for h, k, w in rows]
    remove_overridden_entries(entries, weight_overrides_path)
    apply_grammar_entries(entries, grammar_entries_path)
    char_maps, exact_pairs = learn_variant_char_maps(kipsutian_paths)
    overrides, deny = load_orthography_overrides(overrides_path)
    attested = load_attested_identities(identity_freq_paths)
    applied: list[tuple[str, str, str]] = []
    entries, added, reranked, guarded = apply_orthography(
        entries, char_maps, exact_pairs, overrides, deny, attested, applied
    )
    with open(dict_path, "w", encoding="utf-8") as f:
        f.write("\n".join(header) + "\n")
        for e in entries:
            f.write(f"{e['hanlo']}\t{e['rime_key']}\t{e['weight']}\n")
    if pairs_out is not None:
        with open(pairs_out, "w", encoding="utf-8") as f:
            for old, key, new in sorted(set(applied)):
                f.write(f"{old}\t{key}\t{new}\n")
    return added, reranked, guarded


def main(argv: list[str] | None = None) -> None:
    """CLI entry point for ChhoeTaigi dictionary conversion."""
    try:
        from scripts.build_frequency import load_corpus_frequencies, load_identity_frequencies
    except ModuleNotFoundError:
        from build_frequency import load_corpus_frequencies, load_identity_frequencies

    parser = argparse.ArgumentParser(description="Convert ChhoeTaigi CSV to Rime dict.yaml")
    parser.add_argument("--input", type=Path, required=False, help="Path to ChhoeTaigiDatabase directory")
    parser.add_argument("--output", type=Path, required=False, help="Output directory for dict.yaml files")
    parser.add_argument(
        "--normalize-dict",
        type=Path,
        default=None,
        help="Skip conversion; normalize an assembled dict.yaml in place (uses --kipsutian-csv, --identity-freq)",
    )
    parser.add_argument(
        "--pairs-out",
        type=Path,
        default=None,
        help="With --normalize-dict: write old<TAB>key<TAB>new recommended-spelling pairs (docs/thak build input)",
    )
    parser.add_argument(
        "--corpus-freq",
        type=Path,
        nargs="*",
        default=[],
        help="Paths to corpus frequency TSV files (word\\tcount)",
    )
    parser.add_argument(
        "--identity-freq",
        type=Path,
        nargs="*",
        default=[],
        help="Paths to identity frequency TSV files (hanlo\\tkip\\tcount)",
    )
    parser.add_argument(
        "--kipsutian-csv",
        type=Path,
        action="append",
        default=[],
        help="Path to KipSutian kautian.csv to include in the main dictionary",
    )
    parser.add_argument(
        "--weight-overrides",
        type=Path,
        default=None,
        help="Curated hanlo\\tkey\\tweight TSV (scripts/weight_overrides.tsv): weights after weighting; "
        "weight 0 rows are removed by --normalize-dict",
    )
    args = parser.parse_args(argv)

    if args.normalize_dict is not None:
        added, reranked, guarded = normalize_dict_file(
            args.normalize_dict,
            args.kipsutian_csv,
            args.identity_freq,
            pairs_out=args.pairs_out,
            weight_overrides_path=args.weight_overrides,
        )
        print(f"Orthography: {added} recommended spellings added, {reranked} re-ranked, {guarded} corpus-guarded")
        return
    if args.input is None or args.output is None:
        parser.error("--input and --output are required unless --normalize-dict is given")
    data_dir = args.input / "ChhoeTaigiDatabase"
    if not data_dir.exists():
        data_dir = args.input

    taihoa = data_dir / "ChhoeTaigi_TaihoaSoanntengTuichiautian.csv"
    taihoa_paths = [taihoa] if taihoa.exists() else []

    # Auto-discover additional CSVs; unmapped files (removed sources
    # iTaigi/TaioanSitbutMialui) are skipped by the map.
    known_special = {taihoa.name}
    generic_paths: list[tuple[Path, str]] = []
    for csv_path in sorted(data_dir.glob("ChhoeTaigi_*.csv")):
        if csv_path.name in known_special:
            continue
        source = source_name_from_filename(csv_path.name)
        if source is not None:
            generic_paths.append((csv_path, source))

    if not taihoa_paths and not generic_paths:
        print(f"Error: No CSV files found in {data_dir}", file=sys.stderr)
        sys.exit(1)

    # Merge corpus frequency files under canonical numeric TL keys, matching
    # dictionary readings. Sources spell readings as ASCII POJ (NMTL/Ungian:
    # chhin-chhiuN7), Unicode TL (KipSutian: tshin-tshiūnn) or numeric TL
    # with bare tone 1/4 ("in"). poj_to_tl leaves TL unchanged (diacritics
    # become digits), so one chain fits all. Only weighting is keyed this
    # way; phrase/light-tone miners keep reading the raw tables.
    corpus_freq: dict[str, int] | None = None
    if args.corpus_freq:
        corpus_freq = {}
        for freq_path in args.corpus_freq:
            freqs = load_corpus_frequencies(freq_path)
            for word, count in freqs.items():
                key = normalize_implicit_tone(poj_to_tl(word))
                corpus_freq[key] = corpus_freq.get(key, 0) + count

    identity_freq: dict[tuple[str, str], int] | None = None
    if args.identity_freq:
        identity_freq = {}
        for freq_path in args.identity_freq:
            freqs = load_identity_frequencies(freq_path)
            for identity, count in freqs.items():
                identity_freq[identity] = identity_freq.get(identity, 0) + count

    args.output.mkdir(parents=True, exist_ok=True)
    output_path = args.output / "phah_taibun.dict.yaml"
    convert_chhoetaigi(
        taihoa_paths,
        output_path,
        corpus_freq=corpus_freq,
        identity_freq=identity_freq,
        generic_paths=generic_paths,
        kipsutian_paths=args.kipsutian_csv,
        weight_overrides_path=args.weight_overrides,
    )
    print(f"Written: {output_path}")


if __name__ == "__main__":
    main()
