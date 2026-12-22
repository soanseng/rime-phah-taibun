# ruff: noqa: RUF001, RUF002
"""候選排序評測: 修正／錯誤覆寫、困難同音短詞、N-best 涵蓋率 (真 librime)。

照 0C 的評測法 (docs/0c-architecture-for-taigi.md §5) 補 naer_typing_bench 欠的物件。
資料是國教院 held-out 的句 (毋捌入詞頻佮搭配表; 佮訓練句全文相仝的嘛剔掉)。三層:

  clause  一擺拍規句 (TL 免調), 頭一个候選愛佮金標仝 (漢羅寫法照 same_hanlo)
  short   困難同音短詞: 2-4 音節的詞, 仝一个免調讀音佇訓練句內底至少有兩个詞,
          逐个詞至少出現佇兩个文件群組; 干焦拍彼个詞
  word    其他 2-4 音節的詞 (自然短詞): 看排序改動有拍歹無

逐項有前文: clause 是仝文件的頂一句 (國教院 ID 連號), short、word 是句內前一个詞。
文件群組 = 連號 50 个 ID; 信賴區間照群組 bootstrap (固定種子, 結果會當重現)。

  # 現此時的排序, 佮基線比 (無基線檔就建立)
  uv run python scripts/ranking_bench.py report --input data/naer/apply-template.xlsx
  # 換設定比現此時: 淨增益 = 修正 - 錯誤覆寫
  uv run python scripts/ranking_bench.py compare --input … --patch '{"translator/contextual_suggestions": true}'

句佮候選攏留佇 data/ 抑是暫存目錄 (國教院條款: 毋予散布); 基線干焦存 ID 佮對錯。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT)]

from scripts.convert_chhoetaigi import normalize_implicit_tone, unicode_tones_to_numeric  # noqa: E402
from scripts.extract_naer_freq import _aligned_words, is_holdout, read_xlsx_rows  # noqa: E402
from scripts.naer_typing_bench import (  # noqa: E402
    DEFAULT_LIMIT,
    BenchRow,
    bench_rows,
    keys_tl,
    learning_off_patch,
    same_hanlo,
    source_digest,
)

BASELINE_JSON = ROOT / "tests" / "fixtures" / "ranking_baseline.json"
GROUP_SIZE = 50
SHORT_CAP = 3  # 仝一个詞上濟算幾擺, 才袂予「這个」包去
NBEST = (1, 4, 8, 16)
LAYERS = ("clause", "short", "word")
BOOTSTRAP = 2000

# 字母鍵的 QWERTY 鄰鍵 (librime src/rime/dict/corrector.cc keyboard_map)
NEIGHBOURS = {
    "q": "w", "w": "qe", "e": "wr", "r": "et", "t": "ry", "y": "tu", "u": "yi", "i": "uo", "o": "ip", "p": "o",
    "a": "s", "s": "ad", "d": "sf", "f": "dg", "g": "fh", "h": "gj", "j": "hk", "k": "jl", "l": "k",
    "z": "x", "x": "zc", "c": "xv", "v": "cb", "b": "vn", "n": "bm", "m": "n",
}  # fmt: skip


@dataclass(frozen=True)
class Item:
    item_id: str
    layer: str
    group: int
    row: BenchRow
    context: str
    keys: str


@dataclass(frozen=True)
class Candidate:
    text: str
    kind: str
    weight: float | None
    code: str


def group_of(naer_id: str) -> int:
    """文件群組: 國教院 ID 連號就是仝一篇文章的連紲句。"""
    return int(naer_id.rsplit("_", 1)[1]) // GROUP_SIZE


def neighbour_id(naer_id: str, offset: int) -> str:
    prefix, number = naer_id.rsplit("_", 1)
    return f"{prefix}_{int(number) + offset}"


def split_rows(rows: list[tuple[str, ...]], split: str) -> list[BenchRow]:
    """test = naer_typing_bench 的最後測試集 (彼 600 句); dev = 其他全部。
    訓練句內底有仝文的句剔掉。"""
    everything, _ = bench_rows(rows, limit=len(rows))
    seen = {r[1] for r in rows[1:] if len(r) >= 3 and not is_holdout(r[0])}
    test_ids = {r.naer_id for r in everything[DEFAULT_LIMIT : 2 * DEFAULT_LIMIT]}
    leaked = {r[0] for r in rows if len(r) >= 3 and r[1] in seen}
    return [r for r in everything if (r.naer_id in test_ids) == (split == "test") and r.naer_id not in leaked]


def ambiguous_readings(rows: Iterable[tuple[str, ...]]) -> set[str]:
    """訓練句內底, 對應著至少兩个詞、逐个詞至少兩个文件群組的免調讀音。"""
    groups: dict[str, dict[str, set[int]]] = defaultdict(lambda: defaultdict(set))
    for row in rows:
        # 表頭 (naer_ID …) 毋是 ID, is_holdout 之外愛先擋
        if len(row) < 3 or row[0] == "naer_ID" or is_holdout(row[0]):
            continue
        for han, tl, _ in _aligned_words(row[1], row[2]) or ():
            groups[toneless(tl)][han.replace("臺", "台")].add(group_of(row[0]))
    return {key for key, words in groups.items() if sum(len(g) >= 2 for g in words.values()) >= 2}


def toneless(tl: str) -> str:
    """numeric TL 詞 (tsiah8-png7) → 免調鍵 (tsiah'png), 佮 keys_tl 仝款。"""
    return "'".join(
        re.sub(r"\d", "", s) for s in re.split(r"-+", normalize_implicit_tone(unicode_tones_to_numeric(tl))) if s
    )


def make_items(rows: list[tuple[str, ...]], split: str) -> list[Item]:
    by_id = {r[0]: r for r in rows if len(r) >= 3}
    ambiguous = ambiguous_readings(rows)
    items: list[Item] = []
    used: Counter[tuple[str, str]] = Counter()
    for row in split_rows(rows, split):
        previous = by_id.get(neighbour_id(row.naer_id, -1))
        context = re.sub(r"[^\u3400-\u9fff\U00020000-\U0003ffff]", "", previous[1]) if previous else ""
        group = group_of(row.naer_id)
        items.append(Item(f"{row.naer_id}#clause", "clause", group, row, context, keys_tl(row)))
        start = 0
        last_word = ""
        for index, size in enumerate(row.words):
            word = BenchRow(
                row.naer_id,
                row.hanzi[start : start + size],
                row.syllables[start : start + size],
                row.light[start : start + size],
            )
            start += size
            keys = keys_tl(word)
            if 2 <= size <= 4 and used[(keys, word.hanzi)] < SHORT_CAP:
                used[(keys, word.hanzi)] += 1
                layer = "short" if keys in ambiguous else "word"
                items.append(Item(f"{row.naer_id}#w{index}", layer, group, word, last_word, keys))
            last_word = word.hanzi
    return items


def typo(keys: str, seed: str) -> str:
    """換一个字母做鄰鍵 (照 seed 固定)。"""
    h = int(hashlib.sha1(("typo:" + seed).encode()).hexdigest(), 16)
    positions = [i for i, c in enumerate(keys) if c in NEIGHBOURS]
    i = positions[h % len(positions)]
    subs = NEIGHBOURS[keys[i]]
    return keys[:i] + subs[(h // 7) % len(subs)] + keys[i + 1 :]


# ---------------------------------------------------------------- 評分


def hit_rank(item: Item, candidates: list[Candidate]) -> int | None:
    """金標佇第幾名 (1 起算), 無就 None。"""
    for rank, cand in enumerate(candidates, 1):
        if same_hanlo(cand.text, item.row):
            return rank
    return None


def ranks(items: list[Item], results: dict[str, list[Candidate]]) -> dict[str, int | None]:
    return {i.item_id: hit_rank(i, results.get(i.item_id, [])) for i in items}


def coverage(items: list[Item], rank: dict[str, int | None], layer: str) -> dict[int, float]:
    ids = [i.item_id for i in items if i.layer == layer]
    return {n: sum((rank[i] or 10**6) <= n for i in ids) / max(1, len(ids)) for n in NBEST}


def net_gain(
    items: list[Item], before: dict[str, bool], after: dict[str, bool], layer: str, seed: int = 20261222
) -> dict[str, float]:
    """修正、錯誤覆寫、淨增益 (百分點) 佮文件群組 bootstrap 95% 區間。"""
    totals: dict[int, list[int]] = defaultdict(lambda: [0, 0, 0])
    for i in items:
        if i.layer != layer:
            continue
        cell = totals[i.group]
        cell[0] += 1
        cell[1] += after[i.item_id] and not before[i.item_id]
        cell[2] += before[i.item_id] and not after[i.item_id]
    cells = [totals[g] for g in sorted(totals)]
    n, fixes, breaks = (sum(c[k] for c in cells) for k in range(3))
    rng = random.Random(seed)
    draws = []
    for _ in range(BOOTSTRAP if fixes or breaks else 0):
        sample = rng.choices(cells, k=len(cells))
        draws.append(100 * sum(c[1] - c[2] for c in sample) / sum(c[0] for c in sample))
    draws.sort()
    low, high = (draws[int(0.025 * BOOTSTRAP)], draws[int(0.975 * BOOTSTRAP) - 1]) if draws else (0.0, 0.0)
    return {
        "n": n,
        "fixes": fixes,
        "breaks": breaks,
        "net_pp": round(100 * (fixes - breaks) / max(1, n), 3),
        "low": round(low, 3),
        "high": round(high, 3),
    }


# ---------------------------------------------------------------- 引擎


def _harness():
    from tests import test_real_rime

    return test_real_rime


def prepare(runtime, patch: dict, work: Path, schema_dir: Path | None = None) -> tuple[Path, dict[str, str]]:
    """部署一份出貨方案 (學習關掉) 加 patch, 尾溜掛 bench_dump filter。

    schema_dir 內底的檔 (候選字典、搭配表) 代替出貨的; 伊的 patch.json 嘛會用。
    """
    harness = _harness()
    user = work / "user"
    user.mkdir(parents=True)
    for source in (ROOT / "schema").iterdir():
        if source.is_file():
            shutil.copy2(source, user / source.name)
    overlay: dict = {}
    if schema_dir:
        for source in schema_dir.glob("phah_taibun*"):
            shutil.copy2(source, user / source.name)
        if (schema_dir / "patch.json").exists():
            overlay = json.loads((schema_dir / "patch.json").read_text(encoding="utf-8"))
    shutil.copytree(ROOT / "lua", user / "lua")
    shutil.copy2(ROOT / "scripts" / "ranking_bench_dump.lua", user / "lua" / "bench_dump.lua")
    shutil.copy2(ROOT / "rime.lua", user / "rime.lua")
    shutil.copytree(ROOT / "opencc", user / "opencc")
    if harness._reverse_closure_available(runtime):
        for name in harness._REVERSE_CLOSURE_FILES:
            shutil.copy2(runtime.shared_data_dir / name, user / name)
    custom = learning_off_patch((ROOT / "schema" / "phah_taibun.schema.yaml").read_text(encoding="utf-8"))
    custom["patch"]["engine/filters"].append("lua_filter@*bench_dump")
    custom["patch"].update({**overlay, **patch})
    (user / "phah_taibun.custom.yaml").write_text(json.dumps(custom, ensure_ascii=False), encoding="utf-8")

    env = os.environ.copy()
    env["RIME_OCTAGRAM_PLUGIN"] = str(runtime.octagram_plugin)
    env["LD_LIBRARY_PATH"] = os.pathsep.join(
        filter(None, (str(runtime.library_dir), str(runtime.lua_plugin.parent), env.get("LD_LIBRARY_PATH")))
    )
    cached = harness._CACHE_DIR / f"build-{harness._deploy_key(runtime, user)}"
    if cached.is_dir():
        shutil.copytree(cached, user / "build")
    else:
        (user / "build").mkdir()
        harness._deploy(runtime, user, user / "build", env)
        harness._cache_store(user / "build", cached)
    return user, env


def compile_replayer(runtime, work: Path) -> Path:
    exe = work / "ranking_bench"
    subprocess.run(
        [
            shutil.which("g++") or sys.exit("需要 g++"),
            "-std=c++17",
            f"-I{runtime.include_dir}",
            str(ROOT / "scripts" / "ranking_bench.cpp"),
            f"-L{runtime.library_dir}",
            f"-Wl,-rpath,{runtime.library_dir}",
            "-lrime",
            "-ldl",
            "-o",
            str(exe),
        ],
        check=True,
    )
    return exe


def parse_dump(text: str) -> dict[str, list[Candidate]]:
    """bench_dump 的輸出; 仝字的候選干焦留頭一个 (引擎會重複列同字無仝音)。"""
    results: dict[str, list[Candidate]] = defaultdict(list)
    seen: set[tuple[str, str]] = set()
    for line in text.splitlines():
        item_id, kind, weight, cand, code = line.split("\t")
        if (item_id, cand) in seen:
            continue
        seen.add((item_id, cand))
        results[item_id].append(Candidate(cand, kind, float(weight) if weight else None, code))
    return results


def replay(
    entries: list[tuple[str, str, str]], patch: dict, schema_dir: Path | None = None
) -> dict[str, list[Candidate]]:
    """(id, 前文, 鍵) → 候選。逐列無上屏, 所以分片平行袂改結果。"""
    runtime = _harness()._find_runtime()
    if runtime.octagram_plugin is None:
        sys.exit("需要 librime-octagram (無搭配表就毋是出貨的排序)")
    jobs = min(os.cpu_count() or 1, max(1, len(entries)))
    with tempfile.TemporaryDirectory(prefix="ranking-bench-") as tmp:
        work = Path(tmp)
        user, env = prepare(runtime, patch, work, schema_dir)
        exe = compile_replayer(runtime, work)

        def run(index: int) -> str:
            shard = work / f"shard{index}"
            shutil.copytree(user, shard)
            tsv, out = work / f"items{index}.tsv", work / f"out{index}.tsv"
            tsv.write_text("".join("\t".join(e) + "\n" for e in entries[index::jobs]), encoding="utf-8")
            subprocess.run(
                [str(exe), str(runtime.lua_plugin), str(runtime.shared_data_dir), str(shard), str(tsv)],
                check=True,
                env={**env, "BENCH_OUT": str(out)},
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return out.read_text(encoding="utf-8")

        with ThreadPoolExecutor(max_workers=jobs) as pool:
            return parse_dump("".join(pool.map(run, range(jobs))))


def replay_items(
    items: list[Item], patch: dict, context: bool = False, typos: bool = False, schema_dir: Path | None = None
) -> dict[str, list[Candidate]]:
    entries = [(i.item_id, i.context if context else "", typo(i.keys, i.item_id) if typos else i.keys) for i in items]
    return replay(entries, patch, schema_dir)


# ---------------------------------------------------------------- 命令


def _print_layer(items, rank, layer) -> None:
    n = sum(i.layer == layer for i in items)
    cov = "  ".join(f"top{k} {100 * v:.1f}%" for k, v in coverage(items, rank, layer).items())
    print(f"{layer}\tn={n}\t{cov}")


def _print_gain(label: str, gain: dict[str, float]) -> None:
    print(
        f"{label}\tn={gain['n']}\t修正 {gain['fixes']}\t錯誤覆寫 {gain['breaks']}\t"
        f"淨增益 {gain['net_pp']:+.2f} pp [{gain['low']:+.2f}, {gain['high']:+.2f}]"
    )


def write_dump(path: Path, items: list[Item], results: dict[str, list[Candidate]]) -> None:
    with path.open("w", encoding="utf-8") as fh:
        for i in items:
            cands = results.get(i.item_id, [])
            record = {
                "id": i.item_id,
                "layer": i.layer,
                "group": i.group,
                "context": i.context,
                "keys": i.keys,
                "gold": i.row.hanzi,
                "gold_code": " ".join(i.row.syllables),
                "hit": hit_rank(i, cands),
                "cands": [[c.text, c.kind, c.weight, c.code] for c in cands],
            }
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")


def cmd_report(args, items: list[Item]) -> int:
    results = replay_items(items, args.patch, context=args.context, schema_dir=args.schema_dir)
    if args.dump:
        write_dump(args.dump, items, results)
    rank = ranks(items, results)
    top1 = {k: v == 1 for k, v in rank.items()}
    print(f"split={args.split}")
    for layer in LAYERS:
        _print_layer(items, rank, layer)
    digest = source_digest(args.input)
    if args.split != "dev":
        return 0
    if args.write_baseline or not BASELINE_JSON.exists():
        data = {
            "source_sha256": digest,
            "split": {
                "dev": "eligible held-out rows outside the naer_typing_bench test split",
                "test": f"naer_typing_bench rows {DEFAULT_LIMIT}..{2 * DEFAULT_LIMIT} (stable hash order)",
                "group_size": GROUP_SIZE,
            },
            "coverage": {la: {str(k): round(v, 4) for k, v in coverage(items, rank, la).items()} for la in LAYERS},
            "top1": {la: {i.item_id: int(top1[i.item_id]) for i in items if i.layer == la} for la in LAYERS},
        }
        BASELINE_JSON.write_text(json.dumps(data, indent=0, sort_keys=True) + "\n", encoding="utf-8")
        print(f"基線寫入 {BASELINE_JSON.relative_to(ROOT)}")
        return 0
    baseline = json.loads(BASELINE_JSON.read_text(encoding="utf-8"))
    old = {k: bool(v) for la in LAYERS for k, v in baseline["top1"][la].items()}
    if baseline["source_sha256"] != digest or set(old) != set(top1):
        sys.exit("基線佮這擺的資料／切分無仝 (--write-baseline 重起)")
    for layer in LAYERS:
        _print_gain(f"{layer} 對基線", net_gain(items, old, top1, layer))
    return 0


def cmd_compare(args, items: list[Item]) -> int:
    """現此時的排序 vs patch; --context 兩爿攏有前文, --typos 閣加鄰鍵錯字。"""
    base = replay_items(items, {}, context=args.context, typos=args.typos)
    new = replay_items(items, args.patch, context=args.context, typos=args.typos, schema_dir=args.schema_dir)
    before, after = ranks(items, base), ranks(items, new)
    print(
        f"split={args.split} context={args.context} typos={args.typos} "
        f"schema_dir={args.schema_dir} patch={json.dumps(args.patch)}"
    )
    for layer in LAYERS:
        _print_layer(items, before, layer)
        _print_layer(items, after, layer)
        _print_gain(
            layer,
            net_gain(items, {k: v == 1 for k, v in before.items()}, {k: v == 1 for k, v in after.items()}, layer),
        )
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=("report", "compare"))
    ap.add_argument("--input", type=Path, default=ROOT / "data" / "naer" / "apply-template.xlsx")
    ap.add_argument("--split", choices=("dev", "test"), default="dev")
    ap.add_argument("--patch", type=json.loads, default={}, help="phah_taibun.custom.yaml 的 patch (JSON)")
    ap.add_argument("--schema-dir", type=Path, help="候選的字典／搭配表 (build_language_weights.py 的輸出)")
    ap.add_argument("--context", action="store_true", help="共前文抾入上屏紀錄")
    ap.add_argument("--typos", action="store_true", help="逐項注入一个鄰鍵錯字")
    ap.add_argument("--dump", type=Path, help="report: 逐項候選寫做 JSONL (留佇 data/ 抑是 /tmp)")
    ap.add_argument("--write-baseline", action="store_true")
    args = ap.parse_args(argv)
    items = make_items(list(read_xlsx_rows(args.input)), args.split)
    return (cmd_report if args.command == "report" else cmd_compare)(args, items)


if __name__ == "__main__":
    raise SystemExit(main())
