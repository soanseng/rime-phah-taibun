# ruff: noqa: RUF001, RUF002
"""國教院打字基準的拍字鍵佮評分: 真引擎回歸 (test_real_rime_naer) 的基礎愛先正確。"""

from pathlib import Path

from scripts.extract_naer_freq import extract, is_holdout
from scripts.naer_typing_bench import (
    BenchRow,
    bench_rows,
    corpus_tsv_lines,
    keys_poj,
    keys_tl,
    learning_off_patch,
    rates,
    reading_matches,
    score,
    segment_counts,
    text_reading,
)

HEADER = ("naer_ID", "例句漢字", "例句臺羅")
# H4、H7 是 held-out (ID 雜湊 % 10 == 0); A1 毋是
ROWS = [
    HEADER,
    ("H4", "一个人，", "tsi̍t ê lâng,"),
    ("H7", "轉--來食飯", "tńg--lâi tsia̍h-pn̄g"),
    ("A1", "一个人", "tsi̍t ê lâng"),
]


def test_held_out_sentences_never_reach_the_statistics():
    """基準句若入詞頻, 量著的是「背起來」毋是「拍會出來」。"""
    assert is_holdout("H4") and is_holdout("H7") and not is_holdout("A1")
    identity, _, _, used, total = extract(ROWS)
    assert (used, total) == (1, 1)
    assert identity[("人", "lang5")] == 1


def test_bench_takes_only_held_out_aligned_sentences():
    rows, coverage = bench_rows(ROWS)
    assert {r.naer_id for r in rows} == {"H4", "H7"}
    assert coverage == {"held_out": 2, "eligible": 2}
    h7 = next(r for r in rows if r.naer_id == "H7")
    assert h7.hanzi == "轉來食飯"
    assert h7.syllables == ("tng2", "lai5", "tsiah8", "png7")
    assert h7.light == (False, True, False, False)


def test_coverage_counts_held_out_sentences_the_bench_cannot_score():
    """對袂齊的 held-out 句毋入評分, 但愛算入覆蓋率: 否則排掉難句分數反倒升。"""
    rows, coverage = bench_rows([*ROWS, ("H16", "一个人", "tsi̍t ê"), ("H51", "123", "it-ji-sann")])
    assert {r.naer_id for r in rows} == {"H4", "H7"}
    assert coverage == {"held_out": 4, "eligible": 2}


def test_toneless_keys_in_tl_and_in_poj_as_poj_users_type():
    """POJ 用者: ch／chh、oa／oe、eng／ek; ⁿ 拍 nn、o͘ 拍 oo。"""
    row = BenchRow("X", "", ("tsiann3", "tshue7", "ing1", "sik4", "oo1", "hue1"), (False,) * 6)
    assert keys_tl(row) == "tsiann'tshue'ing'sik'oo'hue"
    assert keys_poj(row) == "chiann'chhoe'eng'sek'oo'hoe"


def test_reading_from_commit_checks_tones_except_light_tone():
    row = BenchRow("X", "轉來食飯", ("tng2", "lai5", "tsiah8", "png7"), (False, True, False, False))
    assert reading_matches(row, text_reading("Tńg--lâi tsia̍h-pn̄g."))
    assert reading_matches(row, text_reading("tńg--lai tsia̍h-pn̄g"))  # 輕聲無比調
    assert not reading_matches(row, text_reading("tńg--lâi tsiah-pn̄g"))  # tsiah4 ≠ tsiah8
    assert not reading_matches(row, text_reading("tńg"))
    assert not reading_matches(row, text_reading(""))


def test_benchmark_schema_patch_turns_learning_off():
    """逐句攏 commit; 學習若開, 後句的排序會受前句影響。"""
    schema = "engine:\n  filters:\n    - lua_filter@*a\n    - lua_filter@*phah_taibun_learn\n    - uniquifier\n"
    assert learning_off_patch(schema) == {
        "patch": {"translator/enable_user_dict": False, "engine/filters": ["lua_filter@*a", "uniquifier"]}
    }


def test_shipped_schema_patch_removes_learning_hidden_in_the_chain():
    """learn 佇 phah_taibun_chain 內底: 干焦拍掉獨立的 learn filter 等於無關學習。"""
    schema = (Path(__file__).parent.parent / "schema" / "phah_taibun.schema.yaml").read_text(encoding="utf-8")
    filters = learning_off_patch(schema)["patch"]["engine/filters"]
    assert "lua_filter@*phah_taibun_chain" not in filters
    assert "lua_filter@*phah_taibun_learn" not in filters
    assert filters.index("lua_filter@*phah_taibun_lighttone") < filters.index("lua_filter@*phah_taibun_long_word")
    assert filters[-1] == "uniquifier"


