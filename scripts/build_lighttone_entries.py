# ruff: noqa: RUF003 - 台文原文佮規則用全形標點
"""Build light-tone (輕聲) dictionary entries from corpus frequency data.

Scans corpus frequency TSV files for words containing the light tone marker `--`,
reverse-looks up their hanzi from the existing dictionary, and outputs new
dictionary entries to append to phah_taibun.dict.yaml.
"""

import argparse
import json
import math
import re
import sys
import unicodedata
from pathlib import Path

try:
    from scripts.repair_bare_syllables import build_attestation
    from scripts.repair_bare_syllables import load_entries as _load_repair_entries
except ModuleNotFoundError:
    from repair_bare_syllables import build_attestation
    from repair_bare_syllables import load_entries as _load_repair_entries

_CJK = re.compile(r"[\u3400-\u9fff]")
_AH_FROM, _AH_TO = "啊", "矣"


def kip_to_rime_key(kip: str) -> str:
    """Convert kip_input to rime_key: -- becomes double space, - becomes single space.

    Args:
        kip: kip_input string (e.g., "tng2--lai5")

    Returns:
        rime_key string (e.g., "tng2  lai5")
    """
    result = kip.replace("--", "\x00")
    result = result.replace("-", " ")
    result = result.replace("\x00", "  ")
    return result


_TONE_DIGIT_RE = re.compile(r"[1-9]$")


def tone_bare_suffixes(rime_key: str, hanlo: str, attestation: dict) -> str | None:
    """Append the attested tone digit to a bare final particle syllable.

    Corpus light-tone particles carry no diacritic (kip `khi3--ah`), so the
    rime key would end with a bare token. Bare tokens create exact prism
    edges that shadow the abbrev edges digitless input relies on, and
    validate_dict fails the build on them. The digit comes only from
    character-level attestation in the existing dictionary (same policy as
    scripts/repair_bare_syllables.py); unattested entries are rejected
    (None) rather than guessed. The double-space `--` boundary encoding is
    preserved.
    """
    tokens = rime_key.split()
    if all(_TONE_DIGIT_RE.search(t) for t in tokens):
        return rime_key
    if any(not _TONE_DIGIT_RE.search(t) for t in tokens[:-1]):
        return None
    bare = tokens[-1]
    if _TONE_DIGIT_RE.search(bare) or not hanlo:
        return None
    hanzi = hanlo[-1]
    fix = attestation.get(hanzi, {}).get(bare)
    if not fix:
        return None
    return re.sub(rf"(?<!\S){re.escape(bare)}(?!\S)", fix, rime_key)


def unicode_tl_to_numeric(text: str) -> str:
    """Convert Unicode TL diacritics to numeric tone numbers.

    Decomposes text to NFD, replaces combining diacritical marks with tone
    numbers appended at the end of each syllable.

    Args:
        text: Text with TL diacritics (e.g., "lâi", "khí")

    Returns:
        Text with diacritics replaced by tone numbers (e.g., "lai5", "khi2")
    """
    if not text:
        return text

    diacritic_to_tone = {
        "\u0301": "2",  # acute accent -> tone 2
        "\u0300": "3",  # grave accent -> tone 3
        "\u0302": "5",  # circumflex -> tone 5
        "\u0304": "7",  # macron -> tone 7
        "\u030d": "8",  # vertical line above -> tone 8
    }

    decomposed = unicodedata.normalize("NFD", text)

    # Process syllable by syllable (split on hyphens to preserve structure)
    syllables = decomposed.split("-")
    result_syllables = []

    for syllable in syllables:
        tone = ""
        chars = []
        for ch in syllable:
            if ch in diacritic_to_tone:
                tone = diacritic_to_tone[ch]
            else:
                chars.append(ch)
        # Recompose the base characters and append tone number
        base = unicodedata.normalize("NFC", "".join(chars))
        result_syllables.append(base + tone)

    return "-".join(result_syllables)


