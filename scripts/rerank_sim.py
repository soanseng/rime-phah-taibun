# ruff: noqa: RUF002
"""離線 N-best 重排模擬 (docs/0c-architecture-for-taigi.md §6 第 2 階段): 干焦佇電腦內底做, 毋進產品。

國教院 held-out 的句, 用「引擎分數」(字典權重＋搭配表, 佇 librime 佮 librime-octagram 走的分數)
揀出前 32 名整句, 閣用另外一个模型重排, 看頭名會變按怎:

  engine   引擎分數的头名 (重排進前)
  oracle   金標佇前 32 名的比例 (重排的上限)
  rerank   引擎分數 ＋ w × 模型 log P 揀頭名; 修正／錯誤覆寫是對 engine 講的

模型:
  char    字元三元語言模型 (§6 第 2 階段指定的「細个字元語言模型」), 平滑佮語料佮 tri 仝款
  tri     詞級三元語言模型 (詞的文字＋讀音), 絕對折扣內插。訓練語料佮候選字典仝一批
          (build_language_weights; 國教院 held-out 無入去)
  scores  別台機器產生的逐候選分數 (JSONL: {"id": …, "scores": {"候選文字": log P}})

  uv run python scripts/rerank_sim.py --data-dir data --model char
  uv run python scripts/rerank_sim.py --data-dir data --model scores:llm.jsonl
"""

from __future__ import annotations

import argparse
import json
import math
import os
import pickle
import sys
import tempfile
from collections import Counter, defaultdict
from itertools import pairwise
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT)]

from scripts.build_language_weights import (  # noqa: E402
    DISCOUNT,
    MAX_HOMOPHONES,
    PENALTY,
    UNIGRAM_DISCOUNT,
    build_candidate,
    curated_entries,
    language_weights,
    usage_respeller,
)
from scripts.extract_naer_freq import read_xlsx_rows  # noqa: E402
from scripts.ranking_bench import Item, make_items, net_gain, same_hanlo  # noqa: E402

NBEST = 32
BEAM = 96
MAX_SPAN = 8
Pair = tuple[str, str]  # (詞的文字, 讀音)
Path_ = tuple[Pair, ...]
Weights = (0.03, 0.1, 0.3, 1.0, 3.0)  # 試的融合係數 w (引擎分數是 ln 尺度)


def strip_tone(syllable: str) -> str:
    return syllable.rstrip("0123456789")


def typed_keys(reading: str) -> list[tuple[str, ...]]:
    """讀音 → 使用者可能拍的免調鍵 (phah_taibun speller algebra 的 derive)。"""
    base = tuple(strip_tone(s) for s in reading.split())
    keys = {base}
    for i, syllable in enumerate(base):
        for variant in (
            syllable[:-1] if syllable.endswith("h") else None,
            "l" + syllable[1:] if syllable.startswith("j") else None,
            syllable.replace("nng", "ng") if "nng" in syllable else None,
        ):
            if variant:
                keys.add((*base[:i], variant, *base[i + 1 :]))
    return list(keys)


def read_dict(path: Path) -> list[tuple[str, str, int]]:
    body = False
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not body:
            body = line == "..."
            continue
        parts = line.split("\t")
        if len(parts) >= 3 and not line.startswith("#"):
            out.append((parts[0], " ".join(parts[1].split()), int(parts[2])))
    return out


