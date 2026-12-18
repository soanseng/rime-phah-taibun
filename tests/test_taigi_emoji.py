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


def test_review_table_has_no_duplicates_with_rime_emoji():
    """審核表干焦留 rime-emoji 無的詞；重複的 build 會報錯，免得表愈積愈雜。"""
    upstream = taigi.upstream_keys()
    words = [w for w, _, _, _ in taigi.read_source()]
    assert not [w for w in words if w in upstream]
    assert len(words) == len(set(words))


def test_compound_words_carry_a_typing_so_the_real_engine_can_check_them():
    """組合詞愛寫「拍=」，tests/test_real_rime 才有法度驗整詞 emoji 有出現。"""
    text = taigi.SOURCE.read_text(encoding="utf-8")
    for line in text.splitlines():
        if "組合=" in line:
            assert "\t拍=" in line, line


def test_stti_flag_rejects_a_word_missing_from_the_glossary(monkeypatch):
    """備註寫「學科術語」就是頭一擺免查教育部辭典；若術語表無這个詞，build 愛報錯，毋是悄悄放過。"""
    monkeypatch.setattr(taigi, "stti_words", lambda: {"顯微鏡"})
    _, problems = taigi.build()
    assert any("學科術語對譯表無這个詞" in p for p in problems)


def test_taigitv_flag_rejects_a_word_missing_from_the_glossary(monkeypatch):
    """備註寫「台語台新詞」的詞愛佇公視台語台辭庫揣會著，無就 build 報錯。"""
    monkeypatch.setattr(taigi, "taigitv_words", lambda: {"安打"})
    _, problems = taigi.build()
    assert any("公視台語台新詞辭庫無這个詞" in p for p in problems)


def test_taigitv_snapshot_keeps_its_cc_by_attribution():
    """快照隨 repo 發佈，LICENSE 愛有出處佮 CC BY 4.0，毋是光有詞目。"""
    rows = [ln for ln in (taigi.ROOT / "LICENSE").read_text(encoding="utf-8").splitlines() if "taigitv_words.tsv" in ln]
    assert rows
    assert all("CC BY 4.0" in ln and "公視台語台" in ln for ln in rows)


def test_taigitv_words_come_from_the_shared_snapshot():
    """emoji 驗證佮主字典用仝一份快照；快照有的詞就是揣會著。"""
    words = taigi.taigitv_words()
    assert {"矽砂", "超音波"} <= words


def _review_rows():
    review = ROOT / "scripts" / "rime_emoji_review.tsv"
    rows = {}
    for line in review.read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            key, status, *note = line.split("\t")
            rows[key] = (status, "\t".join(note))
    return rows


def test_every_rime_emoji_word_has_a_reviewed_status():
    """rime-emoji 每个華語詞愛有審查狀態，免得「台語版完成」干焦是嘴講。"""
    review = _review_rows()
    upstream = taigi.upstream_keys()
    assert upstream == set(review), (sorted(upstream - set(review))[:10], sorted(set(review) - upstream)[:10])
    assert {status for status, _ in review.values()} <= {"done", "native", "none", "rejected", "skip"}


def test_review_done_examples_really_are_in_the_review_table():
    """done 的例詞愛真的佇審核表；native 的詞愛是主字典拍會出來的詞。"""
    review = _review_rows()
    words = {w for w, _, _, _ in taigi.read_source()}
    dic = taigi.dict_words()
    for key, (status, note) in review.items():
        if status == "done":
            assert note in words, (key, note)
        elif status == "native":
            assert key in dic, key
        elif status == "rejected":
            assert note in {"fw", "amb", "new", "mis"}, (key, note)
