# ruff: noqa: RUF001, RUF002
"""語料機率版的字典權重＋搭配表 (出貨的字典權重佮搭配表)。

出貨的字典權重壓甲真平 (中位數 7,000、上大 71,170), 搭配表的值是 ln(次數): 定定出現的
功能詞予算兩擺, 單字接單字 (我欲、佇咧) 根本無算 (weak_collocation_penalty)。這支改做
一般語言模型的分法, librime 佮 librime-octagram 攏免改:

  字典權重   P(詞) — 語料次數 (絕對折扣) ＋ 舊權重做無看過的詞的底
  搭配表     ln P(後詞開頭 | 前文) / P(後詞開頭) — 正的才收; 前文、開頭各 1-3 字
  方案       每詞仝一个固定懲罰 (PENALTY), 有搭配就加搭配表的值

語料的字先換做字典的推薦用字 (build_grammar.Respeller)。字對字的換法 (佮→甲、母→拇) 是
對一个詞對推出來的, 定定錯; 佇國教院訓練句 (照教育部用字寫) 內底, 新字愛比舊字捷用
RESPELL_RATIO 倍才會使用。教育部 700 字的異用字嘛照仝款檢查了後加入去。換袂了的
(佮／甲、矣／啊 仝音無仝詞), 靠照教育部用字寫的語料加重 STANDARD_WEIGHT 倍來分。

build_all.py 的尾步 (就地改 schema/)。欲比較參數, 對猶未轉過的字典寫去別位:
  uv run python scripts/build_language_weights.py --dict 舊字典 --data-dir data --output-dir /tmp/cand
  uv run python scripts/ranking_bench.py compare --schema-dir /tmp/cand …
"""

from __future__ import annotations

import argparse
import csv
import math
import re
import sys
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT)]

from scripts.build_grammar import (  # noqa: E402
    CONTEXT_CHARS,
    PAIR_SOURCES,
    Glued,
    Respeller,
    aligned_runs,
    article_runs,
    gram_image,
    grammar_keys,
    icorpus_runs,
    naer_pairs,
    portable_keys,
)
from scripts.convert_chhoetaigi import normalize_implicit_tone, unicode_tones_to_numeric  # noqa: E402
from scripts.extract_naer_freq import _aligned_words  # noqa: E402

DISCOUNT = 0.75  # 搭配次數的絕對折扣
UNIGRAM_DISCOUNT = 0.5
RESPELL_RATIO = 10
STANDARD_SOURCES = ("naer", "kautian", "textbook", "900leku")  # 照教育部用字寫的
STANDARD_WEIGHT = 12
WEIGHT_SCALE = 1e9  # P(詞) → 整數權重
PENALTY = -6.3  # 每詞固定懲罰
ENTRY_OFFSET = math.log(1e8)  # librime: 詞條分數 = ln(字典權重) - ln(1e8)
ATTESTED_MIN = 5  # 語料出現遮濟擺的仝音詞, 無看過的詞袂使贏
CURATED_NAME = "phah_taibun.curated.dict.yaml"  # data/ 內底: 轉換前的字典
MAX_HOMOPHONES = 30
_CJK = re.compile(r"[\u3400-\u9fff\U00020000-\U0003ffff]")

# 白話字文獻、楊允言、NMTL 用的寫法, 教育部寫做別字的仝一个詞 (國教院訓練句內底舊字 ≤ 1 擺)
CORPUS_VARIANTS = {
    ("給", "ka7"): "共",
    ("給", "hoo7"): "予",
    ("亦", "iah8"): "抑",
    ("亦", "ia7"): "也",
    ("在", "ti7"): "佇",
    ("得", "teh4"): "咧",
    ("此", "tsit4"): "這",
    ("此", "tsia1"): "遮",
    ("彼", "hia1"): "遐",
    ("爾", "li2"): "你",
    ("您", "lin2"): "恁",
    ("多", "tsue7"): "濟",
    ("欵", "khuan2"): "款",
    ("呌", "kio3"): "叫",
    ("冥", "mi5"): "暝",
    ("二", "nng7"): "兩",
}

MARKER = "# weights: corpus probability (scripts/build_language_weights.py)"

Pair = tuple[str, str]  # (字, 讀音)


class Word(str):
    """run 內底的詞, 紮讀音 (grammar_keys 看伊做普通字串)。"""

    reading: str


class GluedWord(Word, Glued):
    pass


