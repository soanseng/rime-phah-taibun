"""重排模型的訓練候選: 訓練句照 TL 免調拍入真引擎, 記前 32 名整句候選。

句佮重排語料仝一批 (國教院 held-out 毋在內)。逐列 {"id", "context": "", "cands": [文字], "gold"}:
score_llm.py 予老師打分, train_rank_lm.py rank 予學生訓練。

  RIME_TEST_PREFIX=… (librime ≥1.17) uv run python scripts/distill_nbest.py \\
      --data-dir data --count 100000 --out data/ranking/distill-in.jsonl

--clean-synthetic 是另外一步: 生成語料 (distill_generate.py) 濾掉佮 held-out 分句仝款的, 寫去 --out。

  uv run python scripts/distill_nbest.py --data-dir data --clean-synthetic synthetic.txt --out synth.txt

輸出含國教院句, 干焦留佇 data/ (毋入 repo、用了愛對別台機器刣掉)。
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
import time
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent.parent)]

from scripts import build_language_weights as LW  # noqa: E402
from scripts.extract_naer_freq import is_holdout, read_xlsx_rows  # noqa: E402
from scripts.ranking_bench import replay  # noqa: E402

SEED = 20261223
NBEST_PATCH = {"translator/max_sentences": 32, "translator/sentence_cutoff_threshold": 1000.0}
CHUNK = 5000


def training_sentences(data: Path, dict_path: Path) -> list[tuple[str, str]]:
    """(漢字, 打字鍵); 干焦 3-24 字的句, 仝文干焦留一擺。"""
    respell = LW.usage_respeller(data, dict_path)
    _, _, sentences = LW.build_candidate(data, respell, 2, with_sentences=True)
    out: dict[str, str] = {}
    for sentence in sentences:
        text = "".join(word for word, _ in sentence)
        syllables = [s for _, code in sentence for s in code.split()]
        if 3 <= len(text) <= 24 and len(syllables) == len(text):
            out.setdefault(text, "'".join(re.sub(r"\d", "", s) for s in syllables))
    return list(out.items())


def clean_synthetic(data: Path, source: Path, out: Path) -> None:
    """≥6 字 (短句是普通話句) 佮 held-out 分句仝款的擲掉。"""
    han = re.compile(r"[\u3400-\u9fff\U00020000-\U0003ffff]{6,}")
    rows = read_xlsx_rows(data / "naer" / "apply-template.xlsx")
    held = {part for r in rows if len(r) >= 2 and is_holdout(r[0]) for part in han.findall(r[1])}
    lines = source.read_text(encoding="utf-8").split()
    keep = [line for line in lines if line not in held]
    out.write_text("".join(line + "\n" for line in keep), encoding="utf-8")
    print(f"生成句 {len(lines)}, 佮 held-out 仝款 {len(lines) - len(keep)}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--dict", type=Path, help="組語料用的字典 (預設 data-dir/ranking/curated.dict.yaml)")
    parser.add_argument("--count", type=int, default=100_000)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--clean-synthetic", type=Path, help="干焦濾這个生成語料檔")
    args = parser.parse_args()
    if args.clean_synthetic:
        clean_synthetic(args.data_dir, args.clean_synthetic, args.out)
        return

    sentences = training_sentences(args.data_dir, args.dict or args.data_dir / "ranking" / "curated.dict.yaml")
    random.Random(SEED).shuffle(sentences)
    picked = sentences[: args.count]
    print(f"句 {len(sentences)}, 提 {len(picked)}", flush=True)

    start = time.monotonic()
    with args.out.open("w", encoding="utf-8") as fh:
        for offset in range(0, len(picked), CHUNK):
            chunk = picked[offset : offset + CHUNK]
            results = replay([(f"d{offset + i}", "", keys) for i, (_, keys) in enumerate(chunk)], NBEST_PATCH)
            for i, (text, _) in enumerate(chunk):
                # 羼羅馬字的毋收: 佮 rerank_sim 重排的範圍仝款
                cands = [
                    c.text
                    for c in results.get(f"d{offset + i}", [])
                    if c.kind == "sentence" and not any(ch.isascii() for ch in c.text)
                ]
                if len(cands) > 1:
                    row = {"id": f"d{offset + i}", "context": "", "cands": cands[:32], "gold": text}
                    fh.write(json.dumps(row, ensure_ascii=False) + "\n")
            fh.flush()
            print(f"{offset + len(chunk)}/{len(picked)}\t{time.monotonic() - start:.0f}s", flush=True)


if __name__ == "__main__":
    main()
