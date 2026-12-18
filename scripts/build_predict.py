"""預測下一个詞 (librime-predict) 的 predict.db, 佮組句搭配表用仝一批對齊語料。

Predictor 佇使用者每擺送出文字了後, 用「頭前送出的文字」查表, 列出後一个詞;
空白 (無送出歷史) 查 `$`。所以表是「詞 → 後一个詞」的次數:

  1. corpus_runs (build_grammar.py): 各語料照字典寫法切好的詞, 無標點的一段做一个 run;
  2. 一个 run 內底相連的兩个詞算一擺, run 的頭一个詞算 `$` 的後一个詞;
  3. 少見的後一个詞剪掉, 逐个詞留權重上懸的前 N 个;
  4. 寫成 `詞<TAB>後一个詞<TAB>權重`, 交予 librime-predict 的 build_predict 做 .db
     (二進位、mmap 格式, 無法度佇 Python 免外掛產生; 需佇 PATH 抑 --tool 指定)。

國教院 held-out 句無入統計 (corpus_runs 已排除)。
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from collections.abc import Iterable
from itertools import pairwise
from pathlib import Path

try:
    from scripts.build_grammar import Respeller, corpus_runs
except ModuleNotFoundError:
    from build_grammar import Respeller, corpus_runs

START = "$"  # librime-predict: query when nothing has been committed yet


def predict_counts(runs: Iterable[list[str]]) -> dict[str, Counter]:
    """key (previous word, or `$`) → Counter of following words."""
    counts: dict[str, Counter] = defaultdict(Counter)
    for run in runs:
        if not run:
            continue
        counts[START][run[0]] += 1
        for prev, word in pairwise(run):
            counts[prev][word] += 1
    return counts


def predict_lines(counts: dict[str, dict[str, int]], min_count: int, max_candidates: int) -> list[str]:
    """`key\\ttext\\tweight` rows, heaviest follower first, rare ones pruned."""
    lines = []
    for key in sorted(counts):
        kept = [(word, n) for word, n in counts[key].items() if n >= min_count]
        kept.sort(key=lambda item: (-item[1], item[0]))
        lines.extend(f"{key}\t{word}\t{n}" for word, n in kept[:max_candidates])
    return lines


def main(argv: list[str] | None = None) -> None:
    root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--data-dir", type=Path, default=root / "data")
    parser.add_argument("--dict", type=Path, default=root / "schema" / "phah_taibun.dict.yaml")
    parser.add_argument("--orthography", type=Path, default=root / "data" / "orthography_pairs.tsv")
    parser.add_argument("--output", type=Path, default=root / "schema" / "phah_taibun_predict.db")
    parser.add_argument("--text-output", type=Path, help="also keep the `key text weight` rows here")
    parser.add_argument("--tool", default="build_predict", help="librime-predict's build_predict executable")
    parser.add_argument("--min-count", type=int, default=2, help="drop follower pairs seen fewer times")
    parser.add_argument("--max-candidates", type=int, default=8, help="followers kept per key")
    args = parser.parse_args(argv)

    respell = Respeller.from_files(args.dict, args.orthography)
    stats: dict[str, tuple[int, int]] = {}
    counts = predict_counts(corpus_runs(root, args.data_dir, respell, stats))
    for name, (used, total) in stats.items():
        print(f"  {name}: {used}/{total}", file=sys.stderr)
    lines = predict_lines(counts, args.min_count, args.max_candidates)
    text = "\n".join(lines) + "\n"
    if args.text_output:
        args.text_output.write_text(text, encoding="utf-8")
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run([args.tool, str(args.output.resolve())], input=text.encode("utf-8"), cwd=tmp, check=True)
    keys = len({line.split("\t", 1)[0] for line in lines})
    print(
        f"{args.output}: {keys} keys, {len(lines)} pairs, {args.output.stat().st_size / 1024:.0f} KiB",
        file=sys.stderr,
    )


if __name__ == "__main__":
    main()
