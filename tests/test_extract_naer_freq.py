# ruff: noqa: RUF001, RUF002
"""國教院例句語料 → 詞身份 (漢字, 讀音) 詞頻。

語料是漢字句佮臺羅句, 無逐詞對齊; 臺羅用空白斷詞、連字符連音節,
所以按音節數共漢字配對, 就會當得著 (漢字詞, 讀音) 的次數 —
這是分得出 作 tsoh／tsok 的證據, 干焦 TL 詞頻做袂到。
"""

import zipfile

from scripts.extract_naer_freq import align_sentence, extract, main, read_xlsx_rows


def test_hanzi_words_pair_with_tl_words_by_syllable_count():
    pairs = align_sentence("有囝的人散無遠，", "ū kiánn ê lâng sàn bô hn̄g,")
    assert pairs == [
        ("有", "u7"),
        ("囝", "kiann2"),
        ("的", "e5"),
        ("人", "lang5"),
        ("散", "san3"),
        ("無", "bo5"),
        ("遠", "hng7"),
    ]


def test_hyphenated_tl_word_keeps_its_hanzi_word_and_unmarked_tones():
    """tsok／tsoh 入聲無標調嘛愛補 4; 輕聲 `--` 保留。"""
    assert align_sentence("作用", "tsok-iōng") == [("作用", "tsok4-iong7")]
    assert align_sentence("作田", "tsoh-tshân") == [("作田", "tsoh4-tshan5")]
    assert align_sentence("記佇--咧", "kì tī--leh") == [("記", "ki3"), ("佇咧", "ti7--leh4")]


def test_romanized_chunk_inside_hanzi_sentence_is_not_counted_as_hanzi_word():
    """烏lu-lu: 羅馬字無算漢字詞, 毋過音節數愛算, 後壁的詞才袂對山。"""
    pairs = align_sentence("地獄烏lu-lu，串關", "Tē-ga̍k oo-lu-lu, tshuàn kuan")
    assert pairs == [("地獄", "te7-gak8"), ("串", "tshuan3"), ("關", "kuan1")]


def test_misaligned_sentence_is_dropped_whole():
    """音節數對無齊, 寧可成句放棄, 毋通予錯位的讀音進詞頻。"""
    assert align_sentence("有囝的人", "ū kiánn ê") is None
    assert align_sentence("有 2 个人", "ū nn̄g ê lâng") is None


def test_xlsx_rows_and_extract_counts(tmp_path):
    xlsx = tmp_path / "naer.xlsx"
    strings = [
        "naer_ID",
        "例句漢字",
        "例句臺羅",
        "A1",
        "作用",
        "tsok-iōng",
        "A2",
        "作用，作田",
        "tsok-iōng, tsoh-tshân",
    ]
    sst = "".join(f"<si><t>{s}</t></si>" for s in strings)
    rows = ""
    for r, (a, b, c) in enumerate([(0, 1, 2), (3, 4, 5), (6, 7, 8)], start=1):
        cells = "".join(f'<c r="{col}{r}" t="s"><v>{v}</v></c>' for col, v in zip("ABC", (a, b, c), strict=True))
        rows += f'<row r="{r}">{cells}</row>'
    with zipfile.ZipFile(xlsx, "w") as z:
        z.writestr("xl/sharedStrings.xml", f"<sst>{sst}</sst>")
        z.writestr("xl/worksheets/sheet1.xml", f"<worksheet><sheetData>{rows}</sheetData></worksheet>")
    assert list(read_xlsx_rows(xlsx))[1:] == [
        ("A1", "作用", "tsok-iōng"),
        ("A2", "作用，作田", "tsok-iōng, tsoh-tshân"),
    ]

    identity, words, bigrams, used, total = extract(read_xlsx_rows(xlsx))
    assert identity[("作用", "tsok4-iong7")] == 2
    assert identity[("作田", "tsoh4-tshan5")] == 1
    assert words["tsok4-iong7"] == 2
    assert bigrams == {}  # 二音節詞相連毋算詞組
    assert (used, total) == (2, 2)

    out = tmp_path / "id.tsv"
    freq = tmp_path / "freq.tsv"
    big = tmp_path / "big.tsv"
    main(["--input", str(xlsx), "--identity-output", str(out), "--freq-output", str(freq), "--bigram-output", str(big)])
    assert out.read_text(encoding="utf-8").splitlines()[0] == "作用\ttsok4-iong7\t2"
    assert freq.read_text(encoding="utf-8").splitlines()[0] == "tsok4-iong7\t2"
    assert big.read_text(encoding="utf-8").splitlines() == []


def test_only_adjacent_single_syllable_words_pair_up():
    """予我 (1+1) 是詞組; 烏lu-lu 隔開的毋是相連; 輕聲詞、多音節詞 (的重要性) 毋做詞組。"""
    rows = [
        ("id", "例句漢字", "例句臺羅"),
        ("A", "予我烏lu-lu人", "hōo guá oo-lu-lu lâng"),
        ("B", "記佇--咧", "kì tī--leh"),
        ("C", "的重要性", "ê tiōng-iàu-sìng"),
        ("D", "伊，我「好」", 'i, guá " hó "'),
    ]
    identity, words, bigrams, _, _ = extract(rows)
    assert bigrams == {(("予", "hoo7"), ("我", "gua2")): 1}
    # 輕聲詞留佇詞身份 (提示用), 毋入 TL 詞頻 (會變做輕聲詞條: 造成--的 拍斷整句)
    assert identity[("佇咧", "ti7--leh4")] == 1
    assert "ti7--leh4" not in words