def test_score_reads_first_candidate_of_each_spelling():
    rows, _ = bench_rows(ROWS)
    lines = corpus_tsv_lines(rows)
    assert "H4#tl\t一个人\ttsit'e'lang" in lines and len(lines) == 4
    states = {
        "H4#tl": {"candidates": [{"text": "一个人", "comment": ""}], "commit": "Tsi̍t ê lâng"},
        "H4#poj": {"candidates": [{"text": "一个人", "comment": ""}], "commit": "Tsi̍t ē lâng"},
        "H7#tl": {"candidates": [{"text": "轉來食飯", "comment": ""}], "commit": "tńg--lâi tsia̍h-pn̄g"},
    }
    results = score(rows, states)
    assert results["H4"] == {
        "tl_han": True,
        "tl_hanlo": True,
        "tl_roman": True,
        "tl_seg": [3, 3, 3],  # Tsi̍t ê lâng: 3 詞, 金標 3 詞全對
        "poj_han": True,
        "poj_hanlo": True,
        "poj_roman": False,
        "poj_seg": [3, 3, 3],
    }
    assert results["H7"]["tl_seg"] == [2, 2, 2]  # tńg--lâi │ tsia̍h-pn̄g
    assert results["H7"]["poj_seg"] == [0, 0, 2]  # 無送出: 全錯


def test_segmentation_f1_counts_word_spans():
    """全羅 斷詞: 金標 一个 │ 人 (tsi̍t-ê lâng) 對 送出 tsi̍t ê lâng → 1/3 精確、1/2 召回。"""
    row = BenchRow("X", "一个人", ("tsit8", "e5", "lang5"), (False,) * 3, (2, 1))
    assert segment_counts(row, "Tsi̍t ê lâng") == (1, 3, 2)
    assert segment_counts(row, "tsi̍t-ê lâng") == (2, 2, 2)
    # 音節數無合: 無一个詞段算著, 送出的詞段猶原算預測 (精確度扣分)
    assert segment_counts(row, "tsi̍t-ê") == (0, 1, 2)
    assert segment_counts(row, "tsi̍t ê lâng ah") == (0, 4, 2)
    assert segment_counts(row, "") == (0, 0, 2)
    results = {
        "X": {
            "tl_han": 1,
            "tl_hanlo": 1,
            "tl_roman": 1,
            "poj_han": 1,
            "poj_hanlo": 1,
            "poj_roman": 1,
            "tl_seg": [1, 3, 2],
            "poj_seg": [2, 2, 2],
        }
    }
    assert rates(results)["tl_seg"] == 0.4 and rates(results)["poj_seg"] == 1.0


def test_hanlo_candidate_with_lkk_roman_word_counts_as_right():
    """漢羅模式照 LKK 用字會共某寡詞寫羅馬字 (拄 → tú): 讀音著就算漢字選著。

    干焦比漢字的話, 「申請的過程一tú著困難」會算毋著, 量著的就毋是選字。
    """
    from scripts.naer_typing_bench import same_hanlo

    row = BenchRow(
        "X",
        "一拄著困難",
        ("tsit8", "tu2", "tioh8", "khun3", "lan5"),
        (False,) * 5,
        (1, 1, 1, 2),
    )
    assert same_hanlo("一拄著困難", row)
    assert same_hanlo("一tú著困難", row)
    assert not same_hanlo("一tù著困難", row)  # tu3 ≠ tu2
    assert not same_hanlo("一tú著困", row)
    assert not same_hanlo("一拄著睏難", row)
    light = BenchRow("Y", "講矣", ("kong2", "ah4"), (False, True), (2,))
    assert same_hanlo("講--矣", light)  # 輕聲記號毋是另外一个詞


def test_strict_hanzi_kept_beside_hanlo_compatibility():
    """漢羅相容 (tú 讀音著) 另外報, 嚴格漢字 top-1 毋變: 同音錯字袂使予排序分數虛高。"""
    rows, _ = bench_rows(ROWS)
    states = {
        "H4#tl": {"candidates": [{"text": "一个人", "comment": ""}], "commit": ""},
        "H4#poj": {"candidates": [{"text": "tsi̍t个人", "comment": ""}], "commit": ""},
    }
    h4 = score(rows, states)["H4"]
    assert (h4["tl_han"], h4["tl_hanlo"]) == (True, True)
    assert (h4["poj_han"], h4["poj_hanlo"]) == (False, True)
    assert "tl_hanlo" in rates(score(rows, states))


def test_final_test_split_is_disjoint_from_the_dev_split():
    """開發集 (棘輪、看錯誤調參) 佮最後測試集無重疊: 測試集分數才算泛化。"""
    many = [HEADER] + [(f"H{i}", "一个人", "tsi̍t ê lâng") for i in range(2000)]
    dev, cov = bench_rows(many, limit=5)
    test, cov_t = bench_rows(many, limit=5, split="test")
    assert len(dev) == len(test) == 5
    assert not {r.naer_id for r in dev} & {r.naer_id for r in test}
    assert cov == cov_t
