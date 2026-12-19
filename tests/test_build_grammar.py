"""Octagram 搭配表: .gram bytes, boundary keys, respelling, alignment."""

import hashlib

from scripts.build_grammar import (
    BoundaryCounts,
    Respeller,
    aligned_runs,
    encode_key,
    gram_image,
    grammar_keys,
    poj_line_to_tl,
)


def test_gram_image_matches_librime_octagram_build_grammar():
    # md5 of lotem/librime-octagram tools/build_grammar (57d18b9, librime
    # 1.13.1) fed the same `key value` lines: the engine must read our file.
    counts = {"今仔日暗": 5, "日暗時": 12, "暗時欲": 3, "欲$": 7, "一下": 2, "𪜶兜": 9, "ê人": 4}
    image = gram_image(counts)
    assert len(image) == 1068
    assert hashlib.md5(image).hexdigest() == "4b208b71dee2aa1f3762e9449c550645"


def test_encode_key_uses_two_bytes_for_common_cjk_and_escapes_zero_low_byte():
    assert encode_key("你") == bytes((0x4F + 0x40, 0x60))
    assert encode_key("一") == bytes((0xE1, 0x4E + 0x40))  # U+4E00: low byte 0
    assert encode_key("a$") == b"a$"
    assert encode_key("𪜶")[0] & 0xF0 == 0xE0  # outside U+4000-9FFF: length-prefixed


def test_grammar_keys_cover_what_octagram_queries_at_each_boundary():
    keys = grammar_keys([["今仔日", "暗時", "欲"]])
    # context suffix (1-3 chars) + next-word prefix, total ≤ 4 chars
    for key in ("日暗", "日暗時", "仔日暗", "仔日暗時", "今仔日暗", "時欲", "暗時欲", "日暗時欲"):
        assert keys[key] == 1, key
    assert keys["欲$"] == 1  # sentence end
    assert "今仔日暗時" not in keys  # longer than 4 chars is never queried
    assert "今仔" not in keys  # inside a word is not a boundary


def test_grammar_keys_do_not_cross_runs():
    keys = grammar_keys([["伊"], ["我", "好"]])
    assert "伊我" not in keys
    assert keys["我好"] == 1
    assert keys["伊$"] == 1


def _respeller():
    dict_pairs = {("一个", "tsit8 e5"), ("个", "e5"), ("人", "lang5"), ("暗時", "am3 si5"), ("一", "tsit8")}
    ortho = {("一個", "tsit8 e5"): "一个", ("三個", "sann1 e5"): "三个"}
    return Respeller(dict_pairs, ortho)


def test_respeller_maps_corpus_words_to_texts_the_engine_can_compose():
    """The grammar is only ever queried with dictionary texts: a corpus word
    the dictionary cannot produce is split into dictionary syllables, or
    breaks the run — misaligned pairs (張 tiong1) never become collocations."""
    respell = _respeller()
    assert respell.pieces("暗時", "am3-si5") == ["暗時"]  # already a dictionary text
    assert respell.pieces("一個", "tsit8-e5") == ["一个"]  # whole-word orthography pair
    assert respell.pieces("個", "e5") == ["个"]  # char map learned from the pairs
    assert respell.pieces("個人", "e5-lang5") == ["个", "人"]  # not a dict word: its syllables are
    assert respell.pieces("張", "tiong1") is None  # misaligned: 張 is never read tiong1 in the dict


def test_respeller_counts_old_spellings_as_the_recommended_one():
    """字典兩種寫法攏有 (舊寫法留做後選): 語料的舊寫法愛算佇推薦寫法,
    若無搭配表會共舊寫法 (甚物) 揀做第一。"""
    respell = Respeller({("啥物", "siann2 mih8"), ("甚物", "siann2 mih8")}, {("甚物", "siann2 mih8"): "啥物"})
    assert respell.pieces("甚物", "siann2-mih8") == ["啥物"]


def test_aligned_runs_break_at_punctuation_and_romanized_words():
    respell = _respeller()
    runs = aligned_runs("一個人，暗時 ê 人", "Tsi̍t ê lâng, àm-sî ê lâng", respell)  # noqa: RUF001
    assert runs == [["一", "个", "人"], ["暗時"], ["人"]]


def test_aligned_runs_break_at_words_the_dictionary_cannot_produce():
    respell = _respeller()
    assert aligned_runs("一個張人", "tsit8 e5 tiong1 lang5", respell) == [["一", "个"], ["人"]]


def test_boundary_counts_tell_one_word_from_two_words_written_apart():
    """暗時 (am-sî) 連寫是一个詞; 个 人 分開寫是兩个詞。字典無整詞的連字號詞
    (個人 e5-lang5 → 个+人) 內底的音節毋是詞界, 嘛愛算連寫。"""
    respell = _respeller()
    counts = BoundaryCounts({"暗時", "个人", "一个"})
    for han, roman in (("暗時", "am3-si5"), ("個 人", "e5 lang5"), ("個人", "e5-lang5"), ("一個 人", "tsit8-e5 lang5")):
        for run in aligned_runs(han, roman, respell) or []:
            counts.add(run)
    assert (counts.joined["暗時"], counts.split["暗時"]) == (1, 0)
    assert (counts.joined["个人"], counts.split["个人"]) == (1, 1)  # one hyphenated, one written apart
    assert (counts.joined["一个"], counts.split["一个"]) == (1, 0)


def test_aligned_runs_drop_unaligned_and_strip_numbering():
    respell = _respeller()
    assert aligned_runs("一個人", "tsit8 e5", respell) is None
    assert aligned_runs("1. 暗時", "1. am3-si5", respell) == [["暗時"]]


def test_aligned_runs_accept_numeric_romanized_words_in_hanlo_text():
    # NMTL/楊允言 漢羅 writes POJ numeric inside the Han line: tone digits are not numbers
    respell = _respeller()
    assert aligned_runs("暗時toa3 人", "am3-si5 tua3 lang5", respell) == [["暗時"], ["人"]]


def test_poj_line_to_tl_keeps_punctuation_outside_the_tone_digit():
    assert poj_line_to_tl("Ū chi̍t ê siâⁿ lī lán chin hn̄g,") == "u7 tsit8 e5 siann5 li7 lan2 tsin hng7,"
    assert poj_line_to_tl("Bok8-su,toa3 chhiaN2") == "bok8-su, tua3 tshiann2"


def test_portable_keys_skip_characters_whose_encoding_differs_between_plugin_versions():
    """librime-octagram before c030e30 (2026-07) encodes code points outside ASCII and
    U+4000-U+9FFF wrongly (Debian/Ubuntu, Weasel, Squirrel still ship that one): a key
    with 𪜶 or ê would miss on one runtime and collide with unrelated keys on the other."""
    from scripts.build_grammar import portable_keys

    kept = portable_keys({"暗時欲": 3, "𪜶兜": 9, "ê人": 4, "tú著": 2, "欲$": 7})
    assert kept == {"暗時欲": 3, "欲$": 7}
