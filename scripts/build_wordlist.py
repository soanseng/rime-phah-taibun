"""Generate phah_taibun.wordlist for whole-sentence romanization.

The Lua layer segments sentence candidates into words for 全羅 output
(word spaces between words, hyphens inside). Multi-syllable Memory
dict_lookup and phrase-level reverse lookup are not functional on
current librime-lua, so the build pipeline ships a compact word→codes
table ("word\tcode|code...") that Lua loads lazily as one string.

The dictionary also holds corpus phrases (我欲, 去看, 真好: two words an
annotator wrote with a space). They help pick readings but are not words and
get no hyphen, so every reading of such a text is prefixed "~" and the Lua
segmenter skips it. Words vs phrases comes from the corpora's own word
boundaries (build_grammar.py --boundaries-out: word<TAB>joined<TAB>split):
a text is a phrase when the corpora write it across a boundary clearly more
often than as one hyphenated word. Texts the corpora never show stay words:
the dictionary writes them as one. A text a curated source writes as one
hyphenated word (curated_words.py: 教典, 學科術語, 地名, 台語台新詞, 增補詞庫)
is always a word: the editors' own spelling overrides what the corpora happen
to write (免驚 28 joined : 197 split).
"""

import argparse
import re
from pathlib import Path

try:
    from scripts.curated_words import read_joined_words
except ModuleNotFoundError:
    from curated_words import read_joined_words

_CJK_ONLY = re.compile(r"^[\u3400-\u9fff]+$")

# a text is a phrase when written split at least this many times, and this
# many times more often than hyphen-joined (是按怎 81 joined : 99 split is
# still a word; 我的 10 : 1484 is not)
PHRASE_MIN_SPLIT = 2
PHRASE_SPLIT_RATIO = 3


def read_phrases(boundaries_path: Path) -> set[str]:
    phrases = set()
    for line in boundaries_path.read_text(encoding="utf-8").splitlines():
        word, joined, split = line.split("\t")
        if int(split) >= PHRASE_MIN_SPLIT and int(split) > PHRASE_SPLIT_RATIO * int(joined):
            phrases.add(word)
    return phrases


def generate_wordlist(
    dict_path: Path,
    output_path: Path,
    boundaries_path: Path | None = None,
    joined_words: set[str] | None = None,
) -> int:
    """Extract pure-CJK words (one syllable per character) from a dict.yaml.

    Readings are listed heaviest first: toneless 全羅 typing takes the
    first reading the keys spell, i.e. the dictionary's leading one.
    Single characters are included so a sentence's leftover characters
    get a toned reading instead of the raw typed key.

    Args:
        dict_path: Assembled phah_taibun.dict.yaml
        output_path: Destination wordlist file
        boundaries_path: build_grammar.py --boundaries-out file; texts it shows
            to be phrases get "~" on every reading (None: every text a word)
        joined_words: texts that are always words (curated_words.py output)

    Returns:
        Number of unique words written
    """
    phrases = (read_phrases(boundaries_path) if boundaries_path else set()) - (joined_words or set())
    words: dict[str, dict[str, int]] = {}
    in_header = True
    for line in dict_path.read_text(encoding="utf-8").splitlines():
        if in_header:
            if line.strip() == "...":
                in_header = False
            continue
        parts = line.split("\t")
        if len(parts) < 2:
            continue
        word, code = parts[0], parts[1]
        if "--" in word:
            continue
        if not _CJK_ONLY.match(word):
            continue
        tokens = code.split()
        if len(tokens) != len(word):
            continue
        weight = int(parts[2]) if len(parts) > 2 and parts[2].strip().isdigit() else 0
        readings = words.setdefault(word, {})
        reading = " ".join(tokens)
        readings[reading] = max(weight, readings.get(reading, 0))

    with open(output_path, "w", encoding="utf-8") as f:
        for word in sorted(words):
            readings = "|".join(sorted(words[word], key=lambda r: (-words[word][r], r)))
            if word in phrases:
                readings = "|".join("~" + r for r in readings.split("|"))
            f.write(f"{word}\t{readings}\n")
    return len(words)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dict", type=Path, required=True, help="Assembled dict.yaml")
    parser.add_argument("--output", type=Path, required=True, help="Output wordlist path")
    parser.add_argument("--boundaries", type=Path, help="build_grammar.py --boundaries-out file (word/phrase evidence)")
    parser.add_argument("--joined-words", type=Path, help="curated_words.py output: texts that are always words")
    args = parser.parse_args(argv)
    joined = read_joined_words(args.joined_words) if args.joined_words else None
    count = generate_wordlist(args.dict, args.output, args.boundaries, joined)
    print(f"Written: {args.output} ({count} words)")


if __name__ == "__main__":
    main()