class Engine:
    """librime 字典 ＋ octagram 搭配表的分數: ln(權重) + 最好的搭配值 (無搭配 = PENALTY)。"""

    def __init__(self, index: dict[tuple[str, ...], list[tuple[float, Pair]]], gram: dict[str, float]):
        self.index = index
        self.gram = gram

    def score(self, context: str, text: str) -> float:
        best = PENALTY
        for c in range(1, min(3, len(context)) + 1):
            prefix = context[-c:]
            for m in range(1, min(3, len(text)) + 1):
                value = self.gram.get(prefix + text[:m])
                if value is not None and value > best:
                    best = value
        return best

    def nbest(self, syllables: list[str]) -> list[tuple[float, Path_]]:
        """涵蓋全部輸入的整句, 由重到輕 (逐詞有引擎揀的讀音, 含聲調)。"""
        n = len(syllables)
        # 位置 → 尾字 → (分數, 詞序列), 干焦留上好的幾條
        states: list[dict[str, list[tuple[float, Path_]]]] = [{} for _ in range(n + 1)]
        states[0][""] = [(0.0, ())]
        for i in range(n):
            if not states[i]:
                continue
            current = sorted((x for lines in states[i].values() for x in lines), key=lambda x: -x[0])[:BEAM]
            for j in range(i + 1, min(n, i + MAX_SPAN) + 1):
                entries = self.index.get(tuple(syllables[i:j]))
                if not entries:
                    continue
                for weight, pair in entries:
                    cache = {}
                    for before, path in current:
                        context = "".join(p[0] for p in path[-3:])[-3:]  # octagram 看前文尾 3 字
                        if context not in cache:
                            cache[context] = weight + self.score(context, pair[0])
                        lines = states[j].setdefault((context + pair[0])[-3:], [])
                        lines.append((before + cache[context], (*path, pair)))
                        if len(lines) > 2 * NBEST:
                            lines.sort(key=lambda x: -x[0])
                            del lines[2 * NBEST :]
        final = sorted((x for lines in states[n].values() for x in lines), key=lambda x: -x[0])
        out, seen = [], set()
        for total, path in final:
            text = "".join(p[0] for p in path)
            if text not in seen:
                seen.add(text)
                out.append((total, path))
                if len(out) >= NBEST:
                    break
        return out


def build_engine(data: Path, dict_path: Path, min_count: int) -> tuple[Engine, Counter[Pair]]:
    respell = usage_respeller(data, dict_path)
    counts, kept, _ = build_candidate(data, respell, min_count)
    gram = {key: math.log(value) for key, value in kept.items()}
    entries = curated_entries(dict_path)
    index: dict[tuple[str, ...], list[tuple[float, Pair]]] = defaultdict(list)
    weights = language_weights(entries, counts.words, respell)
    # librime 逐个詞扣 ln(字典總權重); 無扣就會偏愛切較碎的句
    total = math.log(sum(weights))
    for (text, reading, _), weight in zip(entries, weights, strict=True):
        if len(reading.split()) > MAX_SPAN:
            continue
        for key in typed_keys(reading):
            index[key].append((math.log(weight) - total, (text, reading)))
    for key in index:
        index[key].sort(key=lambda e: -e[0])
        # max_homophones 是逐个「有調讀音」算的, 毋是逐个免調鍵
        taken: Counter[str] = Counter()
        kept_entries = []
        for entry in index[key]:
            reading = entry[1][1]
            if taken[reading] < MAX_HOMOPHONES:
                taken[reading] += 1
                kept_entries.append(entry)
        index[key] = kept_entries
    return Engine(index, gram), counts.words


class Trigram:
    """P(詞 | 前兩詞), 詞 = (文字, 讀音); 絕對折扣內插, 無看過的詞用辭典舊權重做底。"""

    BOS: Pair = ("<s>", "")
    EOS: Pair = ("</s>", "")
    P_EOS = 0.05  # </s> 的 unigram 機率 (語料無法對句尾公平估)

    def __init__(self, sentences, old_weights: dict[Pair, int]):
        self.uni: Counter[Pair] = Counter()
        self.bi: Counter[tuple[Pair, Pair]] = Counter()
        self.tri: Counter[tuple[Pair, Pair, Pair]] = Counter()
        for words in sentences:
            line = [self.BOS, self.BOS, *words, self.EOS]
            self.uni.update(words)
            self.bi.update(pairwise(line))
            self.tri.update(zip(line[:-2], line[1:-1], line[2:], strict=True))
        self.total = sum(self.uni.values())
        self.left1: Counter[Pair] = Counter()
        self.left2: Counter[tuple[Pair, Pair]] = Counter()
        for a, _ in self.bi:
            self.left1[a] += 1
        for a, b, _ in self.tri:
            self.left2[(a, b)] += 1
        self.floor_total = sum(old_weights.values())
        self.floor = old_weights

    def p1(self, word: Pair) -> float:
        if word == self.EOS:
            return self.P_EOS
        back = UNIGRAM_DISCOUNT * len(self.uni) / self.total
        return (
            max(self.uni.get(word, 0) - UNIGRAM_DISCOUNT, 0) / self.total
            + back * self.floor.get(word, 1) / self.floor_total
        )

    def p2(self, a: Pair, word: Pair) -> float:
        p = self.p1(word)
        count = self.uni[a]
        if not count:
            return p
        return max(self.bi.get((a, word), 0) - DISCOUNT, 0) / count + DISCOUNT * self.left1[a] / count * p

    def log_p(self, words: list[Pair]) -> float:
        line = [self.BOS, self.BOS, *words, self.EOS]
        total = 0.0
        for a, b, c in zip(line[:-2], line[1:-1], line[2:], strict=True):
            p = self.p2(b, c)
            count = self.bi.get((a, b), 0)
            if count:
                seen = max(self.tri.get((a, b, c), 0) - DISCOUNT, 0) / count
                p = seen + DISCOUNT * self.left2[(a, b)] / count * p
            total += math.log(p)
        return total


