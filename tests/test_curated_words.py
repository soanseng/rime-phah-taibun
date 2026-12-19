"""Words the curated sources write as one hyphenated word (they outrank the corpora)."""

from scripts.curated_words import (
    is_joined,
    kipsutian_words,
    read_joined_words,
    supplement_words,
    taigitv_words,
    write_joined_words,
)


def test_joined_means_every_syllable_hyphenated_and_no_space():
    assert is_joined("電影", "tiān-iánn")
    assert is_joined("輾的", "lián--ê")  # light-tone marker still joins
    assert not is_joined("人工智慧", "jîn-kang tì-huī")  # two words written apart
    assert not is_joined("真好", "tsin hó")
    assert not is_joined("電影", "tiān-iánn-á")  # syllables do not line up with the text
    assert not is_joined("鬥", "tàu")  # one syllable is no word to join
    assert not is_joined("ba-sóng管", "ba-sóng-kuán")  # romanized Han-Lo terms stay out


def test_kipsutian_headwords_with_a_hyphenated_variant(tmp_path):
    csv_path = tmp_path / "kautian.csv"
    csv_path.write_text(
        "詞目類型,漢字,羅馬字\n"
        "主詞目,免驚,bián-kiann\n"
        "主詞目,今仔日,kin-á-ji̍t/kin-á-li̍t\n"
        "主詞目,真好,tsin hó\n"
        "近反義詞不單列詞目者,我欲,gua-beh\n",
        encoding="utf-8",
    )
    assert set(kipsutian_words(csv_path)) == {"免驚", "今仔日"}


def test_taigitv_snapshot_keeps_only_words_written_joined(tmp_path):
    snapshot = tmp_path / "taigitv.tsv"
    snapshot.write_text(
        "31\t奈米\tnāi-bí\t奈米\t科技\n273\t人工智慧\tjîn-kang tì-huī\t人工智慧\t科技\n",
        encoding="utf-8",
    )
    assert set(taigitv_words(snapshot)) == {"奈米"}


def test_supplement_names_are_hyphenated_words(tmp_path):
    (tmp_path / "行政區.csv").write_text("漢字,臺灣台語羅馬字\n司法院,Su-huat-īnn\n加油,ka iû\n", encoding="utf-8")
    assert set(supplement_words(tmp_path)) == {"司法院"}


def test_written_file_names_the_first_source_and_round_trips(tmp_path):
    out = tmp_path / "joined.tsv"
    counts = write_joined_words(out, [("教典", ["電影", "天氣"]), ("地名", ["天氣", "三甲"])])
    assert counts == {"教典": 2, "地名": 2}
    assert out.read_text(encoding="utf-8").splitlines() == ["三甲\t地名", "天氣\t教典", "電影\t教典"]
    assert read_joined_words(out) == {"三甲", "天氣", "電影"}
