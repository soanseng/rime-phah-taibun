"""預測下一个詞 (真 librime + librime-predict): 送出一个詞了後列出後一个詞。

需要 librime-predict 外掛 (Debian 無出套件, 愛家己編): RIME_PREDICT_PLUGIN 指 librime-predict.so,
RIME_PREDICT_TOOL 指 build_predict (抑佇 PATH)。無就 skip。
用細的決定性 predict.db (台灣 → 人/的, $ → 我), 毋是出貨的, 這樣語料重建袂影響測試。
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

from tests.test_real_rime import ROOT, _build_and_run, _find_runtime

pytestmark = pytest.mark.real_rime

TINY_PREDICT = "台灣\t人\t9\n台灣\t的\t5\n$\t我\t3\n"


def _tool() -> str | None:
    return os.environ.get("RIME_PREDICT_TOOL") or shutil.which("build_predict")


@pytest.fixture(scope="module")
def predict_states(tmp_path_factory, monkeypatch_module):
    plugin = os.environ.get("RIME_PREDICT_PLUGIN")
    tool = _tool()
    if not plugin or not Path(plugin).exists() or not tool:
        pytest.skip("需要 librime-predict 外掛 (RIME_PREDICT_PLUGIN) 佮 build_predict (RIME_PREDICT_TOOL)")
    work = tmp_path_factory.mktemp("predict-db")
    db = work / "phah_taibun_predict.db"
    subprocess.run([tool, str(db)], input=TINY_PREDICT.encode(), check=True, cwd=work, capture_output=True)
    monkeypatch_module.setenv("RIME_PREDICT_PLUGIN", plugin)
    return _build_and_run(_find_runtime(), tmp_path_factory, extra_files={db.name: db})


@pytest.fixture(scope="module")
def monkeypatch_module():
    with pytest.MonkeyPatch.context() as mp:
        yield mp


def _texts(state):
    return [c["text"] for c in state["candidates"]]


def test_shipped_predict_db_has_the_format_the_plugin_checks():
    header = (ROOT / "schema" / "phah_taibun_predict.db").read_bytes()[:64]
    assert b"Rime::Predict/1.0" in header


def test_committing_a_word_lists_its_followers_heaviest_first(predict_states):
    assert predict_states["predict_commit_word"]["commit"] == "台灣"
    assert _texts(predict_states["predict_after_word"]) == ["人", "的"]


def test_picking_a_prediction_commits_it_and_does_not_chain(predict_states):
    """max_iterations 1: 選著預測的詞了後選單愛消失, 袂一直跳。"""
    assert predict_states["predict_commit_prediction"]["commit"] == "人"
    assert predict_states["predict_after_prediction"]["count"] == 0


def test_typing_over_an_open_prediction_menu_composes_normally(predict_states):
    state = predict_states["predict_then_type"]
    assert state["preedit"] == "li"
    assert state["count"] > 0


def test_prediction_switch_off_shows_no_followers(predict_states):
    assert predict_states["predict_off"]["count"] == 0