def chars(path: Path_) -> list[Pair]:
    """詞序列 → 逐字 token (字元模型無分詞界、讀音)。"""
    return [(ch, "") for text, _ in path for ch in text]


def fit_model(args):
    """(整句 → log P, (漢字, 讀音) → 詞序列): 照 args.model 訓練字元抑是詞三元模型。"""
    respell = usage_respeller(args.data_dir, args.dict)
    _, _, sentences = build_candidate(args.data_dir, respell, args.min_count, with_sentences=True)
    floor = {(t, r): w for t, r, w in read_dict(args.dict)}
    if args.model == "tri":
        words = Trigram(sentences, floor)
        return lambda path: words.log_p(list(path)), lambda text, code: segment(text, code, words.uni, words.total)
    char_floor: Counter[Pair] = Counter()
    for (text, _), weight in floor.items():
        for ch in text:
            char_floor[(ch, "")] += weight
    model = Trigram([chars(words) for words in sentences], char_floor)
    return lambda path: model.log_p(chars(path)), lambda text, code: ((text, code),)


def _load_pickle(path: Path):
    with path.open("rb") as fh:
        return pickle.load(fh)  # 家己產生的暫存檔


def decode_all(engine: Engine, items: list[Item], cache: Path) -> dict[str, list[tuple[float, Path_]]]:
    """逐句的前 32 名 (fork 平行; 結果照輸入順序, 會使重現)。"""
    if cache.exists():
        return _load_pickle(cache)
    jobs = os.cpu_count() or 1
    results: dict[str, list[tuple[float, Path_]]] = {}
    with tempfile.TemporaryDirectory() as tmp:
        pids = []
        for k in range(jobs):
            pid = os.fork()
            if pid == 0:  # pragma: no cover - 子程序
                status = 1
                try:
                    with (Path(tmp) / str(k)).open("wb") as fh:
                        pickle.dump(_decode_chunk((engine, items[k::jobs])), fh)
                    status = 0
                finally:
                    os._exit(status)
            pids.append(pid)
        for k, pid in enumerate(pids):
            if os.waitpid(pid, 0)[1]:
                sys.exit("解碼子程序失敗")
            results.update(dict(_load_pickle(Path(tmp) / str(k))))
    cache.parent.mkdir(parents=True, exist_ok=True)
    with cache.open("wb") as fh:
        pickle.dump(results, fh, protocol=pickle.HIGHEST_PROTOCOL)
    return results


def _decode_chunk(job) -> list[tuple[str, list[tuple[float, Path_]]]]:
    engine, items = job
    return [(i.item_id, engine.nbest([strip_tone(s) for s in i.row.syllables])) for i in items]


def rank_of(item: Item, path: Path_) -> bool:
    return same_hanlo("".join(p[0] for p in path), item.row)


