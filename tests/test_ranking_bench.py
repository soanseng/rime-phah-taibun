# ruff: noqa: RUF001
"""候選排序評測的計分 (scripts/ranking_bench.py) 佮語料機率模型 (scripts/build_language_weights.py)。"""

import math
from collections import Counter
from pathlib import Path

import pytest
import yaml

import scripts.build_language_weights as LW
import scripts.ranking_bench as RB
from scripts.build_language_weights import (
    CORPUS_VARIANTS,
    RunCounts,
    UsageRespeller,
    Word,
    collocation_values,
    language_weights,
    moe_variants,
)
from scripts.naer_typing_bench import BenchRow

HEADER = ("naer_ID", "例句漢字", "例句臺羅")
# ID 由 is_holdout (雜湊) 決定: 100022、100034、100039、100048 是 held-out
TRAIN_A = ("TA23_100000", "我食飯。", "guá tsia̍h-pn̄g.")
TRAIN_B = ("TA23_100001", "你食糞，", "lí tsia̍h-pún,")
LEAK = ("TA23_100039", "我食飯。", "guá tsia̍h-pn̄g.")  # 佮訓練句全文相仝
HOLD1 = ("TA23_100022", "我食粥。", "guá tsia̍h tsing.")
HOLD2 = ("TA23_100034", "鴨仔食粥", "ah-á tsia̍h tsing")
UNALIGNED = ("TA23_100048", "123", "it-ji-sann")

ROOT = Path(__file__).resolve().parent.parent


def _item(item_id: str, layer: str, group: int, hanzi: str) -> RB.Item:
    syllables = tuple(f"s{i}1" for i in range(len(hanzi)))
    row = BenchRow(item_id, hanzi, syllables, (False,) * len(hanzi))
    return RB.Item(item_id, layer, group, row, "", "'".join(s.rstrip("1") for s in syllables))


