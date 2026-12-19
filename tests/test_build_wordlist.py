"""Wordlist generation for whole-sentence romanization word boundaries."""

from scripts.build_wordlist import generate_wordlist


def test_generates_cjk_words_one_syllable_per_character(tmp_path):
    dict_file = tmp_path / "dict.yaml"
    dict_file.write_text(
        "---\nname: phah_taibun\n...\n"
        "台語\ttai5 gi2\t100\n"  # multi-syllable CJK: keep
        "是按怎\tsi7 an2 tsuann2\t90\n"  # 3-syllable CJK: keep
        "人\tlang5\t80\n"  # single syllable: keep (sentence leftovers get a tone)
        "𪜶\tin1 tsit4\t75\n"  # syllables ≠ characters: skip
        "做的\ttso3  e5\t70\n"  # lighttone double space: keep, normalized
        "sī-án\tlang5\t60\n"  # non-CJK text: skip
        "轉--來\ttng2  lai5\t50\n",  # lighttone-marked text: skip
        encoding="utf-8",
    )
    out = tmp_path / "phah_taibun.wordlist"
    generate_wordlist(dict_file, out)
    lines = out.read_text(encoding="utf-8").splitlines()
    assert lines == ["人\tlang5", "做的\ttso3 e5", "台語\ttai5 gi2", "是按怎\tsi7 an2 tsuann2"]


def test_text_the_corpora_write_across_a_word_boundary_is_marked_phrase(tmp_path):
    """語料手寫的詞界: 我欲 (我 beh 分開寫) 是片語, 標 ~; 電影、是按怎 (連寫較濟抑差無濟)、無出現的仍是詞。"""
    dict_file = tmp_path / "dict.yaml"
    dict_file.write_text(
        "---\nname: phah_taibun\n...\n"
        "我欲\tgua2 beh4\t50\n電影\ttian7 iann2\t40\n是按怎\tsi7 an2 tsuann2\t30\n"
        "朋友\tping5 iu2\t20\n真好\ttsin1 ho2\t10\n會使\te7 sai2\t5\n會使\te7  su2\t4\n",
        encoding="utf-8",
    )
    boundaries = tmp_path / "word_boundaries.tsv"
    boundaries.write_text(
        "我欲\t1\t252\n電影\t169\t0\n是按怎\t81\t99\n真好\t56\t755\n會使\t0\t1\n",  # 會使: one sighting is not evidence
        encoding="utf-8",
    )
    out = tmp_path / "phah_taibun.wordlist"
    generate_wordlist(dict_file, out, boundaries)
    lines = out.read_text(encoding="utf-8").splitlines()
    assert lines == [
        "我欲\t~gua2 beh4",
        "是按怎\tsi7 an2 tsuann2",
        "會使\te7 sai2|e7 su2",
        "朋友\tping5 iu2",
        "真好\t~tsin1 ho2",
        "電影\ttian7 iann2",
    ]


def test_text_a_curated_source_writes_hyphenated_stays_a_word_whatever_the_corpora_write(tmp_path):
    """教典、地名等編輯家己連字號的詞 (免驚 mián-kiann) 是官方的詞: 語料濟濟分開寫 (28:197) 也愛有連字號;
    無列的 (真好、我欲) 猶是看語料。"""
    dict_file = tmp_path / "dict.yaml"
    dict_file.write_text(
        "---\nname: phah_taibun\n...\n免驚\tbian2 kiann1\t50\n真好\ttsin1 ho2\t40\n我欲\tgua2 beh4\t30\n",
        encoding="utf-8",
    )
    boundaries = tmp_path / "wb.tsv"
    boundaries.write_text("免驚\t28\t197\n真好\t56\t755\n我欲\t1\t252\n", encoding="utf-8")
    out = tmp_path / "phah_taibun.wordlist"
    generate_wordlist(dict_file, out, boundaries, {"免驚"})
    assert out.read_text(encoding="utf-8").splitlines() == [
        "免驚\tbian2 kiann1",
        "我欲\t~gua2 beh4",
        "真好\t~tsin1 ho2",
    ]


def test_multiple_readings_pipe_joined(tmp_path):
    dict_file = tmp_path / "dict.yaml"
    dict_file.write_text(
        "---\nname: phah_taibun\n...\n大志\ttai7 tsi3\t10\n代誌\ttai7 tsi3\t20\n代誌\tdai7 tsi3\t5\n",
        encoding="utf-8",
    )
    out = tmp_path / "phah_taibun.wordlist"
    generate_wordlist(dict_file, out)
    lines = out.read_text(encoding="utf-8").splitlines()
    # one row per word, readings deduped and pipe-joined heaviest first:
    # toneless 全羅 typing takes the first reading the keys spell
    assert lines == ["代誌\ttai7 tsi3|dai7 tsi3", "大志\ttai7 tsi3"]