def report(items: list[Item], base: dict[str, bool], top: dict[str, Path_], label: str) -> dict[str, float]:
    after = {i.item_id: rank_of(i, top[i.item_id]) for i in items}
    gain = net_gain(items, base, after, "clause")
    print(
        f"{label}\t頭名 {100 * sum(after.values()) / len(items):.1f}%\t修正 {gain['fixes']}\t"
        f"錯誤覆寫 {gain['breaks']}\t淨增益 {gain['net_pp']:+.2f} pp [{gain['low']:+.2f}, {gain['high']:+.2f}]"
    )
    return gain


def export(items: list[Item], paths: dict[str, list[tuple[float, Path_]]], out: Path) -> None:
    """前 32 名寫 JSONL, 予別台機器的模型打分 (分數檔照仝一个 id 對轉來)。"""
    with out.open("w", encoding="utf-8") as fh:
        for i in items:
            cands = [
                {"text": "".join(p[0] for p in path), "score": round(total, 4)} for total, path in paths[i.item_id]
            ]
            fh.write(
                json.dumps(
                    {
                        "id": i.item_id,
                        "group": i.group,
                        "context": i.context,
                        "keys": i.keys,
                        "cands": cands,
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )


def aligned(text: str, code: str) -> bool:
    """逐字對逐音節 (全漢字的候選)。"""
    return len(text) == len(code.split()) and not any(ch.isascii() for ch in text)


def segment(text: str, code: str, unigram: Counter[Pair], total: int) -> Path_:
    """整句的漢字佮讀音 → 詞序列 (unigram Viterbi); 字數佮音節數對袂齊就當做一个詞。"""
    syllables = code.split()
    n = len(syllables)
    if len(text) != n:
        return ((text, code),)
    best: list[tuple[float, Path_]] = [(0.0, ())] + [(-math.inf, ())] * n
    for i in range(n):
        for j in range(i + 1, min(n, i + MAX_SPAN) + 1):
            pair = (text[i:j], " ".join(syllables[i:j]))
            count = unigram.get(pair, 0)
            if not count and j > i + 1:
                continue
            score = best[i][0] + math.log((count or 0.5) / total)
            if score > best[j][0]:
                best[j] = (score, (*best[i][1], pair))
    return best[n][1]


def load_nbest(path: Path, items: list[Item]) -> dict[str, list[tuple[str, float | None, str, str]]]:
    """ranking_bench report --dump 的真引擎候選: id → [(text, weight, type, code)], 照引擎次序。"""
    wanted = {i.item_id for i in items}
    out = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        if row["id"] in wanted:
            out[row["id"]] = [(t, w, kind, code) for t, kind, w, code in row["cands"]]
    return out


def rerank_real(cands, scores: dict[str, float], weight: float) -> str:
    """頭名若是整句才重排, 佇整句候選內底揀 引擎分數 + weight × 模型; 整詞候選照舊。"""
    if not cands:
        return ""
    if cands[0][2] != "sentence":
        return cands[0][0]
    if cands[0][0] not in scores:  # 頭名本身無分數 (漢羅混寫) → 毋振動
        return cands[0][0]
    pool = [c for c in cands if c[2] == "sentence" and c[1] is not None and c[0] in scores]
    return max(pool, key=lambda c: c[1] + weight * scores[c[0]])[0] if pool else cands[0][0]


def run_real(args, items: list[Item]) -> int:
    nbest = load_nbest(args.nbest, items)
    base = {i.item_id: bool(nbest.get(i.item_id)) and same_hanlo(nbest[i.item_id][0][0], i.row) for i in items}
    oracle = sum(any(same_hanlo(c[0], i.row) for c in nbest.get(i.item_id, [])) for i in items)
    print(f"split={args.split} n={len(items)} model={args.model} nbest={args.nbest.name}")
    print(f"engine top1 {100 * sum(base.values()) / len(items):.1f}%  oracle {100 * oracle / len(items):.1f}%")
    if args.export:
        with args.export.open("w", encoding="utf-8") as fh:
            for i in items:
                texts = [c[0] for c in nbest.get(i.item_id, []) if c[2] == "sentence" and aligned(c[0], c[3])]
                fh.write(json.dumps({"id": i.item_id, "context": i.context, "cands": texts}, ensure_ascii=False) + "\n")
    if args.model in ("char", "tri"):
        log_p, split = fit_model(args)
        scores = {
            key: {
                c[0]: log_p(split(c[0], c[3]))
                for c in cands
                if aligned(c[0], c[3])  # 對袂齊的 (含羅馬字詞) 詞數傷少, 分數袂比得
            }
            for key, cands in nbest.items()
        }
    elif args.model == "none":
        return 0
    else:
        scores = {}
        for line in Path(args.model.split(":", 1)[1]).read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            scores[row["id"]] = row["scores"]
    for weight in (float(x) for x in args.weights.split(",")):
        after = {
            i.item_id: same_hanlo(rerank_real(nbest.get(i.item_id), scores.get(i.item_id, {}), weight), i.row)
            for i in items
        }
        gain = net_gain(items, base, after, "clause")
        print(
            f"rerank w={weight:g}\t頭名 {100 * sum(after.values()) / len(items):.1f}%\t修正 {gain['fixes']}\t"
            f"錯誤覆寫 {gain['breaks']}\t淨增益 {gain['net_pp']:+.2f} pp [{gain['low']:+.2f}, {gain['high']:+.2f}]"
        )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data")
    parser.add_argument("--dict", type=Path, default=ROOT / "schema" / "phah_taibun.dict.yaml")
    parser.add_argument("--min-count", type=int, default=2)
    parser.add_argument("--model", default="tri", help="char | tri | scores:FILE.jsonl | none")
    parser.add_argument("--split", choices=("dev", "test"), default="dev")
    parser.add_argument("--weights", default=",".join(map(str, Weights)), help="試的融合係數 (逗號分隔)")
    parser.add_argument("--nbest", type=Path, help="ranking_bench --dump 的真引擎候選 (有就毋免模擬)")
    parser.add_argument("--cache-dir", type=Path, help="前 32 名的暫存 (data/ 下; 句毋使入 repo)")
    parser.add_argument("--export", type=Path, help="前 32 名寫 JSONL")
    args = parser.parse_args(argv)

    items = [
        i
        for i in make_items(list(read_xlsx_rows(args.data_dir / "naer" / "apply-template.xlsx")), args.split)
        if i.layer == "clause"
    ]
    if args.nbest:
        return run_real(args, items)
    if not args.cache_dir:
        parser.error("模擬引擎需要 --cache-dir")
    engine, _ = build_engine(args.data_dir, args.dict, args.min_count)
    paths = decode_all(engine, items, args.cache_dir / f"nbest-mc{args.min_count}-{args.split}.pkl")
    if args.export:
        export(items, paths, args.export)
    # 拍袂出完全涵蓋輸入的句 (數字、罕用讀音) → 無候選, 算無著
    for item in items:
        paths[item.item_id] = paths[item.item_id] or [(0.0, ())]  # type: ignore[assignment]
    base = {i.item_id: paths[i.item_id][0][1] for i in items}
    base_hit = {i.item_id: rank_of(i, base[i.item_id]) for i in items}
    oracle = sum(any(rank_of(i, path) for _, path in paths[i.item_id]) for i in items)
    print(f"split={args.split} min_count={args.min_count} n={len(items)} model={args.model}")
    print(f"oracle@{NBEST} {100 * oracle / len(items):.1f}%")
    report(items, base_hit, base, "engine")
    if args.model in ("char", "tri"):
        log_p, _ = fit_model(args)
        scores = {i.item_id: {"".join(p[0] for p in path): log_p(path) for _, path in paths[i.item_id]} for i in items}
    else:
        scores = {}
        for line in Path(args.model.split(":", 1)[1]).read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            scores[row["id"]] = row["scores"]
    for weight in (float(x) for x in args.weights.split(",")):
        top = {
            i.item_id: max(
                paths[i.item_id],
                key=lambda x: x[0] + weight * scores.get(i.item_id, {}).get("".join(p[0] for p in x[1]), -60.0),
            )[1]
            for i in items
        }
        report(items, base_hit, top, f"rerank w={weight:g}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
