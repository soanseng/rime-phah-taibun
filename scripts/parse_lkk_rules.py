"""Parse LKK 用字表 CSV into hanlo_rules.yaml.

Determines which words should output as Han characters vs romanization
in mixed Han-Lo writing, following LKK (李江却基金會) standards.
"""

import argparse
import csv
import sys
import unicodedata
from pathlib import Path
from typing import TextIO

import yaml


def _has_cjk(text: str) -> bool:
    """Check if text contains any CJK ideograph characters."""
    return any(unicodedata.category(ch).startswith("Lo") for ch in text)


def classify_hanlo_type(suggested_word: str) -> str:
    """Classify a word as 'han' (output Han characters) or 'lo' (output romanization).

    Args:
        suggested_word: The 建議用字 field from LKK table

    Returns:
        "han" if word contains CJK characters, "lo" otherwise
    """
    if _has_cjk(suggested_word):
        return "han"
    return "lo"


def parse_lkk_csv(csvfile: TextIO) -> list[dict]:
    """Parse LKK 用字表 CSV into structured rules.

    Args:
        csvfile: File-like object containing tab-separated LKK CSV

    Returns:
        List of dicts with keys: word, type (han/lo), kip, hoabun
    """
    rules = []
    # LKK CSV uses comma delimiter (downloaded from Google Sheets)
    # Sniff the dialect to auto-detect
    sample = csvfile.read(1024)
    csvfile.seek(0)
    delimiter = "\t" if "\t" in sample else ","
    reader = csv.DictReader(csvfile, delimiter=delimiter)
    for row in reader:
        word = row.get("建議用字", "").strip()
        kip_numeric = row.get("數字版音讀", "").strip()
        kip_unicode = row.get("音讀", "").strip()
        hoabun = row.get("對應華語", "").strip()
        if not word:
            continue
        rules.append(
            {
                "word": word,
                "type": classify_hanlo_type(word),
                "kip": kip_numeric or kip_unicode,
                "hoabun": hoabun,
            }
        )
    return rules


LKK_ROMAN_PATH = Path(__file__).with_name("lkk_roman_words.tsv")


def load_lkk_roman_words(path: Path) -> list[tuple[str, str, list[str], str]]:
    """Reviewed LKK roman words → [(roman, single-spaced key, same-word hanzi, scope)]."""
    rows = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            if not line.strip() or line.startswith("#"):
                continue
            roman, key, hanzi, scope = line.rstrip("\n").split("\t")[:4]
            if scope not in ("word", "char"):
                raise ValueError(f"{path}: unknown scope {scope!r} for {roman}")
            rows.append((roman, " ".join(key.split()), hanzi.split("/"), scope))
    return rows


def attach_lkk_hanji(rules: list[dict], rows: list[tuple[str, str, list[str], str]]) -> None:
    """Give each LKK lo rule its same-word hanzi as `hanji: key=漢/漢;key=漢` (+ `scope: char`).

    A row attaches to the lo rule spelled `roman` (or listing it among `a/b`
    variants). A row with no such rule raises: the table is reviewed data.
    """
    lo_rules = {}
    for rule in rules:
        if rule["type"] == "lo":
            for variant in rule["word"].split("/"):
                lo_rules.setdefault(variant, rule)
    for roman, key, hanzi, scope in rows:
        rule = lo_rules.get(roman)
        if rule is None:
            raise ValueError(f"lkk_roman_words: no LKK lo rule for {roman} [{key}]")
        part = f"{key.replace(' ', '-')}={'/'.join(hanzi)}"
        rule["hanji"] = f"{rule['hanji']};{part}" if rule.get("hanji") else part
        if scope == "char":
            rule["scope"] = "char"


