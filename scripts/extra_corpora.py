# ruff: noqa: RUF001
"""IMA Taiwan Tongues 台語作家語料 (漢字佮漢羅) 予字典詞頻佮搭配表加統計 (build_language_weights)。

資料: data/ima/data/*/*.json (HF IMA-Taiwan/ima-taiwanese-corpus-merged, 愛先申請; download_resources.sh)。
授權: CC BY-NC 4.0 (https://tt.ima.org.tw/license.html); 非商用, 標作者佮出處。
本專案非商用; 干焦出貨統計次數佮打分模型, 毋出貨原文。

  重排訓練用的短句 (毋入 repo):
  uv run python scripts/extra_corpora.py data ima.txt
  (用進前照 distill_nbest.py --clean-synthetic 濾掉 held-out 仝款句)

干焦收有把握的詞: 羅馬字照 LKK 羅馬字表, 抑是仝讀音的漢字詞佇既有語料佔九成以上;
漢字段照字典詞 (unigram Viterbi) 切。認袂出的所在就斷 run, 毋臆。
"""

from __future__ import annotations

import csv
import json
import math
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from collections.abc import Iterator
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent.parent)]

from scripts.build_grammar import Respeller, poj_line_to_tl  # noqa: E402
from scripts.build_language_weights import Word  # noqa: E402
from scripts.convert_chhoetaigi import normalize_implicit_tone, unicode_tones_to_numeric  # noqa: E402

LKK_WORDS = Path(__file__).resolve().parent / "lkk_roman_words.tsv"
DOMINANT = 0.9
MAX_WORD = 4

HAN = r"\u3400-\u9fff\U00020000-\U0003ffff"
_LATIN = r"A-Za-z\u00c0-\u024f\u1e00-\u1eff\u0300-\u036f\u207f\u00b7"
_TOKEN = re.compile(rf"[{HAN}]+|[{_LATIN}][{_LATIN}\-]*")
_PUNCT = re.compile(r"[。！？!?，、；：,;:.\n()（）「」『』《》〈〉\"“”…—\[\]]+")


def reading_key(token: str) -> str | None:
    """POJ/TL 詞 (Unicode 調號) → 'gua2 beh4'; 毋是台語拼音就 None。"""
    text = unicodedata.normalize("NFC", token.strip("-").lower()).replace("--", "-")
    if not text:
        return None
    numeric = unicode_tones_to_numeric(poj_line_to_tl(text))
    syllables = [normalize_implicit_tone(s) for s in re.split(r"[-\s]+", numeric) if s]
    if not syllables or not all(re.fullmatch(r"[a-z]+[1-9]", s) for s in syllables):
        return None
    return " ".join(syllables)


class Lexicon:
    """既有語料的詞頻決定: 讀音 → 漢字、漢字段 → 詞。"""

    def __init__(self, counts: Counter[tuple[str, str]], respell: Respeller, lkk: Path = LKK_WORDS):
        self.total = sum(counts.values())
        readings: dict[str, Counter[str]] = defaultdict(Counter)
        words: dict[str, Counter[str]] = defaultdict(Counter)
        for (text, key), n in counts.items():
            if re.fullmatch(f"[{HAN}]+", text):
                readings[key][text] += n
                words[text][key] += n
        self.by_reading = {}
        for key, texts in readings.items():
            text, n = texts.most_common(1)[0]
            if n >= DOMINANT * texts.total():
                self.by_reading[key] = text
        # LKK 羅馬字詞: 作者寫羅馬字的就是伊
        with lkk.open(encoding="utf-8") as fh:
            for row in csv.reader(fh, delimiter="\t"):
                if len(row) >= 3 and not row[0].startswith("#"):
                    key = row[1]
                    found = next((h for h in row[2].split("/") if (h, key) in respell.dict_pairs), None)
                    if found:
                        self.by_reading[key] = found
        self.words = {text: keys.most_common(1)[0] for text, keys in words.items() if len(text) <= MAX_WORD}

    def segment(self, han: str) -> list[Word | None]:
        """unigram Viterbi; 認袂出的字是 None。"""
        best: list[tuple[float, list[Word | None]]] = [(0.0, [])]
        unknown = math.log(0.01 / self.total)
        for end in range(1, len(han) + 1):
            options = [(best[end - 1][0] + unknown, [*best[end - 1][1], None])]
            for start in range(max(0, end - MAX_WORD), end):
                found = self.words.get(han[start:end])
                if found:
                    word = Word(han[start:end])
                    word.reading = found[0]
                    score = best[start][0] + math.log(found[1] / self.total)
                    options.append((score, [*best[start][1], word]))
            best.append(max(options, key=lambda item: item[0]))
        return best[-1][1]

    def runs(self, sentence: str) -> Iterator[list[Word]]:
        """一个無標點的句 → 連紲認會出的詞 (≥2 詞)。"""
        items: list[Word | None] = []
        for token in _TOKEN.findall(sentence):
            if re.match(f"[{HAN}]", token):
                items.extend(self.segment(token))
                continue
            key = reading_key(token)
            text = self.by_reading.get(key) if key else None
            word = None
            if text:
                word = Word(text)
                word.reading = key
            items.append(word)
        run: list[Word] = []
        for item in [*items, None]:
            if item is not None:
                run.append(item)
                continue
            if len(run) > 1:
                yield run
            run = []


def ima_sentences(data: Path) -> Iterator[str]:
    seen: set[str] = set()
    for path in sorted((data / "ima" / "data").glob("*/*.json*")):
        raw = path.read_text(encoding="utf-8")
        try:
            rows = json.loads(raw)
        except json.JSONDecodeError:
            rows = [json.loads(line) for line in raw.splitlines() if line.strip()]
        for row in rows:
            for part in _PUNCT.split(row.get("text", "") if isinstance(row, dict) else ""):
                part = part.strip()
                if part and part not in seen:
                    seen.add(part)
                    yield part


def ima_runs(data: Path, lexicon: Lexicon) -> Iterator[list[Word]]:
    for sentence in ima_sentences(data):
        yield from lexicon.runs(sentence)


def main() -> None:
    data, out = Path(sys.argv[1]), Path(sys.argv[2])
    lines = [s for s in ima_sentences(data) if re.fullmatch(f"[{HAN}]{{3,24}}", s)]
    out.write_text("".join(line + "\n" for line in lines), encoding="utf-8")
    print(f"IMA 短句 {len(lines)}")


if __name__ == "__main__":
    main()
