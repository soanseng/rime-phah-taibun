"""讀台文 (docs/thak) 羅→漢轉換核心的回歸斷言, 佇 monorepo 內照常會跑."""

import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_romanization_to_hanji_regression_suite_passes():
    if shutil.which("bun") is None:
        pytest.skip("bun 未安裝")
    r = subprocess.run(
        ["bun", "scripts/thak/regress-r2h.mjs"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=600,
    )
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
    assert "ALL PASS" in r.stdout


def test_article_official_reading_r2h_regression_passes():
    """讀文章官方讀音 (vocab + 段落 readings) 逐詞羅→漢 exact-match 未退化."""
    if shutil.which("bun") is None:
        pytest.skip("bun 未安裝")
    r = subprocess.run(
        ["bun", "scripts/thak/article-r2h.mjs"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=600,
    )
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
    assert "exact-match" in r.stdout


def test_public_bundle_has_post_build_steps_applied():
    """build.py 了後的兩个後處理愛攏有套: build-lexfix (教典讀音修正) 佮 build-runi
    (讀音條件化 unigram)。漏掉的話 lim→lim (毋是 啉)、一 變 it8, 回歸測試掠袂著。"""
    import json

    bundle = REPO_ROOT / "docs" / "thak" / "data-public"
    lm = json.loads((bundle / "bigrams.json").read_text(encoding="utf-8"))
    assert lm.get("runi"), "bigrams.json 欠 runi: 愛跑 bun scripts/thak/build-runi.mjs"
    assert "啉\tlim" in lm["runi"]
    d = json.loads((bundle / "dict.json").read_text(encoding="utf-8"))
    assert "it4" in d["一"]["r"] and "it8" not in d["一"]["r"], "欠 build-lexfix"
    assert "siong1" in d["相"]["r"], "欠 build-lexfix"


def test_public_bundle_marks_non_lexical_extension_words_for_segmentation():
    """segment() 靠 f 標記共「毋是詞」的延伸詞加成本: 語料片語 (new_phrases.txt,
    逐 (詞, 讀音) 攏對著才算: 的上/嘛無) 佮 台日「沒X」改寫的「袂+動詞」組合
    (袂落 bue7 loh8, 教典無收)。字典來的延伸詞 (不同、初七) 佮教典詞 (袂曉) 無標。
    「袂+動詞」照收 (羅→漢 buē-lo̍h 猶原揣有、網頁試拍字典猶原有), 干焦分詞加成本。"""
    import json

    d = json.loads((REPO_ROOT / "docs" / "thak" / "data-public" / "dict.json").read_text(encoding="utf-8"))
    assert d["的上"].get("f") == 1 and d["嘛無"].get("f") == 1
    assert d["袂落"].get("f") == 1 and d["袂來"].get("f") == 1
    assert "f" not in d["不同"] and "f" not in d["初七"] and "f" not in d["袂曉"]