def test_gain_counts_fixes_and_wrong_overrides_separately():
    """0C 的評測法: 修好幾个、拍歹幾个愛分開算, 淨增益 = 修正 - 錯誤覆寫。"""
    items = [_item(f"i{k}", "clause", k // 2, "好") for k in range(6)]
    before = {"i0": False, "i1": False, "i2": True, "i3": False, "i4": True, "i5": True}
    after = {"i0": True, "i1": False, "i2": False, "i3": True, "i4": True, "i5": True}
    gain = RB.net_gain(items, before, after, "clause")
    assert (gain["n"], gain["fixes"], gain["breaks"]) == (6, 2, 1)
    assert gain["net_pp"] == pytest.approx(100 / 6, abs=0.001)
    assert gain["low"] <= gain["net_pp"] <= gain["high"]


def test_gain_ignores_other_layers_and_is_reproducible():
    items = [_item("a", "short", 0, "好"), _item("b", "word", 0, "好"), _item("c", "short", 1, "好")]
    before = {"a": False, "b": False, "c": False}
    after = {"a": True, "b": True, "c": False}
    first = RB.net_gain(items, before, after, "short")
    assert (first["n"], first["fixes"], first["breaks"], first["net_pp"]) == (2, 1, 0, 50.0)
    assert first == RB.net_gain(items, before, after, "short")


def test_rank_is_where_the_gold_first_appears():
    item = RB.Item("x", "clause", 0, BenchRow("x", "食飯", ("tsiah8", "png7"), (False, False)), "", "tsiah'png")
    cands = [
        RB.Candidate("食飯", "sentence", -1.0, "tsiah8 png7"),
        RB.Candidate("食飯", "sentence", -2.0, "tsiah8 png7"),
    ]
    assert RB.hit_rank(item, [RB.Candidate("食堂", "sentence", -1.0, "")]) is None
    assert RB.hit_rank(item, [RB.Candidate("食堂", "sentence", -1.0, ""), *cands]) == 2
    # 漢羅寫法照 same_hanlo: 羅馬字詞拼出金標讀音嘛算著, 讀音毋著 (púng) 就無算
    assert RB.hit_rank(item, [RB.Candidate("食pn̄g", "sentence", -1.0, "")]) == 1
    assert RB.hit_rank(item, [RB.Candidate("食púng", "sentence", -1.0, "")]) is None


def test_split_keeps_the_final_test_apart_and_drops_leaked_sentences(monkeypatch):
    monkeypatch.setattr(RB, "DEFAULT_LIMIT", 1)
    rows = [HEADER, TRAIN_A, TRAIN_B, LEAK, UNALIGNED, HOLD1, HOLD2]
    # 雜湊順序: 100022 佇 100034 前 → 頭 1 句 dev、後 1 句 test
    assert [r.naer_id for r in RB.split_rows(rows, "dev")] == ["TA23_100022"]
    assert [r.naer_id for r in RB.split_rows(rows, "test")] == ["TA23_100034"]
    # LEAK (100039) 是 held-out, 若無剔掉就會佇 dev 看著訓練句的仝文
    assert len(RB.split_rows(rows, "dev")) == 1


def test_items_take_context_from_the_previous_clause_and_flag_ambiguity():
    rows = [
        HEADER,
        # 訓練句: 食飯、食糞 攏是 tsiah-pn̄g, 逐个詞出現佇兩个文件群組 (ID 連號 50 个一組)
        # → 免調讀音 tsiah'pn̄g 是困難同音
        ("TA23_100000", "我食飯。", "guá tsia̍h-pn̄g."),
        ("TA23_100050", "你食糞。", "lí tsia̍h-pn̄g."),
        ("TA23_100100", "伊食飯。", "i tsia̍h-pn̄g."),
        ("TA23_100150", "咱食糞。", "lán tsia̍h-pn̄g."),
        ("TA23_100021", "鴨仔食飽", "ah-á tsia̍h-pá"),
        ("TA23_100022", "我食飯矣", "guá tsia̍h-pn̄g --ah"),
    ]
    items = RB.make_items(rows, "dev")
    clause = next(i for i in items if i.layer == "clause")
    assert (clause.context, clause.keys) == ("鴨仔食飽", "gua'tsiah'png'ah")  # 連號 ID = 仝篇的頂一句
    short = next(i for i in items if i.layer == "short")
    assert (short.row.hanzi, short.keys, short.context) == ("食飯", "tsiah'png", "我")
    # 矣 是單音節, 毋入短詞層
    assert [i.layer for i in items] == ["clause", "short"]


def test_typo_swaps_one_letter_for_a_qwerty_neighbour():
    keys = "tsiah'png"
    for seed in ("a", "b", "c", "d"):
        broken = RB.typo(keys, seed)
        diff = [(a, b) for a, b in zip(keys, broken, strict=True) if a != b]
        assert len(diff) == 1 and diff[0][1] in RB.NEIGHBOURS[diff[0][0]]
    assert RB.typo(keys, "same") == RB.typo(keys, "same")


def test_dump_parser_keeps_the_first_of_repeated_texts():
    text = "a\tsentence\t-1.0\t食飯\tx\na\tsentence\t-2.0\t食飯\ty\na\tphrase\t-3.0\t食堂\tz\n"
    cands = RB.parse_dump(text)["a"]
    assert [c.text for c in cands] == ["食飯", "食堂"]
    assert (cands[0].weight, cands[0].code) == (-1.0, "x")


def test_coverage_counts_gold_within_the_top_n():
    items = [_item("a", "clause", 0, "好"), _item("b", "clause", 0, "好"), _item("c", "short", 0, "好")]
    rank = {"a": 1, "b": 8, "c": None}
    assert RB.coverage(items, rank, "clause") == {1: 0.5, 4: 0.5, 8: 1.0, 16: 1.0}
    assert RB.coverage(items, rank, "short") == {1: 0.0, 4: 0.0, 8: 0.0, 16: 0.0}


def _word(text: str) -> Word:
    word = Word(text)
    word.reading = "x1"
    return word


def test_collocation_value_is_log_lift_over_independence():
    def run(*runs):
        counts = RunCounts()
        for words in runs:
            counts.add([_word(w) for w in words])
        return counts

    # 甲後壁干焦接乙: P(乙|甲) = P(乙) = 1 → lift 1, 無收
    assert collocation_values(run(*[("甲", "乙")] * 10), discount=0.0) == {}
    mixed = run(*[("甲", "乙")] * 8, *[("甲", "丁")] * 2, *[("丙", "丁")] * 10)
    lift = collocation_values(mixed, discount=0.0)["甲乙"]
    assert lift == pytest.approx(math.log(0.8 / 0.4))  # P(乙|甲) = 8/10, P(乙) = 8/20


def test_weights_follow_corpus_counts_and_keep_roman_words_under_their_hanzi():
    entries = [
        ("好", "ho2", 5000),
        ("好", "ho2", 5000),
        ("恁", "lin2", 100),
        ("hó", "ho2", 4000),
        ("tsit-ê", "tsit8 e5", 1),
    ]
    counts = Counter({("好", "ho2"): 100, ("恁", "lin2"): 900})
    first, again, lin, roman, missing = language_weights(entries, counts)
    assert lin > first > 0  # 恁 900 擺、好 100 擺
    assert first == again  # 仝詞條出現兩擺 → 仝權重
    assert roman == pytest.approx(first * 4000 / 5000, rel=0.05)  # hó 綴好, 比例照舊
    assert 0 < missing < lin  # 語料無的詞條愛猶會使打出來, 毋過排佇有語料的後壁


def test_moe_variants_map_onto_the_standard_spelling(tmp_path):
    path = tmp_path / "700.csv"
    path.write_text(
        '"編號",建議用字,音讀,又音,對應華語,用例,異用字\n179,佮,kah,kap,與,"我佮你",及、甲\n201,跤,kha,,腳,跤手,腳\n',
        encoding="utf-8",
    )
    # 又音 (kap) 嘛算: 佮 有 kah、kap 兩个讀音
    assert moe_variants(path) == {
        ("及", "kah4"): "佮",
        ("及", "kap4"): "佮",
        ("甲", "kah4"): "佮",
        ("甲", "kap4"): "佮",
        ("腳", "kha1"): "跤",
    }
    assert all(len(old) == len(new) for (old, _), new in CORPUS_VARIANTS.items())


def test_respeller_only_remaps_a_character_the_standard_spelling_actually_wins():
    """佮→甲 是對詞對推出來的, 定定錯: 國教院訓練句內底新字愛比舊字捷用 RESPELL_RATIO 倍才會使。"""
    pairs = {
        ("佮", "kah4"),
        ("甲", "kah4"),
        ("拇某", "bu2 boo2"),
        ("母某", "bu2 boo2"),
        ("予", "hoo7"),
        ("互", "hoo7"),
        ("佮意", "kah4 i3"),
    }
    ortho = {("甲班", "kah4 pan1"): "佮班", ("拇某", "bu2 boo2"): "母某"}
    variants = {("互", "hoo7"): "予"}
    usage = Counter({("甲", "kah4"): 10, ("佮", "kah4"): 10 * LW.RESPELL_RATIO, ("拇", "bu2"): 50, ("母", "bu2"): 1})
    respell = UsageRespeller(pairs, ortho, variants, usage)
    # 字對的 (互→予) 愛用例贏; 詞對的 (拇某、甲班) 無論按呢攏留, 因为伊是整詞對整詞
    assert respell.ortho == {("甲班", "kah4 pan1"): "佮班", ("拇某", "bu2 boo2"): "母某", ("互", "hoo7"): "予"}
    # 母→拇 用例無贏 (拇 干焦 1 擺); 互→予 (教育部異用字, 用例 0:0) 佮 甲→佮 攏留
    assert respell.char_map == {("甲", "kah4"): "佮", ("互", "hoo7"): "予"}
    assert respell.pieces("甲", "kah4") == ["佮"]
    assert [str(w) for w in respell.pieces("互", "hoo7")] == ["予"]
    # 詞佇辭典內底就照一个詞, 讀音歸佇詞頂懸
    whole = respell.pieces("佮意", "kah4 i3")
    assert whole is not None and [(str(w), w.reading) for w in whole] == [("佮意", "kah4 i3")]


@pytest.mark.parametrize("schema", ["phah_taibun", "phah_taibun_telex"])
def test_shipped_schema_uses_the_scoring_constants(schema):
    """字典權重佮搭配表是照這幾个常數做的 (rerank_sim 嘛讀仝一組), schema 改了愛兩爿仝步。"""
    config = yaml.safe_load((ROOT / "schema" / f"{schema}.schema.yaml").read_text(encoding="utf-8"))
    grammar = {k: v for k, v in config["grammar"].items() if k.endswith("_penalty")}
    assert grammar == {
        "collocation_penalty": LW.PENALTY,
        "non_collocation_penalty": LW.PENALTY,
        "weak_collocation_penalty": LW.PENALTY,
    }
    assert config["translator"]["max_homophones"] == LW.MAX_HOMOPHONES
    assert config["translator"]["contextual_suggestions"] is True


def test_rerank_only_moves_among_scored_sentences():
    """整詞頭名、無分數的漢羅頭名照舊; 整句內底才照「引擎分數 + 係數 x 模型」換。"""
    from scripts.rerank_sim import aligned, rerank_real

    sent = [("食飯", -5.0, "sentence", "tsiah8 png7"), ("食糞", -6.0, "sentence", "tsiah8 png7")]
    scores = {"食飯": -9.0, "食糞": -1.0}
    assert rerank_real(sent, scores, 0.0) == "食飯"
    assert rerank_real(sent, scores, 1.0) == "食糞"
    assert rerank_real([("食堂", -9.0, "phrase", ""), *sent], scores, 1.0) == "食堂"
    assert rerank_real([("食pn̄g", -1.0, "sentence", "tsiah8 png7"), *sent], scores, 1.0) == "食pn̄g"
    assert rerank_real([], scores, 1.0) == ""
    assert aligned("食飯", "tsiah8 png7") and not aligned("食pn̄g", "tsiah8 png7")


def test_char_model_scores_characters_regardless_of_word_boundaries():
    """字元模型: 詞界佮讀音攏無影響, 語料較捷看著的字序分數較懸。"""
    from scripts.rerank_sim import Trigram, chars

    assert chars((("食飯", "tsiah8 png7"), ("矣", "ah4"))) == chars((("食", "x"), ("飯矣", "y")))
    sentences = [chars((("食飯", ""),))] * 3 + [chars((("食糞", ""),))]
    model = Trigram(sentences, {("食", ""): 1, ("飯", ""): 1, ("糞", ""): 1})
    assert model.log_p(chars((("食飯", ""),))) > model.log_p(chars((("食糞", ""),)))


def test_build_candidate_sentences_are_word_reading_pairs(monkeypatch, tmp_path):
    """語言模型用 (詞, 讀音) 查表: 若回傳 Word 字串, 查表全部落空, 模型靜靜退化做辭典權重。"""
    base = type("Base", (), {"dict_pairs": set(), "ortho": {}, "char_map": {}})()
    monkeypatch.setattr(LW.Respeller, "from_files", classmethod(lambda cls, *args: base))
    monkeypatch.setattr(LW, "moe_variants", lambda path: {})
    monkeypatch.setattr(LW, "naer_pairs", lambda data: [])
    monkeypatch.setattr(LW, "corpus_runs_by_source", lambda data, respell: [(2, [_word("食"), _word("飯")])])
    _, _, sentences = LW.build_candidate(
        tmp_path, LW.usage_respeller(tmp_path, tmp_path / "d.yaml"), with_sentences=True
    )
    assert sentences == [[("食", "x1"), ("飯", "x1")]] * 2


def test_unseen_dictionary_word_beats_gluing_its_frequent_parts():
    """語料無看過的詞 (á無) 袂使輸予常用單字硬鬥 (仔+無): 長詞不敗。"""
    entries = [("仔", "a2", 2866), ("無", "bo5", 3842), ("á無", "a2 bo5", 15256)]
    counts = Counter({("仔", "a2"): 20000, ("無", "bo5"): 75000})
    a, bo, word = language_weights(entries, counts)
    assert math.log(word / 1e8) > math.log(a / 1e8) + math.log(bo / 1e8) + LW.PENALTY


def test_unseen_variant_spelling_stays_below_the_recommended_words():
    """詞典的非推薦寫法整詞 (無欲給) 袂使贏推薦寫法的兩詞 (無欲+共)。"""
    entries = [("無欲", "bo5 beh4", 8146), ("共", "ka7", 3025), ("無欲給", "bo5 beh4 ka7", 29)]
    counts = Counter({("無欲", "bo5 beh4"): 146, ("共", "ka7"): 26000})

    class Respell:
        def pieces(self, han, tl):
            return ["無欲", "共"] if han == "無欲給" else None

    want, ka, variant = language_weights(entries, counts, Respell())
    assert math.log(variant / 1e8) < math.log(want / 1e8) + math.log(ka / 1e8) + LW.PENALTY


def test_converting_an_already_converted_dictionary_is_refused(tmp_path):
    source = tmp_path / "d.yaml"
    source.write_text("---\nname: d\n...\n好\tho2\t5\n", encoding="utf-8")
    LW.rewrite_dict(source, source, Counter({("好", "ho2"): 3}))
    with pytest.raises(SystemExit, match="語料機率"):
        LW.rewrite_dict(source, source, Counter({("好", "ho2"): 3}))


def test_curated_weights_come_from_the_saved_copy_once_the_dictionary_is_converted(tmp_path):
    """網頁選詞佮讀台文延伸詞照原本權重; 副本佮字典對袂起來愛擋, 毋通恬恬用舊的。"""
    source = tmp_path / "d.yaml"
    source.write_text("---\nname: d\n...\n好\tho2\t5000\n", encoding="utf-8")
    assert LW.curated_dict_path(source, tmp_path) == source
    copy = tmp_path / LW.CURATED_NAME
    copy.write_bytes(source.read_bytes())
    LW.rewrite_dict(source, source, Counter({("好", "ho2"): 3}))
    assert LW.curated_dict_path(source, tmp_path) == copy
    copy.write_text("---\nname: d\n...\n恁\tlin2\t1\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="build_all"):
        LW.curated_dict_path(source, tmp_path)