def _rime_key_to_kip(rime_key: str) -> str:
    """Convert rime_key (space-separated) back to kip_input (hyphen-separated).

    Double space becomes `--`, single space becomes `-`.

    Args:
        rime_key: Rime key string (e.g., "tng2  lai5" or "tng2 lai5")

    Returns:
        kip_input string (e.g., "tng2--lai5" or "tng2-lai5")
    """
    # Replace double space with placeholder, then single space, then restore
    result = rime_key.replace("  ", "\x00")
    result = result.replace(" ", "-")
    result = result.replace("\x00", "--")
    return result


def load_dict(
    dict_path: Path,
) -> tuple[dict[str, set[str]], set[tuple[str, str]], dict[str, int], dict[tuple[str, str], int]]:
    """Load existing dictionary into lookup tables.

    Parses phah_taibun.dict.yaml, skipping the YAML header (lines until ``...``).

    Args:
        dict_path: Path to phah_taibun.dict.yaml

    Returns:
        Tuple of:
        - kip_to_hanlo: maps kip_input (with hyphens, no ``--``) to set of hanlo strings
        - existing_rimekeys: set of (hanlo, rime_key) tuples for dedup
        - kip_to_weight: maps kip_input (no ``--``) to its max dict weight
        - hanlo_weight: maps (kip_input, hanlo) to max weight for prefix ranking
    """
    kip_to_hanlo: dict[str, set[str]] = {}
    existing_rimekeys: set[tuple[str, str]] = set()
    kip_to_weight: dict[str, int] = {}
    hanlo_weight: dict[tuple[str, str], int] = {}

    in_header = True
    with open(dict_path, encoding="utf-8") as f:
        for line in f:
            if in_header:
                if line.strip() == "...":
                    in_header = False
                continue
            line = line.rstrip("\n")
            if not line:
                continue
            parts = line.split("\t")
            if len(parts) < 3:
                continue
            hanlo, rime_key, weight_str = parts[0], parts[1], parts[2]
            try:
                weight = int(weight_str)
            except ValueError:
                weight = 0

            existing_rimekeys.add((hanlo, rime_key))

            # Convert rime_key to kip_input for lookup
            kip = _rime_key_to_kip(rime_key)
            kip_lower = kip.lower()

            # Only index non-light-tone entries for whole-word lookup
            if "--" not in kip_lower:
                kip_to_hanlo.setdefault(kip_lower, set()).add(hanlo)
                # Track max weight per kip
                if kip_lower in kip_to_weight:
                    kip_to_weight[kip_lower] = max(kip_to_weight[kip_lower], weight)
                else:
                    kip_to_weight[kip_lower] = weight
                pair = (kip_lower, hanlo)
                if pair in hanlo_weight:
                    hanlo_weight[pair] = max(hanlo_weight[pair], weight)
                else:
                    hanlo_weight[pair] = weight

    return kip_to_hanlo, existing_rimekeys, kip_to_weight, hanlo_weight


def load_lighttone_rules(rules_path: Path) -> dict[str, str]:
    """Load lighttone_rules.json and build suffix_hanzi mapping.

    Converts TL diacritics to numeric tones and maps suffix kip to hanzi.

    Args:
        rules_path: Path to lighttone_rules.json

    Returns:
        Dict mapping suffix kip (e.g., "lai5") to hanzi (e.g., "來").
        For multi-syllable suffixes: "khi2-lai5" -> "起來".
    """
    with open(rules_path, encoding="utf-8") as f:
        rules = json.load(f)

    suffix_hanzi: dict[str, str] = {}
    for rule in rules:
        tl = rule["tl"]  # e.g., "--lâi" or "--khí-lâi"
        hanzi = rule["hanzi"]

        # Strip leading --
        suffix_tl = tl.lstrip("-")
        # Convert unicode diacritics to numeric tones
        suffix_kip = unicode_tl_to_numeric(suffix_tl).lower()

        # Only store first mapping for each suffix (avoid overwriting)
        if suffix_kip not in suffix_hanzi:
            suffix_hanzi[suffix_kip] = hanzi

    return suffix_hanzi


