"""台語詞 → emoji：審核表、產生的檔、主字典三者要一致。"""

# ruff: noqa: RUF002
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build_taigi_emoji as taigi  # noqa: E402


def test_generated_file_is_current_and_every_word_is_typeable():
    """每个詞愛佇主字典有收（拍會出來）；檔案愛佮審核表仝步。"""
    text, problems = taigi.build()
    assert not problems, problems
    assert taigi.OUTPUT.read_text(encoding="utf-8") == text


def test_hand_reviewed_words_do_not_override_rime_emoji():
    """rime-emoji 已經有的詞（西瓜、冰）免重複，免改伊的結果。"""
    upstream = taigi.upstream_keys()
    generated = {line.split("\t", 1)[0] for line in taigi.OUTPUT.read_text(encoding="utf-8").splitlines()}
    assert not generated & upstream


def test_taigi_only_words_are_covered():
    """華語無仝款講法的台語詞（囡仔、厝、日頭、落雨）才是這份資料存在的原因。"""
    generated = {line.split("\t", 1)[0] for line in taigi.OUTPUT.read_text(encoding="utf-8").splitlines()}
    wanted = {
        "囡仔",
        "厝",
        "日頭",
        "落雨",
        "月娘",
        "尾蝶",
        "海翁",
        "炮仔",
        "雞卵糕",
        "拍球",
        "破病",
        "喙罨",
        "蒜頭",
        "石距",
    }
    assert wanted <= generated