def moe_variants(path: Path) -> dict[Pair, str]:
    """教育部 700 字: (異用字, 讀音) → 建議用字, 干焦字數、音節數攏仝的。"""
    out: dict[Pair, str] = {}
    with path.open(encoding="utf-8-sig") as fh:
        for row in csv.reader(fh):
            if len(row) < 7 or not row[0].isdigit():
                continue
            word = row[1].strip()
            for reading in filter(None, map(str.strip, re.split(r"[、,/]", f"{row[2]}、{row[3]}"))):
                numeric = normalize_implicit_tone(unicode_tones_to_numeric(reading))
                key = " ".join(filter(None, re.split(r"[-\s]+", numeric)))
                for variant in filter(None, map(str.strip, re.split(r"[、，,]", row[6]))):
                    if len(variant) == len(word) == len(key.split()):
                        out.setdefault((variant, key), word)
    return out


def char_usage(pairs: Iterable[tuple[str, str]]) -> Counter[Pair]:
    """(字, 音節) 佇照教育部用字寫的句內底的次數。"""
    usage: Counter[Pair] = Counter()
    for han, roman in pairs:
        for word, tl, _ in _aligned_words(han, roman) or ():
            usage.update(zip(word, filter(None, re.split(r"-+", tl)), strict=False))
    return usage


class UsageRespeller(Respeller):
    """字對字的換法愛有用例做證; pieces 回傳的詞紮讀音。"""

    def __init__(self, dict_pairs: set[Pair], ortho: dict[Pair, str], variants: dict[Pair, str], usage: Counter[Pair]):
        super().__init__(dict_pairs, ortho)

        def attested(slot: Pair, new: str) -> bool:
            before, after = usage[slot], usage[(new, slot[1])]
            return after >= RESPELL_RATIO * before

        single = {k: v for k, v in variants.items() if len(k[0]) == 1}
        self.char_map = {k: v for k, v in {**single, **self.char_map}.items() if attested(k, v)}
        self.ortho = {k: v for k, v in {**variants, **ortho}.items() if len(k[0]) > 1 or attested(k, v)}

    def pieces(self, han: str, tl: str) -> list[str] | None:
        found = super().pieces(han, tl)
        if found is None:
            return None
        syllables = tl.replace("-", " ").split()
        readings = [" ".join(syllables)] if len(found) == 1 else syllables
        out: list[str] = []
        for text, reading in zip(found, readings, strict=True):
            word = (GluedWord if isinstance(text, Glued) else Word)(text)
            word.reading = reading
            out.append(word)
        return out


@dataclass
class RunCounts:
    """詞界搭配的統計; 逐个來源會當有無仝的加重。"""

    keys: Counter[str] = field(default_factory=Counter)  # 前文接開頭
    contexts: Counter[str] = field(default_factory=Counter)
    openings: Counter[str] = field(default_factory=Counter)
    words: Counter[Pair] = field(default_factory=Counter)
    boundaries: int = 0

    def add(self, run: list[Word], weight: int = 1) -> None:
        text = ""
        for word in run:
            self.words[(str(word), word.reading)] += weight
            if text:
                self.boundaries += weight
                for c in range(1, min(CONTEXT_CHARS, len(text)) + 1):
                    self.contexts[text[-c:]] += weight
                for m in range(1, min(CONTEXT_CHARS, len(word)) + 1):
                    self.openings[word[:m]] += weight
            text += word
        for key, count in grammar_keys([run]).items():
            if not key.endswith("$"):
                self.keys[key] += weight * count


def collocation_values(counts: RunCounts, discount: float = DISCOUNT, min_count: int = 1) -> dict[str, float]:
    """搭配鍵 → ln [P(開頭 | 前文) / P(開頭)], 干焦留正的。

    仝一个鍵會當是無仝的切法 (甲|乙丙 佮 甲乙|丙), 期望次數是逐種切法相加。
    """
    values = {}
    for key, count in counts.keys.items():
        if count < min_count:
            continue
        expected = sum(counts.contexts[key[:c]] * counts.openings[key[c:]] for c in range(1, len(key)))
        value = math.log((count - discount) * counts.boundaries / expected)
        if value > 0:
            values[key] = value
    return values


def corpus_runs_by_source(data: Path, respell: Respeller) -> Iterator[tuple[int, list[Word]]]:
    """(來源加重, 詞 run): 來源照 build_grammar.corpus_runs 的次序。"""
    for run in icorpus_runs(data, respell):
        yield 1, list(run)
    for name, reader in PAIR_SOURCES.items():
        weight = STANDARD_WEIGHT if name in STANDARD_SOURCES else 1
        for han, roman in reader(data):
            for run in aligned_runs(han, roman, respell) or ():
                yield weight, list(run)
    for run in article_runs(ROOT, respell):
        yield STANDARD_WEIGHT, list(run)


def usage_respeller(data: Path, dict_path: Path) -> UsageRespeller:
    base = Respeller.from_files(dict_path, data / "orthography_pairs.tsv")
    return UsageRespeller(
        base.dict_pairs,
        base.ortho,
        {**moe_variants(data / "700iongji.csv"), **CORPUS_VARIANTS},
        char_usage(naer_pairs(data)),
    )


