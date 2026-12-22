"""packaging/librime-phah-rank 的 C++ 前向佮 PyTorch 語意 (純 Python 參考) 愛仝款。"""

from __future__ import annotations

import math
import random
import shutil
import subprocess
from pathlib import Path

import pytest

from scripts.rank_model_file import write_model

ROOT = Path(__file__).resolve().parent.parent
PLUGIN = ROOT / "packaging" / "librime-phah-rank"
CHARS = "食飯糞我你佇咧"
CONFIG = {"vocab": len(CHARS) + 3, "dim": 16, "layers": 2, "heads": 4, "context": 8}


@pytest.fixture(scope="module")
def score_tool(tmp_path_factory) -> Path:
    compiler = shutil.which("g++")
    if compiler is None:
        pytest.skip("需要 g++")
    exe = tmp_path_factory.mktemp("rank") / "score"
    sources = [str(PLUGIN / "tools" / "score.cc"), str(PLUGIN / "src" / "rank_model.cc")]
    subprocess.run(
        [compiler, "-O2", "-ffast-math", "-std=c++17", f"-I{PLUGIN / 'src'}", *sources, "-o", str(exe)],
        check=True,
    )
    return exe


def random_state() -> dict[str, list]:
    rng = random.Random(3)
    d, v = CONFIG["dim"], CONFIG["vocab"]

    def vector(n, spread=0.5):
        return [rng.uniform(-spread, spread) for _ in range(n)]

    def matrix(rows, cols):
        return [vector(cols) for _ in range(rows)]

    state = {"token.weight": matrix(v, d), "position.weight": matrix(CONFIG["context"], d)}
    for n in range(CONFIG["layers"]):
        p = f"blocks.layers.{n}."
        for name, rows, cols in (("self_attn.in_proj_", 3 * d, d), ("self_attn.out_proj.", d, d)):
            state[p + name + "weight"], state[p + name + "bias"] = matrix(rows, cols), vector(rows)
        state[p + "linear1.weight"], state[p + "linear1.bias"] = matrix(4 * d, d), vector(4 * d)
        state[p + "linear2.weight"], state[p + "linear2.bias"] = matrix(d, 4 * d), vector(d, 0.1)
        for norm in ("norm1", "norm2"):
            state[p + norm + ".weight"], state[p + norm + ".bias"] = vector(d, 1.0), vector(d, 0.1)
    state["norm.weight"], state["norm.bias"] = vector(d, 1.0), vector(d, 0.1)
    return state


def reference_log_probs(state: dict[str, list], ids: list[int]) -> list[list[float]]:
    """逐位置的 log softmax; 因果 attention、pre-norm、gelu, 輸出權重佮 token embedding 共用。"""
    d, heads = CONFIG["dim"], CONFIG["heads"]
    head = d // heads

    def linear(prefix, x):
        return [sum(w * value for w, value in zip(row, x, strict=True)) + b for row, b in zip(*prefix, strict=True)]

    def norm(prefix, x):
        weight, bias = prefix
        mean = sum(x) / len(x)
        var = sum((v - mean) ** 2 for v in x) / len(x)
        return [(v - mean) / math.sqrt(var + 1e-5) * w + b for v, w, b in zip(x, weight, bias, strict=True)]

    def pair(name):
        return state[name + "weight"], state[name + "bias"]

    xs = [
        [a + b for a, b in zip(state["token.weight"][t], state["position.weight"][i], strict=True)]
        for i, t in enumerate(ids)
    ]
    for n in range(CONFIG["layers"]):
        p = f"blocks.layers.{n}."
        qkv = [linear(pair(p + "self_attn.in_proj_"), norm(pair(p + "norm1."), x)) for x in xs]
        for i in range(len(xs)):
            mix = []
            for h in range(heads):
                lo = h * head
                scores = [
                    sum(qkv[i][lo + k] * qkv[j][d + lo + k] for k in range(head)) / math.sqrt(head)
                    for j in range(i + 1)
                ]
                weights = [math.exp(s - max(scores)) for s in scores]
                mix += [
                    sum(w / sum(weights) * qkv[j][2 * d + lo + k] for j, w in enumerate(weights)) for k in range(head)
                ]
            xs[i] = [a + b for a, b in zip(xs[i], linear(pair(p + "self_attn.out_proj."), mix), strict=True)]
        for i, x in enumerate(xs):
            up = linear(pair(p + "linear1."), norm(pair(p + "norm2."), x))
            gelu = [v * 0.5 * (1 + math.erf(v / math.sqrt(2))) for v in up]
            xs[i] = [a + b for a, b in zip(x, linear(pair(p + "linear2."), gelu), strict=True)]
    out = []
    for x in xs:
        logits = linear((state["token.weight"], [0.0] * CONFIG["vocab"]), norm(pair("norm."), x))
        total = math.log(sum(math.exp(v - max(logits)) for v in logits)) + max(logits)
        out.append([v - total for v in logits])
    return out


def reference_score(state, vocab, context: str, text: str) -> float:
    ids = [1] + [vocab.get(c, 0) for c in context + text]
    excess = len(ids) - CONFIG["context"]
    if excess > 0:
        del ids[1 : 1 + excess]
    logp = reference_log_probs(state, ids[:-1])
    return sum(logp[p][ids[p + 1]] for p in range(len(ids) - 1 - len(text), len(ids) - 1))


def run(tool: Path, model: Path, rows: list[list[str]]) -> list[list[float]]:
    stdin = "".join("\t".join(row) + "\n" for row in rows)
    out = subprocess.run([str(tool), str(model)], input=stdin, capture_output=True, text=True, check=True)
    return [[float(v) for v in line.split()] for line in out.stdout.splitlines()]


def test_cpp_forward_matches_reference_and_shares_prefixes(score_tool, tmp_path):
    state = random_state()
    vocab = {c: i + 2 for i, c in enumerate(CHARS)}
    model = tmp_path / "tiny.rank"
    write_model(model, CONFIG, vocab, state)
    # 長過 context (8) 的前文、毋捌的字 (囝), 佮共頭一段的候選
    rows = [["我佇咧", "食飯", "食糞", "你食飯"], ["我你我你我你我你", "食飯"], ["", "囝", "食飯"]]
    got = run(score_tool, model, rows)
    for row, scores in zip(rows, got, strict=True):
        want = [reference_score(state, vocab, row[0], text) for text in row[1:]]
        assert scores == pytest.approx(want, abs=0.15)
    # 沿用 KV cache 袂改結果
    alone = [run(score_tool, model, [[rows[0][0], text]])[0][0] for text in rows[0][1:]]
    assert got[0] == pytest.approx(alone, abs=1e-4)


def test_loader_rejects_truncated_files(score_tool, tmp_path):
    model = tmp_path / "tiny.rank"
    write_model(model, CONFIG, {c: i + 2 for i, c in enumerate(CHARS)}, random_state())
    model.write_bytes(model.read_bytes()[:-4])
    done = subprocess.run([str(score_tool), str(model)], input="", capture_output=True, text=True)
    assert done.returncode == 1 and "truncated" in done.stderr