def _moe_words(kautian_csv: Path) -> set[tuple[str, str]]:
    """教典 multi-syllable (hanzi, single-spaced numeric TL) words from the ChhoeTaigi CSV."""
    try:
        from scripts.convert_chhoetaigi import clean_kip_input, normalize_implicit_tone
    except ModuleNotFoundError:
        from convert_chhoetaigi import clean_kip_input, normalize_implicit_tone
    words = set()
    with open(kautian_csv, encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            spellings = [row["HanLoTaibunKip"], *row.get("KipDictHanjiTaibunOthers", "").replace("、", "/").split("/")]
            readings = [row["KipInput"], *row.get("KipInputOthers", "").split("/")]
            for reading in filter(None, readings):
                for kip in clean_kip_input(reading):
                    key = " ".join(normalize_implicit_tone(kip).replace("-", " ").split())
                    if len(key.split()) > 1:
                        words.update((han.strip(), key) for han in spellings if han.strip())
    return words


def attach_protected_compounds(
    rules: list[dict], rows: list[tuple[str, str, list[str], str]], kautian_csv: Path
) -> None:
    """`keep: 毋免=m7-bian2/毋知=m7-tsai1`: 教典 words holding an LKK word's hanzi at its reading.

    LKK 漢羅第一 romanizes an LKK word standing on its own (我欲去 → 我beh去); a
    lexicalized 教典 word containing it (毋免, 會曉) stays as the dictionary
    spells it. Words that are themselves listed LKK words are not kept. Each
    entry is a word identity (hanzi, reading): the same hanzi read otherwise
    is another word and is not kept.
    """
    listed = {(han, key) for _roman, key, hanzi, _scope in rows for han in hanzi}
    rule_of = {(han, key): roman for roman, key, hanzi, scope in rows if scope == "word" for han in hanzi}
    lo_rules = {variant: rule for rule in rules if rule["type"] == "lo" for variant in rule["word"].split("/")}
    keep: dict[str, set[str]] = {}
    for han, key in _moe_words(kautian_csv):
        syllables = key.split()
        if len(han) != len(syllables) or (han, key) in listed:
            continue
        for n in range(1, len(syllables)):
            for i in range(len(syllables) - n + 1):
                roman = rule_of.get((han[i : i + n], " ".join(syllables[i : i + n])))
                if roman:
                    keep.setdefault(roman, set()).add(f"{han}={key.replace(' ', '-')}")
    for roman, words in keep.items():
        lo_rules[roman]["keep"] = "/".join(sorted(words))


def write_hanlo_rules_yaml(rules: list[dict], output_path: Path) -> None:
    """Write hanlo classification rules to YAML.

    Args:
        rules: List of rule dicts
        output_path: Path to write hanlo_rules.yaml
    """
    data = {}
    for rule in rules:
        word = rule["word"]
        data[word] = {
            "type": rule["type"],
            "kip": rule["kip"],
            "hoabun": rule["hoabun"],
        }
        data[word].update({field: rule[field] for field in ("hanji", "scope", "keep") if field in rule})
    with open(output_path, "w", encoding="utf-8") as f:
        f.write("# hanlo_rules.yaml — LKK 漢羅分類表\n")
        f.write("# type: han = 輸出漢字, lo = 輸出羅馬字\n")
        f.write("# Generated by scripts/parse_lkk_rules.py\n\n")
        yaml.dump(data, f, allow_unicode=True, default_flow_style=False, sort_keys=False)


def main(argv: list[str] | None = None) -> None:
    """CLI entry point for LKK rules parsing."""
    parser = argparse.ArgumentParser(description="Parse LKK CSV to hanlo_rules.yaml")
    parser.add_argument("--input", type=Path, required=True, help="Path to lkk_yongji.csv")
    parser.add_argument("--output", type=Path, required=True, help="Output path for hanlo_rules.yaml")
    parser.add_argument(
        "--lkk-roman", type=Path, default=LKK_ROMAN_PATH, help="reviewed LKK roman words (same-word hanzi)"
    )
    parser.add_argument(
        "--kautian-csv", type=Path, help="ChhoeTaigi 教典 CSV: its words holding an LKK word stay whole"
    )
    args = parser.parse_args(argv)

    if not args.input.exists():
        print(f"Error: Input file not found: {args.input}", file=sys.stderr)
        sys.exit(1)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with open(args.input, encoding="utf-8") as f:
        rules = parse_lkk_csv(f)
    lkk_rows = load_lkk_roman_words(args.lkk_roman)
    attach_lkk_hanji(rules, lkk_rows)
    if args.kautian_csv:
        attach_protected_compounds(rules, lkk_rows, args.kautian_csv)
    write_hanlo_rules_yaml(rules, args.output)
    print(f"Written {len(rules)} rules to {args.output}")


if __name__ == "__main__":
    main()
