"""PHRK1 模型檔 (packaging/librime-phah-rank 讀的格式)。毋免 torch。

檔頭: magic, vocab, dim, layers, heads, context, 字數; 字表 (code point, id);
逐个矩陣逐列 int8 + float scale, 向量是 float32; 權重名照 train_rank_lm.CharGPT。
"""

from __future__ import annotations

import struct
from array import array
from collections.abc import Mapping, Sequence
from pathlib import Path

MAGIC = b"PHRK1\n\0\0"


def _floats(values: Sequence[float]) -> bytes:
    return array("f", values).tobytes()


def _quantized(rows: Sequence[Sequence[float]]) -> bytes:
    scales = []
    data = array("b")
    for row in rows:
        peak = max(map(abs, row), default=0.0)
        scale = peak / 127 if peak else 1.0
        scales.append(scale)
        data.extend(round(v / scale) for v in row)
    return _floats(scales) + data.tobytes()


def write_model(path: Path, config: Mapping[str, int], vocab: Mapping[str, int], state: Mapping[str, list]) -> None:
    """state: PyTorch state_dict 的權重 (list 形式)。"""
    keys = [c for c in vocab if len(c) == 1]
    chunks = [
        MAGIC,
        struct.pack(
            "<6I",
            config["vocab"],
            config["dim"],
            config["layers"],
            config["heads"],
            config["context"],
            len(keys),
        ),
        b"".join(struct.pack("<2I", ord(c), vocab[c]) for c in keys),
        _quantized(state["token.weight"]),
        _floats([v for row in state["position.weight"] for v in row]),
    ]
    for n in range(config["layers"]):
        p = f"blocks.layers.{n}."
        chunks += [
            _floats(state[p + "norm1.weight"]),
            _floats(state[p + "norm1.bias"]),
            _quantized(state[p + "self_attn.in_proj_weight"]),
            _floats(state[p + "self_attn.in_proj_bias"]),
            _quantized(state[p + "self_attn.out_proj.weight"]),
            _floats(state[p + "self_attn.out_proj.bias"]),
            _floats(state[p + "norm2.weight"]),
            _floats(state[p + "norm2.bias"]),
            _quantized(state[p + "linear1.weight"]),
            _floats(state[p + "linear1.bias"]),
            _quantized(state[p + "linear2.weight"]),
            _floats(state[p + "linear2.bias"]),
        ]
    chunks += [_floats(state["norm.weight"]), _floats(state["norm.bias"])]
    path.write_bytes(b"".join(chunks))