def build_candidate(
    data: Path, respell: Respeller, min_count: int = 1, with_sentences: bool = False
) -> tuple[RunCounts, dict[str, float], list[list[Pair]]]:
    """(語料統計, 搭配表值, 逐來源加重的詞 run): 字典權重佮搭配表攏對这个來。"""
    counts = RunCounts()
    sentences: list[list[Pair]] = []
    for weight, run in corpus_runs_by_source(data, respell):
        counts.add(run, weight)
        if with_sentences:
            sentences.extend([[(str(word), word.reading) for word in run]] * weight)
    # IMA 作家語料愛照頂面來源的詞頻斷詞, 所以排尾; 毋入 sentences (重排訓練另外切)
    if (data / "ima" / "data").is_dir():
        from scripts.extra_corpora import Lexicon, ima_runs

        for run in ima_runs(data, Lexicon(counts.words, respell)):
            counts.add(run)
    else:
        print(f"警告, 無 {data / 'ima' / 'data'}: 詞頻佮搭配表欠 IMA 語料 (download_resources.sh)", file=sys.stderr)
    return counts, portable_keys(collocation_values(counts, min_count=min_count)), sentences


def read_dict(path: Path) -> list[tuple[str, str, int]]:
    body = False
    entries = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not body:
            body = line == "..."
            continue
        parts = line.split("\t")
        if len(parts) >= 3 and not line.startswith("#"):
            entries.append((parts[0], " ".join(parts[1].split()), int(parts[2])))
    return entries


def curated_entries(path: Path) -> list[tuple[str, str, int]]:
    """讀猶未轉過的字典: 轉換對舊權重出發, 做兩擺結果會走精。"""
    if MARKER in path.read_text(encoding="utf-8").splitlines():
        raise SystemExit(f"錯誤, {path} 的權重已經是語料機率; 愛用 build_all.py 重做字典")
    return read_dict(path)


def curated_dict_path(dict_path: Path, data: Path) -> Path:
    """原本權重的字典 (網頁字典選詞、讀台文延伸詞照它)。

    dict_path 猶未轉就是伊家己; 轉過就用轉換時留佇 data/ 的副本。
    """
    if MARKER not in dict_path.read_text(encoding="utf-8").splitlines():
        return dict_path
    copy = data / CURATED_NAME
    keys = {entry[:2] for entry in read_dict(dict_path)}
    if not copy.exists() or {entry[:2] for entry in read_dict(copy)} != keys:
        raise SystemExit(f"錯誤, {copy} 無抑是佮 {dict_path} 對袂起來; 先跑 scripts/build_all.py")
    return copy


def composition_floor(syllables: list[str], best: dict[str, float]) -> float | None:
    """這串音拆做兩詞以上, 上好彼種愛偌大的權重才佮伊平 (整詞只罰一擺); 拆袂開是 None。"""
    scores = [0.0] + [-math.inf] * len(syllables)
    for end in range(1, len(syllables) + 1):
        for start in range(end):
            if end - start == len(syllables):
                continue
            weight = best.get(" ".join(syllables[start:end]))
            if weight:
                scores[end] = max(scores[end], scores[start] + math.log(weight) - ENTRY_OFFSET + PENALTY)
    if scores[-1] == -math.inf:
        return None
    return math.exp(scores[-1] - PENALTY + ENTRY_OFFSET)


