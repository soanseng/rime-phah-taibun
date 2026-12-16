# ruff: noqa: RUF003
"""國教院詞條審核表: 欠的讀音佮新詞先入表, 人審 apply 才入字典。"""

from scripts.build_naer_review import entries, find_candidates, load_review, main, merge_candidates, write_review

DICT = [("就是", "tsiu7 si7", 5000), ("台語", "tai5 gi2", 6000), ("你", "li2", 3000)]
IDENTITY = [
    ("就是", "tioh8-si7", 99),  # 字典有詞、無這个讀音
    ("就是", "tsiu7-si7", 50),  # 字典有
    ("雙語", "siang1-gi2", 25),  # 新詞
    ("臺語", "tai5-gi2", 40),  # 臺＝台, 字典有
    ("轉來", "tng2--lai5", 9),  # 輕聲交予輕聲管線
    ("你", "lir2", 2),  # 次數傷少
    ("阿", "a1", 9),  # 單字新詞莫收
]


def test_candidates_are_missing_readings_and_new_words():
    assert find_candidates(IDENTITY, DICT) == [("就是", "tioh8 si7", "讀音", 99), ("雙語", "siang1 gi2", "新詞", 25)]


def test_merge_keeps_human_decisions_and_refreshes_counts(tmp_path):
    review = {("就是", "tioh8 si7"): ["就是", "tioh8 si7", "讀音", "80", "apply", "人審: 口語 tio̍h-sī"]}
    added = merge_candidates(review, find_candidates(IDENTITY, DICT))
    assert added == 1
    assert review[("就是", "tioh8 si7")] == ["就是", "tioh8 si7", "讀音", "99", "apply", "人審: 口語 tio̍h-sī"]
    assert review[("雙語", "siang1 gi2")][4] == "pending"

    path = tmp_path / "review.tsv"
    write_review(path, review)
    assert load_review(path) == review


def test_only_apply_rows_become_dictionary_entries(tmp_path):
    review = {
        ("就是", "tioh8 si7"): ["就是", "tioh8 si7", "讀音", "99", "apply", "x"],
        ("阿芬", "a1 hun1"): ["阿芬", "a1 hun1", "新詞", "21", "deny", "人名"],
        ("雙語", "siang1 gi2"): ["雙語", "siang1 gi2", "新詞", "25", "pending", ""],
    }
    assert entries(review) == ["naer\t就是\ttioh8 si7\t600"]
    path = tmp_path / "review.tsv"
    write_review(path, review)
    out = tmp_path / "entries.tsv"
    main(["entries", "--review", str(path), "--output", str(out)])
    assert out.read_text(encoding="utf-8") == "naer\t就是\ttioh8 si7\t600\n"