def collect_lighttone_words(freq_paths: list[Path]) -> dict[str, int]:
    """Collect light-tone words from corpus frequency TSV files.

    Reads each TSV, collects entries where kip_input contains ``--``,
    and merges frequencies across files.

    Args:
        freq_paths: List of paths to corpus frequency TSV files

    Returns:
        Dict mapping normalized kip_input to summed frequency count
    """
    merged: dict[str, int] = {}

    for freq_path in freq_paths:
        if not freq_path.exists():
            continue
        with open(freq_path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                parts = line.split("\t")
                if len(parts) < 2:
                    continue
                kip = parts[0].lower()
                if "--" not in kip:
                    continue
                # Skip entries that look malformed (trailing --, parentheses, etc.).
                # Three or more hyphens are a corpus em dash (lang5----iau2 人——要),
                # not a light-tone boundary.
                if kip.endswith("--") or "(" in kip or "---" in kip:
                    continue
                try:
                    count = int(parts[1])
                except ValueError:
                    continue
                merged[kip] = merged.get(kip, 0) + count

    return merged


def _count_syllables(kip_segment: str) -> int:
    """Count syllables in a kip segment (hyphen-separated).

    Args:
        kip_segment: A kip_input segment without ``--`` (e.g., "tng2" or "khi2-lai5")

    Returns:
        Number of syllables
    """
    if not kip_segment:
        return 0
    return len(kip_segment.split("-"))


def insert_lighttone_marker(hanlo: str, prefix_syllable_count: int) -> str:
    """Insert ``--`` into hanzi string at the correct syllable position.

    Args:
        hanlo: Han-Lo text without ``--`` (e.g., "轉來")
        prefix_syllable_count: Number of syllables before ``--`` (e.g., 1)

    Returns:
        Han-Lo text with ``--`` inserted (e.g., "轉--來")
    """
    # Walk through hanlo counting logical characters/syllables
    pos = 0
    char_count = 0
    in_roman = False

    for i, ch in enumerate(hanlo):
        cat = unicodedata.category(ch)
        if cat.startswith("Lo"):
            char_count += 1
            in_roman = False
            if char_count == prefix_syllable_count:
                pos = i + 1
                break
        elif ch in ("-", " "):
            if in_roman:
                in_roman = False
                if char_count == prefix_syllable_count:
                    pos = i
                    break
        elif cat.startswith("L") or cat.startswith("N") or cat.startswith("M"):
            if not in_roman:
                char_count += 1
                in_roman = True
        else:
            if in_roman:
                in_roman = False
                if char_count == prefix_syllable_count:
                    pos = i
                    break
    else:
        # Reached end of string
        if in_roman and char_count == prefix_syllable_count:
            pos = len(hanlo)

    if pos == 0 and prefix_syllable_count > 0:
        return hanlo  # Could not find position; return unchanged

    rest = hanlo[pos:]
    if rest.startswith("--"):
        return hanlo  # already marked there
    # The marker replaces a syllable separator (khí-lâi → khí--lâi), never
    # stacks on it (khí---lâi: 133 shipped rows before this fix).
    if rest[:1] in ("-", " "):
        rest = rest[1:]
    return hanlo[:pos] + "--" + rest


def compute_lighttone_weight(count: int) -> int:
    """Compute weight for a light-tone entry.

    Log-scale formula clamped to [300, 1500]. Emits the raw corpus weight
    without any parent knowledge: capping below the plain variant is owned
    solely by build_frequency.enforce_lighttone_cap, run over the assembled
    dictionary as the final build step (build_all Step 9/11b).

    Args:
        count: Corpus frequency count

    Returns:
        Computed weight (int)
    """
    raw = int(300 + math.log10(1 + count) * 150)
    return min(1500, max(300, raw))


def _lookup_segment_hanzi(
    kip_segment: str,
    kip_to_hanlo: dict[str, set[str]],
    suffix_hanzi: dict[str, str],
) -> str | None:
    """Look up hanzi for a single kip segment (after a -- boundary).

    Tries lighttone_rules first, then single-candidate dict lookup.

    Args:
        kip_segment: Kip segment (e.g., "lai5" or "khi2-lai5")
        kip_to_hanlo: Dict mapping kip to hanlo set
        suffix_hanzi: Dict mapping suffix kip to hanzi from rules

    Returns:
        Hanzi string or None if lookup fails
    """
    # Prefer lighttone_rules.json
    hz = suffix_hanzi.get(kip_segment)
    if hz is not None:
        return hz
    # Fallback: dict with exactly one candidate
    candidates = kip_to_hanlo.get(kip_segment, set())
    if len(candidates) == 1:
        return next(iter(candidates))
    return None


def _top_weight_prefixes(
    prefix_kip: str,
    candidates: set[str],
    hanlo_weight: dict[tuple[str, str], int] | None,
) -> set[str]:
    """Keep only candidates tied at the highest base weight.

    Without weight evidence the candidate set is returned unchanged.
    """
    if not hanlo_weight or not candidates:
        return candidates
    weighted = {hz: hanlo_weight.get((prefix_kip, hz)) for hz in candidates}
    known = {hz: w for hz, w in weighted.items() if w is not None}
    if not known:
        return candidates
    best = max(known.values())
    return {hz for hz, w in known.items() if w == best}


def reverse_lookup_hanzi(
    kip_input: str,
    kip_to_hanlo: dict[str, set[str]],
    suffix_hanzi: dict[str, str],
    hanlo_weight: dict[tuple[str, str], int] | None = None,
) -> list[str]:
    """Reverse-lookup hanzi for a light-tone kip_input.

    Tries whole-word match first, then syllable assembly.
    Handles entries with multiple ``--`` positions.

    Args:
        kip_input: Light-tone kip_input (e.g., "tng2--lai5" or "a--b--c")
        kip_to_hanlo: Dict mapping non-light-tone kip to hanlo set
        suffix_hanzi: Dict mapping suffix kip to hanzi
        hanlo_weight: Optional (kip, hanlo) → base-weight map. When given,
            syllable assembly keeps only the highest base-weight prefix so
            rare same-reading characters (佐 tso3) cannot tie the common
            one (做 tso3) at the K-invariant floor and hijack composition.

    Returns:
        List of hanlo strings with ``--`` inserted (e.g., ["轉--來"])
    """
    results = []

    # Split at --
    parts = kip_input.split("--")
    if len(parts) < 2 or any(not p for p in parts):
        return results

    if len(parts) == 2:
        prefix_kip = parts[0]
        suffix_kip = parts[1]
        prefix_syllable_count = _count_syllables(prefix_kip)

        # Strategy 1: Whole-word match
        whole_kip = prefix_kip + "-" + suffix_kip
        if whole_kip in kip_to_hanlo:
            for hanlo in sorted(kip_to_hanlo[whole_kip]):
                marked = insert_lighttone_marker(hanlo, prefix_syllable_count)
                if "--" in marked and marked != hanlo:
                    results.append(marked)

        if results:
            return results

        # Strategy 2: Syllable assembly
        prefix_hanzi_set = _top_weight_prefixes(
            prefix_kip,
            {hz for hz in kip_to_hanlo.get(prefix_kip, set()) if _CJK.search(hz)},
            hanlo_weight,
        )
        suffix_hz = _lookup_segment_hanzi(suffix_kip, kip_to_hanlo, suffix_hanzi)

        if prefix_hanzi_set and suffix_hz is not None:
            for prefix_hz in sorted(prefix_hanzi_set):
                assembled = prefix_hz + "--" + suffix_hz
                results.append(assembled)

        return results

    # Multiple -- positions: assemble each segment
    # parts[0] is prefix, parts[1:] are successive light-tone suffixes
    prefix_kip = parts[0]
    prefix_hanzi_set = kip_to_hanlo.get(prefix_kip, set())
    if not prefix_hanzi_set:
        return results

    suffix_parts = []
    for segment in parts[1:]:
        hz = _lookup_segment_hanzi(segment, kip_to_hanlo, suffix_hanzi)
        if hz is None:
            return results  # Can't resolve all segments
        suffix_parts.append(hz)
    prefix_hanzi_set = _top_weight_prefixes(prefix_kip, prefix_hanzi_set, hanlo_weight)

    for prefix_hz in sorted(prefix_hanzi_set):
        assembled = prefix_hz + "--" + "--".join(suffix_parts)
        results.append(assembled)

    return results


def build_lighttone_entries(
    dict_path: Path,
    rules_path: Path,
    freq_paths: list[Path],
) -> list[dict[str, str | int]]:
    """Build light-tone dictionary entries.

    Args:
        dict_path: Path to phah_taibun.dict.yaml
        rules_path: Path to lighttone_rules.json
        freq_paths: List of corpus frequency TSV paths

    Returns:
        List of dicts with keys: hanlo, rime_key, weight
    """
    kip_to_hanlo, existing_rimekeys, _kip_to_weight, hanlo_weight = load_dict(dict_path)
    suffix_hanzi = load_lighttone_rules(rules_path)
    lighttone_words = collect_lighttone_words(freq_paths)
    attestation = build_attestation(_load_repair_entries(dict_path))

    new_entries: list[dict[str, str | int]] = []
    rejected = 0
    seen: set[tuple[str, str]] = set()

    for kip_input, count in sorted(lighttone_words.items(), key=lambda x: -x[1]):
        hanlo_candidates = reverse_lookup_hanzi(kip_input, kip_to_hanlo, suffix_hanzi, hanlo_weight)

        if not hanlo_candidates:
            continue

        raw_key = kip_to_rime_key(kip_input)

        weight = compute_lighttone_weight(count)

        for hanlo in sorted(hanlo_candidates):
            # Corpus light-tone particles carry no diacritic: append the
            # attested digit (or reject) so codes never ship bare tokens.
            rime_key = tone_bare_suffixes(raw_key, hanlo, attestation)
            if rime_key is None:
                rejected += 1
                print(
                    f"[lighttone] rejected bare-code entry: {hanlo} <- {raw_key!r}",
                    file=sys.stderr,
                )
                continue
            key = (hanlo, rime_key)
            if key in existing_rimekeys or key in seen:
                continue
            seen.add(key)
            new_entries.append(
                {
                    "hanlo": hanlo,
                    "rime_key": rime_key,
                    "weight": weight,
                }
            )
            # 完成貌句尾 --ah 教典寫 矣；規則表第一个字是 啊（來--啊）。
            # 補一條 矣 的兄弟，權重 +1 排頭前，啊 猶原留做後選。
            if hanlo.endswith(_AH_FROM) and rime_key.split()[-1] == "ah4":
                sibling = hanlo[: -len(_AH_FROM)] + _AH_TO
                if (sibling, rime_key) not in existing_rimekeys and (sibling, rime_key) not in seen:
                    seen.add((sibling, rime_key))
                    new_entries.append({"hanlo": sibling, "rime_key": rime_key, "weight": weight + 1})
                # 連寫形 來矣（無 --）：拍 laiah 抑 lai ah 免靠 --，組句嘛免輸予 梨仔 之類模糊音。
                plain = (sibling.replace("--", ""), " ".join(rime_key.split()))
                if plain not in existing_rimekeys and plain not in seen:
                    seen.add(plain)
                    new_entries.append({"hanlo": plain[0], "rime_key": plain[1], "weight": weight + 1})

    return new_entries


def write_entries(entries: list[dict[str, str | int]], output_path: Path) -> None:
    """Write light-tone entries to a TSV file.

    Args:
        entries: List of dicts with keys: hanlo, rime_key, weight
        output_path: Path to output TSV file
    """
    with open(output_path, "w", encoding="utf-8") as f:
        for entry in entries:
            f.write(f"{entry['hanlo']}\t{entry['rime_key']}\t{entry['weight']}\n")


def main(argv: list[str] | None = None) -> None:
    """CLI entry point for building light-tone dictionary entries."""
    parser = argparse.ArgumentParser(description="Build light-tone dictionary entries from corpus frequency data")
    parser.add_argument("--dict", type=Path, required=True, help="Path to phah_taibun.dict.yaml")
    parser.add_argument("--rules", type=Path, required=True, help="Path to lighttone_rules.json")
    parser.add_argument(
        "--corpus-freq",
        type=Path,
        nargs="*",
        default=[],
        help="Corpus freq TSV files",
    )
    parser.add_argument("--output", type=Path, required=True, help="Output: entries to append")
    args = parser.parse_args(argv)

    entries = build_lighttone_entries(args.dict, args.rules, args.corpus_freq)
    write_entries(entries, args.output)
    print(f"Written {len(entries)} light-tone entries to {args.output}")


if __name__ == "__main__":
    main()