def language_weights(
    entries: list[tuple[str, str, int]], counts: Counter[Pair], respell: Respeller | None = None
) -> list[int]:
    """逐个詞條的新權重 (佮 entries 仝順序)。

    語料無看過的漢字詞: 長詞不敗, 權重愛贏「拆做幾若个詞」(語料捌接的有搭配表加值,
    猶是會贏); 毋是推薦寫法的 (respell 會改字, 親像 無欲給) 佮輕聲詞條倒反壓佇拆法下跤。

    羅馬字詞條 (tsi̍t-ê) 語料算袂著: 綴仝讀音、舊權重拄好佇伊頂懸的漢字詞條, 比例照舊,
    予漢字佮羅馬字佇選單內底猶是相黏。
    """
    total = sum(counts.values())
    old_total = sum(weight for _, _, weight in entries)
    old_max = max(weight for _, _, weight in entries)
    floor = UNIGRAM_DISCOUNT * len(counts) / total

    def scaled(text: str, reading: str, weight: int) -> float:
        probability = max(counts[(text, reading)] - UNIGRAM_DISCOUNT, 0) / total + floor * weight / old_total
        return probability * WEIGHT_SCALE

    values = [scaled(*entry) for entry in entries]
    best: dict[str, float] = {}  # 讀音 → 上大的詞條權重
    attested: dict[str, float] = {}
    for (text, reading, _), value in zip(entries, values, strict=True):
        best[reading] = max(value, best.get(reading, 0))
        if counts[(text, reading)] >= ATTESTED_MIN:
            attested[reading] = max(value, attested.get(reading, 0))

    for i, (text, reading, weight) in enumerate(entries):
        syllables = reading.split()
        if counts[(text, reading)] or len(syllables) < 2 or not _CJK.search(text):
            continue
        composed = composition_floor(syllables, best)
        if composed is None:
            continue
        found = respell.pieces(text, "-".join(syllables)) if respell else None
        if "--" in text or (found is not None and "".join(found) != text):
            values[i] = min(values[i], composed / 2)
        else:
            boosted = composed * (1 + weight / old_max)
            values[i] = max(values[i], min(boosted, attested.get(reading, math.inf)))

    han: dict[str, list[tuple[int, float]]] = {}
    for (text, reading, weight), value in zip(entries, values, strict=True):
        if _CJK.search(text):
            han.setdefault(reading, []).append((weight, value))
    for i, (text, reading, weight) in enumerate(entries):
        if not _CJK.search(text):
            above = [pair for pair in han.get(reading, ()) if pair[0] >= weight]
            if above:
                old, new = min(above)
                values[i] = new * weight / old
    out = whole_weights(entries, values)
    # 輕聲詞條 (X--Y) 排佇本詞 (XY) 下跤 (build_frequency.enforce_lighttone_cap 仝款)
    plain = {(text, reading): value for (text, reading, _), value in zip(entries, out, strict=True) if "--" not in text}
    for i, (text, reading, _) in enumerate(entries):
        parent = plain.get((text.replace("--", ""), reading)) if "--" in text else None
        if parent is not None:
            out[i] = max(1, min(out[i], parent - 1))
    return out


def whole_weights(entries: list[tuple[str, str, int]], values: list[float]) -> list[int]:
    """取整數。語料無看過的詞權重干焦 1-40, 直接四捨五入會平手, 原本的順序就無去;
    仝一个讀音內底, 大小 (仝值看舊權重) 照舊愛分會出。
    """
    out = [0] * len(values)
    last: dict[str, tuple[tuple[float, int], int]] = {}
    for i in sorted(range(len(values)), key=lambda i: (values[i], entries[i][2])):
        reading = entries[i][1]
        key = (values[i], entries[i][2])
        whole = max(1, round(values[i]))
        if reading in last:
            previous_key, previous = last[reading]
            whole = previous if key == previous_key else max(whole, previous + 1)
        out[i] = whole
        last[reading] = (key, whole)
    return out


def rewrite_dict(source: Path, target: Path, counts: Counter[Pair], respell: Respeller | None = None) -> None:
    """字典換做語料機率的權重 (檔頭佮註解照舊)。"""
    lines = source.read_text(encoding="utf-8").splitlines()
    if MARKER in lines:
        raise SystemExit(f"錯誤, {source} 的權重已經是語料機率; 愛用 build_all.py 重做字典")
    lines.insert(lines.index("..."), MARKER)  # 檔頭愛對 --- 起
    start = lines.index("...") + 1
    slots, entries = [], []
    for i in range(start, len(lines)):
        parts = lines[i].split("\t")
        if len(parts) >= 3 and not lines[i].startswith("#"):
            slots.append(i)
            entries.append((parts[0], " ".join(parts[1].split()), int(parts[2])))
    weights = language_weights(entries, counts, respell)
    for i, weight in zip(slots, weights, strict=True):
        parts = lines[i].split("\t")
        parts[2] = str(weight)
        lines[i] = "\t".join(parts)
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> None:
    """build_all.py 的尾步: 就地改字典權重、寫搭配表。"""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data")
    parser.add_argument("--dict", type=Path, default=ROOT / "schema" / "phah_taibun.dict.yaml")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "schema")
    # 2: 搭配表 9 MB; 1 加的鍵大半干焦看過一擺
    parser.add_argument("--min-count", type=int, default=2, help="搭配出現較少擺的無愛 (檔案較細)")
    args = parser.parse_args(argv)

    respell = usage_respeller(args.data_dir, args.dict)
    counts, kept, _ = build_candidate(args.data_dir, respell, args.min_count)

    args.output_dir.mkdir(parents=True, exist_ok=True)
    target = args.output_dir / args.dict.name
    if target.resolve() == args.dict.resolve():  # 就地轉換: 原本權重留一份
        (args.data_dir / CURATED_NAME).write_bytes(args.dict.read_bytes())
    rewrite_dict(args.dict, target, counts.words, respell)
    # gram_image 存 ln(值)
    (args.output_dir / "phah_taibun.gram").write_bytes(gram_image({k: math.exp(v) for k, v in kept.items()}))
    print(f"{sum(counts.words.values())} 詞 (加重後), {len(kept)} 搭配鍵 -> {args.output_dir}", file=sys.stderr)


if __name__ == "__main__":
    main()
