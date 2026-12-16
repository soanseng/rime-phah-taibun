# ruff: noqa: RUF002
"""同字異音提示: 一字有幾若音 (作 tsoh／tsok) 時, 候選愛看會出差別。

homograph_hints.txt 予 phah_taibun_homograph 佇單字候選的讀音後壁補
「文白·例詞」佮其他讀音, 用者毋免查字典就知影 作 [tsoh] 是 作田、另讀 tsok 是 作用。
"""

from scripts.build_homograph_hints import build_hints, load_identity_counts, load_kipsutian_tags, main

DICT_ROWS = [
    ("作", "tsoh4", 2209),
    ("作", "tsok4", 1452),
    ("作田", "tsoh4 tshan5", 5000),
    ("種作", "tsing3 tsoh4", 6000),
    ("作穡", "tsoh4 sit4", 4000),
    ("作用", "tsok4 iong7", 8432),
    ("作用", "tso3 iong7", 7724),
    ("製作", "tse3 tsok4", 7000),
    ("作業員", "tsok4 giap8 uan5", 99999),
    ("重", "tang7", 2997),
    ("重", "tiong7", 2660),
    ("重", "thiann7", 160),
    ("食", "tsiah8", 9000),
    ("食飯", "tsiah8 png7", 9000),
]


def by_key(rows):
    return {(c, r): (t, ex) for c, r, t, ex in rows}


def test_each_reading_gets_its_own_example_words():
    hints = by_key(build_hints(DICT_ROWS, {}))
    # 例詞讀音愛對齊: 作用 tso3 毋是 tsok4 的例; 三字詞 作業員 權重懸嘛毋做例 (短、好認)
    assert hints[("作", "tsoh4")] == ("", "種作、作田")
    assert hints[("作", "tsok4")] == ("", "作用、製作")


def test_corpus_usage_outranks_dictionary_weight_for_examples():
    """國教院／iCorpus 實際用著的詞先做例: 作穡 比 作田 較捷看著。"""
    hints = by_key(build_hints(DICT_ROWS, {}, {("作穡", "tsoh4 sit4"): 16}))
    assert hints[("作", "tsoh4")] == ("", "作穡、種作")


def test_rare_and_single_readings_get_no_hint():
    """重 thiann7 (權重 160) 罕用; 食 干焦一音 — 攏毋加, 免予候選窗變亂。"""
    keys = {(c, r) for c, r, _, _ in build_hints(DICT_ROWS, {})}
    assert ("重", "thiann7") not in keys
    assert all(c != "食" for c, _ in keys)


def test_readings_listed_strongest_first_with_wen_bai_tag():
    tags = {("作", "tsoh4"): "白", ("作", "tsok4"): "文"}
    rows = [r for r in build_hints(DICT_ROWS, tags) if r[0] == "作"]
    assert [(r[1], r[2]) for r in rows] == [("tsoh4", "白"), ("tsok4", "文")]


def test_kipsutian_tags_keep_only_wen_bai_and_make_tones_explicit(tmp_path):
    csv_path = tmp_path / "kip.csv"
    csv_path.write_text(
        "\ufeffHanLoTaibunKip,KipInput\n作,tsoh(白)\n作,tsok(文)\n重,tang7(白)\n大,ta1(替)\n作田,tsoh-tshan5\n",
        encoding="utf-8",
    )
    assert load_kipsutian_tags(csv_path) == {
        ("作", "tsoh4"): "白",
        ("作", "tsok4"): "文",
        ("重", "tang7"): "白",
    }


def test_identity_counts_sum_files_and_skip_light_tone(tmp_path):
    a = tmp_path / "a.tsv"
    b = tmp_path / "b.tsv"
    a.write_text("作穡\ttsoh4-sit4\t3\n", encoding="utf-8")
    b.write_text("作穡\ttsoh4-sit4\t2\n轉來\ttng2--lai5\t9\n", encoding="utf-8")
    assert load_identity_counts([a, b]) == {("作穡", "tsoh4 sit4"): 5}


def test_cli_writes_tsv(tmp_path):
    dict_path = tmp_path / "phah_taibun.dict.yaml"
    body = "\n".join(f"{t}\t{c}\t{w}" for t, c, w in DICT_ROWS)
    dict_path.write_text(f"---\nname: phah_taibun\n...\n{body}\n", encoding="utf-8")
    out = tmp_path / "homograph_hints.txt"
    main(["--dict", str(dict_path), "--output", str(out)])
    assert out.read_text(encoding="utf-8").splitlines() == [
        "作\ttsoh4\t\t種作、作田",
        "作\ttsok4\t\t作用、製作",
        "重\ttang7\t\t",
        "重\ttiong7\t\t",
    ]
