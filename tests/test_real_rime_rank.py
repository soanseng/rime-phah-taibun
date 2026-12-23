"""重排外掛 (packaging/librime-phah-rank) 佇真引擎: 愛 librime >= 1.17 (max_sentences) 佮外掛。

RIME_TEST_PREFIX 指 librime 1.17, RIME_PHAH_RANK_PLUGIN 指 librime-phah-rank.so; 無就 skip。
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path

import pytest

import scripts.ranking_bench as RB

pytestmark = pytest.mark.real_rime

ROOT = Path(__file__).resolve().parent.parent
MODEL = ROOT / "packaging" / "android" / "phah_taibun.rank"
# 教典例句: 引擎頭名是「一本課本…」, 模型照前後字改做「這本」
KEYS = "tsit-pun-kho-pun-u-tsap-ji-kho"
WANT = "這本課本有十二課"
SENTENCES = {"translator/max_sentences": 32, "translator/sentence_cutoff_threshold": 1000.0}
RANKED = {**SENTENCES, "engine/filters/@before 0": "phah_rank_filter", "phah_rank/weight": 1.0}


@pytest.fixture(scope="module", autouse=True)
def _plugin():
    if not os.environ.get("RIME_PHAH_RANK_PLUGIN"):
        pytest.skip("需要 RIME_PHAH_RANK_PLUGIN (librime-phah-rank.so)")


def first_menu(patch: dict, schema_dir: Path | None) -> list:
    return RB.replay([("a", "", KEYS)], patch, schema_dir)["a"]


def sentences(menu: list) -> list[str]:
    return [c.text for c in menu if c.kind == "sentence"]


def test_model_reorders_and_keeps_a_single_sentence(tmp_path):
    shutil.copy2(MODEL, tmp_path / MODEL.name)
    engine = first_menu(SENTENCES, None)
    assert len(sentences(engine)) > 1 and engine[0].text != WANT
    ranked = first_menu(RANKED, tmp_path)
    assert ranked[0].text == WANT
    assert sentences(ranked) == [WANT]  # 選單內底的整句猶原是一句
    assert [c.text for c in ranked[1:]] == [c.text for c in engine if c.kind != "sentence"]


def test_missing_model_keeps_the_engine_order_with_one_sentence(tmp_path):
    engine = first_menu(SENTENCES, None)
    ranked = first_menu(RANKED, tmp_path)  # tmp_path 內底無模型
    assert ranked[0].text == engine[0].text
    assert len(sentences(ranked)) == 1
