"""Tests for ChhoeTaigi CSV to Rime dictionary conversion."""

import io
import unicodedata

import pytest

from scripts.convert_chhoetaigi import (
    clean_hanlo_text,
    clean_kip_input,
    convert_chhoetaigi,
    dedup_entries,
    main,
    parse_generic_csv,
    parse_kipsutian_main_csv,
    parse_taihoa_csv,
    source_name_from_filename,
    strip_tone_numbers,
    write_rime_dict,
)


class TestCleanHanloText:
    """Strip source-only editorial labels from committed candidate text."""

    def test_removes_parenthesized_editorial_markers(self):
        assert clean_hanlo_text("食(替)飯\uff08文\uff09") == "食飯"

    def test_preserves_meaningful_parenthetical_text(self):
        assert clean_hanlo_text("安卓\uff08Android\uff09") == "安卓\uff08Android\uff09"

    def test_collapses_light_tone_marker_typos(self):
        """台日大辭典 寒---人 (kuann5--lang5): 輕聲記號是兩个 -。"""
        assert clean_hanlo_text("寒---人") == "寒--人"
        assert clean_hanlo_text("攝----去") == "攝--去"


class TestStripToneNumbers:
    """Remove trailing tone digits (1-9) from KipInput syllables."""

    def test_basic_tone_removal(self):
        assert strip_tone_numbers("tsit8") == "tsit"

    def test_multi_syllable(self):
        assert strip_tone_numbers("tua7-lang5") == "tua-lang"

    def test_no_tone(self):
        assert strip_tone_numbers("a") == "a"

    def test_hyphen_to_space(self):
        """Rime uses space-separated syllables, not hyphens."""
        assert strip_tone_numbers("tua7-lang5", delimiter=" ") == "tua lang"


class TestCleanKipInput:
    """Clean KipInput: remove (替), split slashes, handle -- sandhi."""

    def test_remove_tai_marker(self):
        assert clean_kip_input("tsit8(替)") == ["tsit8"]

    def test_split_slash_variants(self):
        assert clean_kip_input("tsiah8/sit8") == ["tsiah8", "sit8"]

    def test_preserve_double_dash(self):
        """Double dash -- indicates tone sandhi, keep it."""
        assert clean_kip_input("kong2--e5") == ["kong2--e5"]

    def test_leading_light_tone_particle_is_kept(self):
        """教典 prefixes standalone light-tone headwords with `--` (矣 `--ah`).
        Drop only the leading `--` so typing `ah` finds 矣; reject single `-`
        affix markers and malformed `---`."""
        assert clean_kip_input("--ah") == ["ah"]
        assert clean_kip_input("--tsi̍t-kuá") == ["tsit8-kua2"]
        assert clean_kip_input("--jī-pōo-tshit-á/--lī-pōo-tshit-á") == [
            "ji7-poo7-tshit-a2",
            "li7-poo7-tshit-a2",
        ]
        assert clean_kip_input("--") == []
        assert clean_kip_input("---ah") == []
        assert clean_kip_input("-hi5") == []

    def test_kipsutian_particle_headword_gets_typable_key(self):
        csv_text = "漢字,羅馬字\n矣,--ah\n"
        entries = parse_kipsutian_main_csv(io.StringIO(csv_text), include_roman_outputs=True)
        assert [(e["hanlo"], e["rime_key"], e["source"]) for e in entries] == [("矣", "ah4", "moe")]

    def test_combined_tai_and_slash(self):
        assert clean_kip_input("tsit8(替)/it4") == ["tsit8", "it4"]

    def test_empty_input(self):
        assert clean_kip_input("") == []

    def test_whitespace_input(self):
        assert clean_kip_input("  ") == []

    def test_reject_malformed_non_input_keys(self):
        assert clean_kip_input("洪荒之力") == []
        assert clean_kip_input("mng5 mng5, thoo5.") == []

    def test_normalizes_poj_o_dot_to_tl_oo(self):
        assert clean_kip_input("ho\u0358") == ["hoo"]


class TestSyllableLocalSlash:
    """ChhoeTaigi slashes are sometimes syllable-local (梅子雞
    `mue5-a2-ke/kue`), sometimes whole-reading alternatives (Embree
    `ah-tshui3-hong5/ah-tshui3-pue-hong5`). Splitting the former as whole
    readings ships `梅子雞 kue1`, so typing `kue` pops up 梅子雞. The Hanzi
    count decides; anything it can't confirm keeps the whole-reading split."""

    def test_tail_alternation_borrows_leading_syllables(self):
        assert clean_kip_input("mue5-a2-ke/kue", hanlo="梅子雞") == ["mue5-a2-ke", "mue5-a2-kue"]

    def test_head_alternation_borrows_trailing_syllables(self):
        assert clean_kip_input("guan2/gun2-tau", hanlo="阮兜") == ["guan2-tau", "gun2-tau"]

    def test_light_tone_separator_is_borrowed_with_its_syllable(self):
        assert clean_kip_input("tsiah8-pa2--bue7/be7", hanlo="食飽未") == [
            "tsiah8-pa2--bue7",
            "tsiah8-pa2--be7",
        ]

    def test_space_separated_chunks_expand_independently(self):
        got = clean_kip_input("Gua2 teh-beh/teh-bueh be7-hu3/bue7-hu3--ah", hanlo="我咧欲袂赴矣")
        assert got == [
            "gua2-teh-beh-be7-hu3--ah",
            "gua2-teh-beh-bue7-hu3--ah",
            "gua2-teh-bueh-be7-hu3--ah",
            "gua2-teh-bueh-bue7-hu3--ah",
        ]

    def test_whole_reading_alternatives_are_preserved(self):
        # Both readings already match the Hanzi count: nothing to borrow.
        assert clean_kip_input("hai2-ti/hai2-tu", hanlo="海豬") == ["hai2-ti", "hai2-tu"]
        # Single-character words with alternative readings stay as they are.
        assert clean_kip_input("tsiah8/sit8", hanlo="食") == ["tsiah8", "sit8"]

    def test_unconfirmed_lengths_keep_whole_reading_split(self):
        # Different-length whole readings (Embree): the Hanzi count can't
        # confirm a borrowed form, so the existing split stands.
        assert clean_kip_input("ah-tshui3-hong5/ah-tshui3-pue-hong5", hanlo="Ah-tshuì-hông") == [
            "ah-tshui3-hong5",
            "ah-tshui3-pue-hong5",
        ]
        assert clean_kip_input("huan-na2-iu5/tsioh8-iu5", hanlo="番仔油") == ["huan-na2-iu5", "tsioh8-iu5"]

    def test_dialect_labels_never_trigger_borrowing(self):
        assert clean_kip_input("tsing2-thau5-bu2/bo2(漳)", hanlo="指頭拇") == ["tsing2-thau5-bu2"]

    def test_slashed_headword_keeps_whole_reading_split(self):
        # ChhoeTaigi row: headword and reading both list two whole forms.
        assert clean_kip_input("Be2-a2 Ing-kau2/ Ma2 Ing-kau2", hanlo="馬仔英九/馬英九") == [
            "be2-a2-ing-kau2",
            "ma2-ing-kau2",
        ]


class TestParseTaihoaCsv:
    """Parse 台華線頂 CSV (has Others columns for variant pronunciations)."""

    def test_basic_parse(self, taihoa_csv_content):
        entries = parse_taihoa_csv(io.StringIO(taihoa_csv_content))
        assert len(entries) == 3

    def test_entry_fields(self, taihoa_csv_content):
        entries = parse_taihoa_csv(io.StringIO(taihoa_csv_content))
        first = entries[0]
        assert first["hanlo"] == "á無"
        assert first["kip_input"] == "a2-bo5"
        assert first["rime_key"] == "a2 bo5"
        assert first["hoabun"] == "不然"

    def test_source_tagged(self, taihoa_csv_content):
        entries = parse_taihoa_csv(io.StringIO(taihoa_csv_content))
        assert all(e["source"] == "taihoa" for e in entries)

    def test_handles_alternates(self, kip_with_alternates_csv):
        """Slash-separated and (替) variants produce multiple entries."""
        entries = parse_taihoa_csv(io.StringIO(kip_with_alternates_csv))
        kip_values = [e["kip_input"] for e in entries]
        assert "tsit8" in kip_values
        assert "tsiah8" in kip_values
        assert "sit8" in kip_values
        assert "kong2--e5" in kip_values


class TestDedupEntries:
    """Deduplicate entries: same hanlo + same rime_key → keep one."""

    def test_removes_exact_duplicates(self):
        entries = [
            {
                "hanlo": "食飯",
                "kip_input": "tsiah8-png7",
                "rime_key": "tsiah8 png7",
                "hoabun": "吃飯",
                "source": "taihoa",
            },
            {
                "hanlo": "食飯",
                "kip_input": "tsiah8-png7",
                "rime_key": "tsiah8 png7",
                "hoabun": "吃飯",
                "source": "moe",
            },
        ]
        result = dedup_entries(entries)
        assert len(result) == 1

    def test_keeps_different_pronunciations(self):
        entries = [
            {"hanlo": "食", "kip_input": "tsiah8", "rime_key": "tsiah8", "hoabun": "吃", "source": "taihoa"},
            {"hanlo": "食", "kip_input": "sit8", "rime_key": "sit8", "hoabun": "吃", "source": "taihoa"},
        ]
        result = dedup_entries(entries)
        assert len(result) == 2

    def test_keeps_different_hanlo(self):
        entries = [
            {
                "hanlo": "食飯",
                "kip_input": "tsiah8-png7",
                "rime_key": "tsiah8 png7",
                "hoabun": "吃飯",
                "source": "taihoa",
            },
            {
                "hanlo": "食餐",
                "kip_input": "tsiah8-png7",
                "rime_key": "tsiah8 png7",
                "hoabun": "吃飯",
                "source": "taihoa",
            },
        ]
        result = dedup_entries(entries)
        assert len(result) == 2


class TestWriteRimeDict:
    """Write entries to Rime dict.yaml format."""

    def test_yaml_header(self, tmp_path):
        outfile = tmp_path / "test.dict.yaml"
        write_rime_dict([], outfile)
        content = outfile.read_text()
        assert "name: phah_taibun" in content
        assert "sort: by_weight" in content
        assert content.startswith("---")
        assert "\n...\n" in content

    def test_entries_written(self, tmp_path):
        entries = [
            {"hanlo": "食飯", "rime_key": "tsiah8 png7", "weight": 500},
        ]
        outfile = tmp_path / "test.dict.yaml"
        write_rime_dict(entries, outfile)
        content = outfile.read_text()
        assert "食飯\ttsiah8 png7\t500" in content

    def test_tab_separated(self, tmp_path):
        entries = [
            {"hanlo": "我", "rime_key": "gua", "weight": 1000},
        ]
        outfile = tmp_path / "test.dict.yaml"
        write_rime_dict(entries, outfile)
        lines = outfile.read_text().splitlines()
        data_lines = [line for line in lines if "\t" in line]
        assert len(data_lines) == 1
        parts = data_lines[0].split("\t")
        assert parts == ["我", "gua", "1000"]

    def test_sanitize_code_whitespace_but_keep_lighttone_marker(self, tmp_path):
        # The double space encodes a light-tone `--` syllable boundary and
        # must survive; tabs, 3+ space runs, and edge whitespace are noise.
        entries = [
            {"hanlo": "記得", "rime_key": " ki3  tit4\t", "weight": 3347},
            {"hanlo": "轉來", "rime_key": "tng2   lai5", "weight": 10},
        ]
        outfile = tmp_path / "test.dict.yaml"
        write_rime_dict(entries, outfile)
        content = outfile.read_text()
        assert "記得\tki3  tit4\t3347" in content
        assert "轉來\ttng2  lai5\t10" in content


class TestConvertPipeline:
    """End-to-end conversion: CSV files → dict.yaml."""

    def test_converts_taihoa_file(self, tmp_path, taihoa_csv_content):
        csv_file = tmp_path / "taihoa.csv"
        csv_file.write_text(taihoa_csv_content, encoding="utf-8")
        output = tmp_path / "output.dict.yaml"
        convert_chhoetaigi(taihoa_paths=[csv_file], output_path=output)
        content = output.read_text()
        assert "name: phah_taibun" in content
        assert "á無\ta2 bo5" in content

    def test_merges_multiple_sources(self, tmp_path, taihoa_csv_content):
        taihoa_file = tmp_path / "taihoa.csv"
        taihoa_file.write_text(taihoa_csv_content, encoding="utf-8")
        generic_file = tmp_path / "kam.csv"
        generic_file.write_text("KipInput,HanLoTaibunKip,HoaBun\ntsiah8-png7,食飯,吃飯\n", encoding="utf-8")
        output = tmp_path / "output.dict.yaml"
        convert_chhoetaigi(taihoa_paths=[taihoa_file], output_path=output, generic_paths=[(generic_file, "kamjitian")])
        content = output.read_text()
        assert "á無" in content
        assert "食飯" in content

    def test_drops_rows_with_private_use_characters(self, tmp_path):
        """PUA glyphs (font-specific, e.g. U+E35C in 無?款) render as tofu;
        rows containing one are dropped even when mixed with real hanzi."""
        csv_file = tmp_path / "kam.csv"
        csv_file.write_text(
            "KipInput,HanLoTaibunKip,HoaBun\nbo5-siang7-khuan2,無\ue35c款,不一樣\nbo5,無,沒有\n",
            encoding="utf-8",
        )
        output = tmp_path / "output.dict.yaml"
        convert_chhoetaigi(taihoa_paths=[], output_path=output, generic_paths=[(csv_file, "kamjitian")])
        content = output.read_text(encoding="utf-8")
        assert "\ue35c" not in content
        assert "無\tbo5\t" in content


def _weights(content: str, key: str) -> dict[str, int]:
    rows = (line.split("\t") for line in content.splitlines())
    return {r[0]: int(r[2]) for r in rows if len(r) == 3 and r[1] == key}


def _convert_normalized(tmp_path, generic_csv, kautian_text=None):
    """Convert like build_all, then run the final orthography pass."""
    from scripts.convert_chhoetaigi import normalize_dict_file

    csv_file = tmp_path / "legacy.csv"
    csv_file.write_text(generic_csv, encoding="utf-8")
    output = tmp_path / "out.dict.yaml"
    convert_chhoetaigi([], output, generic_paths=[(csv_file, "taijit")])
    if kautian_text is not None:
        kautian = tmp_path / "kautian.csv"
        kautian.write_text(kautian_text, encoding="utf-8")
        kipsutian = [kautian]
    else:
        kipsutian = []
    normalize_dict_file(output, kipsutian)
    return output.read_text(encoding="utf-8")


def test_cli_normalize_dict_mode_and_required_args(tmp_path):
    # --normalize-dict 單獨使會當走 (無需 --input/--output); 一般模式欠參數愛報錯。
    from scripts.convert_chhoetaigi import main

    dict_file = tmp_path / "out.dict.yaml"
    dict_file.write_text("---\nname: phah_taibun\n...\n合房\tkap4 pang5\t6430\n", encoding="utf-8")
    main(["--normalize-dict", str(dict_file)])
    content = dict_file.read_text(encoding="utf-8")
    assert "敆房\tkap4 pang5\t6431" in content
    assert "合房\tkap4 pang5\t6430" in content

    with pytest.raises(SystemExit):
        main([])


class TestOrthographyNormalization:
    """舊來源用非推薦字時, 推薦寫法愛排頭前, 舊寫法留做後選。"""

    def test_reviewed_kap_word_ranks_recommended_han_first(self, tmp_path):
        # 台日/台華寫「合房」; kap (接合、調配) 教典 700、LKK 攏寫「敆」。
        content = _convert_normalized(tmp_path, "KipInput,HanLoTaibunKip,HoaBun\nkap-pang5,合房,圓房\n")
        assert _weights(content, "kap4 pang5")["敆房"] > _weights(content, "kap4 pang5")["合房"]

    def test_reviewed_kap_word_keeps_other_readings(self, tmp_path):
        # 「合流」ha̍p-liû 是華語借詞, 毋是 kap, 袂使改做「敆流」。
        content = _convert_normalized(tmp_path, "KipInput,HanLoTaibunKip,HoaBun\nhap8-liu5,合流,合流\n")
        assert "敆流" not in content

    def test_moe_headword_outranks_its_listed_variant(self, tmp_path):
        # 教典「敆作」列「合作」做異用字; 仝讀音時教典詞目愛排頭前 (較早平分)。
        content = _convert_normalized(
            tmp_path,
            "KipInput,HanLoTaibunKip,HoaBun\nkap-tsoh,合作,\n",
            "漢字,羅馬字,異用字\n敆作,kap-tsoh,合作\n",
        )
        assert _weights(content, "kap4 tsoh4")["敆作"] > _weights(content, "kap4 tsoh4")["合作"]

    def test_char_map_generates_recommended_form(self, tmp_path):
        # 教典「使喙」列「使嘴」做異用字 → 嘴 tshui3 愛改寫喙, 教典寫法排頭前。
        content = _convert_normalized(
            tmp_path,
            "KipInput,HanLoTaibunKip,HoaBun\nsai3-tshui3,使嘴,\n",
            "漢字,羅馬字,異用字\n使喙,sài-tshuì,使嘴\n",
        )
        assert _weights(content, "sai3 tshui3")["使喙"] > _weights(content, "sai3 tshui3")["使嘴"]

    def test_conflicting_recommendations_leave_word_alone(self, tmp_path):
        # 仝一個 (合, kap4) 有人推薦敆、有人推薦佮 → 無定論, 這个映射愛提掉。
        kautian = tmp_path / "kautian.csv"
        kautian.write_text(
            "漢字,羅馬字,異用字\n敆工,kap-kang,合工\n佮工,kap-kang,合工\n",
            encoding="utf-8",
        )
        from scripts.convert_chhoetaigi import learn_variant_char_maps

        char_maps, _ = learn_variant_char_maps([kautian])
        assert ("合", "kap4") not in char_maps

    def test_variant_used_by_moe_compound_blocks_map(self, tmp_path):
        # 教典家己的詞目若用「紃」佇 sun5 (一紃), (紃, sun5) 就袂使映射做巡。
        content = _convert_normalized(
            tmp_path,
            "KipInput,HanLoTaibunKip,HoaBun\nkap-sun5,敆紃,\n",
            "漢字,羅馬字,異用字\n一紃,tsi̍t-sûn,\n畫巡,uē-sûn,畫紃\n",
        )
        assert "敆巡" not in content

    def test_single_syllable_exact_pair_not_reranked(self):
        # 仝/共 kang7 仝音閬斷: +1 的險勝會害 build_phrases 揀袂出字,
        # 悄悄仔失去 89 个詞組詞條 (共伊、共你...)。單音節毋免重排。
        from scripts.convert_chhoetaigi import apply_orthography

        entries = [
            {"hanlo": "仝", "rime_key": "kang7", "weight": 2232, "source": "moe"},
            {"hanlo": "共", "rime_key": "kang7", "weight": 2701, "source": "taijit"},
            {"hanlo": "敆作", "rime_key": "kap4 tsoh4", "weight": 7095, "source": "moe"},
            {"hanlo": "合作", "rime_key": "kap4 tsoh4", "weight": 7095, "source": "taijit"},
        ]
        apply_orthography(entries, {}, {("kang7", "仝", "共"), ("kap4 tsoh4", "敆作", "合作")})
        by_word = {e["hanlo"]: e["weight"] for e in entries}
        assert by_word["仝"] == 2232
        assert by_word["共"] == 2701
        assert by_word["敆作"] == 7096

    def _normalize(self, tmp_path, rows, kautian_text=None, overrides_text=None, identity_text=None):
        from scripts.convert_chhoetaigi import normalize_dict_file

        dict_file = tmp_path / "out.dict.yaml"
        dict_file.write_text("---\nname: phah_taibun\n...\n" + "".join(f"{r}\n" for r in rows), encoding="utf-8")
        kipsutian = []
        if kautian_text is not None:
            (tmp_path / "kautian.csv").write_text(kautian_text, encoding="utf-8")
            kipsutian = [tmp_path / "kautian.csv"]
        overrides = tmp_path / "overrides.tsv"
        overrides.write_text(overrides_text or "", encoding="utf-8")
        identity = []
        if identity_text is not None:
            (tmp_path / "identity.tsv").write_text(identity_text, encoding="utf-8")
            identity = [tmp_path / "identity.tsv"]
        normalize_dict_file(dict_file, kipsutian, identity_freq_paths=identity, overrides_path=overrides)
        return dict_file.read_text(encoding="utf-8")

    def test_corpus_attested_old_form_is_not_outranked(self, tmp_path):
        # 教典寫法的語料有「熄火」、無「失火」: 自動映射 熄→失 袂使蓋過語料證據。
        content = self._normalize(
            tmp_path,
            ["熄火\tsit4 hue2\t5000"],
            kautian_text="漢字,羅馬字,異用字\n失神,sit-sîn,熄神\n",
            identity_text="熄火\tsit4-hue2\t7\n",
        )
        assert "失火" not in content

    def test_particle_e_spelled_lkk_roman_ahead_of_hanzi(self, tmp_path):
        # LKK hanlo: particle e5 is written with the roman "e-circumflex". The
        # corpus attests only the hanzi spelling of the particle, yet the roman
        # one must still rank first (the corpus guard must not block it).
        content = self._normalize(
            tmp_path,
            [
                "新的\tsin1 e5\t7439",
                "鬥跤手--的\ttau3 kha1 tshiu2  e5\t39092",
                "的\te5\t3424",
                "ê\te5\t931",
                "目的\tbok8 tik4\t9000",
                "tshuā路的\ttshua7 loo7  e5\t14966",
                "拾--人-的\tkhioh4  lang5 e5\t12000",
            ],
            identity_text="新的\tsin1-e5\t12\n",
        )
        weights = {
            tuple(line.split("\t")[:2]): int(line.split("\t")[2]) for line in content.splitlines() if "\t" in line
        }
        assert weights[("新ê", "sin1 e5")] > weights[("新的", "sin1 e5")]
        assert weights[("鬥跤手--ê", "tau3 kha1 tshiu2  e5")] > weights[("鬥跤手--的", "tau3 kha1 tshiu2  e5")]
        assert weights[("ê", "e5")] > weights[("的", "e5")]
        assert ("目ê", "bok8 tik4") not in weights
        # mixed 漢羅 rows: the roman run is one syllable, the particle still becomes ê
        assert weights[("tshuā路ê", "tshua7 loo7  e5")] > weights[("tshuā路的", "tshua7 loo7  e5")]
        assert weights[("拾--人-ê", "khioh4  lang5 e5")] > weights[("拾--人-的", "khioh4  lang5 e5")]

    def test_override_deny_blocks_auto_rewrite(self, tmp_path):
        content = self._normalize(
            tmp_path,
            ["敆紃\tkap4 sun5\t6138"],
            kautian_text="漢字,羅馬字,異用字\n畫巡,uē-sûn,畫紃\n",
            overrides_text="# old\tkey\tnew\tdecision\tbasis\n敆紃\tkap4 sun5\t敆巡\tdeny\tmanual\n",
        )
        assert "敆巡" not in content

    def test_override_deny_blocks_only_the_named_rewrite(self, tmp_path):
        # deny「合嘴→合翠」(錯的候選) 毋通連 嘴→喙 自動改寫 (合嘴→合喙) 嘛擋去。
        content = self._normalize(
            tmp_path,
            ["合嘴\thah8 tshui3\t5000"],
            kautian_text="漢字,羅馬字,異用字\n使喙,sài-tshuì,使嘴\n",
            overrides_text="合嘴\thah8 tshui3\t合翠\tdeny\tx\n",
        )
        weights = _weights(content, "hah8 tshui3")
        assert weights["合喙"] > weights["合嘴"]
        assert "合翠" not in weights

    def test_moe_headword_never_rewritten_into_its_listed_variant(self, tmp_path):
        # 教典主詞目「某乜人」列「某物人」做異用字; 乜→物 映射 (由 啥物/啥乜 學來)
        # 袂使共主詞目改做伊家己的異用字。
        content = self._normalize(
            tmp_path,
            ["某乜人\tboo2 mih4 lang5\t12212"],
            kautian_text="漢字,羅馬字,異用字\n啥物,siánn-mih,啥乜\n某乜人,bóo-mí-lâng,某物人\n",
        )
        assert "某物人" not in content

    def test_override_apply_adds_reviewed_spelling(self, tmp_path):
        # 教典異用字欄無列, 經過審核才套用: 沒曉得 → 袂曉得。
        content = self._normalize(
            tmp_path,
            ["沒曉得\tbue7 hiau2 tit4\t9000"],
            overrides_text="沒曉得\tbue7 hiau2 tit4\t袂曉得\tapply\treviewed\n",
        )
        weights = _weights(content, "bue7 hiau2 tit4")
        assert weights["袂曉得"] > weights["沒曉得"]

    def test_override_apply_respects_corpus_guard(self, tmp_path):
        content = self._normalize(
            tmp_path,
            ["沒曉得\tbue7 hiau2 tit4\t9000"],
            overrides_text="沒曉得\tbue7 hiau2 tit4\t袂曉得\tapply\treviewed\n",
            identity_text="沒曉得\tbue7-hiau2-tit4\t3\n",
        )
        assert "袂曉得" not in content

    def test_single_syllable_rewritten_only_by_override(self, tmp_path):
        content = self._normalize(
            tmp_path,
            ["托\tthuh4\t500", "黜\tthuh4\t300"],
            overrides_text="托\tthuh4\t黜\tapply\treviewed\n",
        )
        weights = _weights(content, "thuh4")
        assert weights["黜"] > weights["托"]

    def test_light_tone_row_gets_recommended_sibling(self, tmp_path):
        # 輕聲詞 (有 --) 嘛照映射: 打鑼--的 → 拍鑼--的, 舊寫法留做後選。
        content = self._normalize(
            tmp_path,
            ["打鑼--的\tphah4 lo5  e5\t11667"],
            kautian_text="漢字,羅馬字,異用字\n拍拚,phah-piànn,打拚\n",
        )
        weights = _weights(content, "phah4 lo5  e5")
        assert weights["拍鑼--的"] > weights["打鑼--的"]

    def test_light_tone_alignment_with_multiple_markers(self):
        # 兩个 -- 嘛愛照音節對齊, 標記留佇原位。
        from scripts.convert_chhoetaigi import _recommended_spelling

        maps = {("打", "phah4"): "拍"}
        assert _recommended_spelling("打--起--來", "phah4  khi2  lai5", maps) == "拍--起--來"
        assert _recommended_spelling("打鑼--的", "phah4 lo5  e5", maps) == "拍鑼--的"
        # 字數佮音節數對袂齊 → 毋改
        assert _recommended_spelling("打鑼--的", "phah4 lo5", maps) is None

    def test_duplicate_override_identity_is_rejected(self, tmp_path):
        # 仝一个 (舊寫法, 讀音) 兩筆決定 → 毋通予檔案順序靜靜仔決定。
        from scripts.convert_chhoetaigi import load_orthography_overrides

        path = tmp_path / "overrides.tsv"
        path.write_text("合房\tkap4 pang5\t敆房\tapply\tx\n合房\tkap4 pang5\t佮房\tapply\tx\n", encoding="utf-8")
        with pytest.raises(ValueError, match="duplicate"):
            load_orthography_overrides(path)

    def test_distinct_deny_targets_for_one_word_coexist(self, tmp_path):
        # deny 是逐「舊→新」改寫: 合倚→敆倚、合倚→佮倚 兩筆拒絕會使並存,
        # 仝一筆改寫重複才報錯。兩筆攏擋, 別个改寫 (教典映射) 照常。
        from scripts.convert_chhoetaigi import load_orthography_overrides

        path = tmp_path / "overrides.tsv"
        path.write_text("合倚\tkap4 ua2\t敆倚\tdeny\tx\n合倚\tkap4 ua2\t佮倚\tdeny\tx\n", encoding="utf-8")
        _, deny = load_orthography_overrides(path)
        assert deny[("合倚", "kap4 ua2")] == {"敆倚", "佮倚"}
        path.write_text("合倚\tkap4 ua2\t敆倚\tdeny\tx\n合倚\tkap4 ua2\t敆倚\tdeny\ty\n", encoding="utf-8")
        with pytest.raises(ValueError, match="duplicate"):
            load_orthography_overrides(path)

    def test_two_denied_targets_block_only_those(self, tmp_path):
        content = self._normalize(
            tmp_path,
            ["合嘴\thah8 tshui3\t5000"],
            kautian_text="漢字,羅馬字,異用字\n使喙,sài-tshuì,使嘴\n",
            overrides_text="合嘴\thah8 tshui3\t合翠\tdeny\tx\n合嘴\thah8 tshui3\t敆嘴\tdeny\tx\n",
        )
        weights = _weights(content, "hah8 tshui3")
        assert weights["合喙"] > weights["合嘴"]

    def test_shipped_overrides_load(self):
        from scripts.convert_chhoetaigi import OVERRIDES_PATH, load_orthography_overrides

        apply, deny = load_orthography_overrides(OVERRIDES_PATH)
        assert apply[("合房", "kap4 pang5")] == "敆房"
        assert ("敆紃", "kap4 sun5") in deny

    def test_shipped_apply_rows_replace_every_occurrence(self):
        # 字對審核核准的是「(字, 音節) → 推薦字」: 疊字詞愛全部換 (一个一个),
        # 換一半 (一个一個) 會產生不存在的寫法。
        from scripts.convert_chhoetaigi import OVERRIDES_PATH, load_orthography_overrides

        apply, _ = load_orthography_overrides(OVERRIDES_PATH)
        half = []
        for (old, key), new in apply.items():
            syllables = key.split()
            if len(old) != len(new) or len(old) != len(syllables):
                continue
            triples = list(zip(old, syllables, new, strict=True))
            changed = {(o, s) for o, s, n in triples if o != n}
            if any((o, s) in changed for o, s, n in triples if o == n):
                half.append((old, new))
        assert not half, half[:10]

    def test_normalize_writes_applied_pairs(self, tmp_path):
        # 網頁轉換工具 (docs/thak) 靠這份配對知影推薦寫法: 舊→新 逐條列出。
        from scripts.convert_chhoetaigi import normalize_dict_file

        dict_file = tmp_path / "out.dict.yaml"
        dict_file.write_text(
            "---\nname: phah_taibun\n...\n合房\tkap4 pang5\t6430\n熄火\tsit4 hue2\t500\n", encoding="utf-8"
        )
        overrides = tmp_path / "o.tsv"
        overrides.write_text("合房\tkap4 pang5\t敆房\tapply\tx\n", encoding="utf-8")
        pairs = tmp_path / "pairs.tsv"
        normalize_dict_file(dict_file, [], overrides_path=overrides, pairs_out=pairs)
        assert pairs.read_text(encoding="utf-8").splitlines() == ["合房\tkap4 pang5\t敆房"]


class TestConvertWithCorpusFreq:
    """Corpus frequency data should boost weights for matching entries."""

    def test_corpus_freq_boosts_weight(self, tmp_path):
        from scripts.build_frequency import load_corpus_frequencies

        csv_content = "KipInput,HanLoTaibunKip,HoaBun\ntsiah8-png7,食飯,吃飯\nkhi3,去,去\n"
        csv_path = tmp_path / "kam.csv"
        csv_path.write_text(csv_content, encoding="utf-8-sig")
        freq_path = tmp_path / "corpus_freq.tsv"
        freq_path.write_text("tsiah8-png7\t50\n", encoding="utf-8")
        corpus_freq = load_corpus_frequencies(freq_path)

        out_no_freq = tmp_path / "no_freq.yaml"
        convert_chhoetaigi([], out_no_freq, generic_paths=[(csv_path, "kamjitian")])

        out_with_freq = tmp_path / "with_freq.yaml"
        convert_chhoetaigi([], out_with_freq, corpus_freq=corpus_freq, generic_paths=[(csv_path, "kamjitian")])

        def get_weights(path):
            weights = {}
            for line in path.read_text().splitlines():
                if "\t" in line and not line.startswith(("#", "-", "name", "version", "sort", "use_preset", "...")):
                    parts = line.split("\t")
                    if len(parts) >= 3:
                        weights[parts[0]] = int(parts[2])
            return weights

        w_no = get_weights(out_no_freq)
        w_yes = get_weights(out_with_freq)
        assert w_yes["食飯"] > w_no["食飯"]
        assert w_yes["去"] == w_no["去"]


class TestParseGenericCsv:
    """Parse generic ChhoeTaigi CSVs with column name fallbacks."""

    def test_basic_parse_with_kip_columns(self):
        csv_data = "KipInput,HanLoTaibunKip,HoaBun\ntsiah8-png7,食飯,吃飯\nkhi3,去,去\n"
        entries = parse_generic_csv(io.StringIO(csv_data), "kamjitian")
        assert len(entries) == 2
        assert entries[0]["hanlo"] == "食飯"
        assert entries[0]["kip_input"] == "tsiah8-png7"
        assert entries[0]["rime_key"] == "tsiah8 png7"
        assert entries[0]["hoabun"] == "吃飯"
        assert entries[0]["source"] == "kamjitian"

    def test_fallback_to_poj_columns(self):
        """When KipInput is missing, convert PojInput to canonical TL."""
        csv_data = "PojInput,HanLoTaibunPoj,HoaBun\nchiah8-png7,食飯,吃飯\n"
        entries = parse_generic_csv(io.StringIO(csv_data), "kamjitian")
        assert len(entries) == 1
        assert entries[0]["hanlo"] == "食飯"
        assert entries[0]["kip_input"] == "tsiah8-png7"
        assert entries[0]["rime_key"] == "tsiah8 png7"
        assert entries[0]["source"] == "kamjitian"

    def test_poj_hanlo_placement_canonicalized_to_modern(self):
        """Corpus PojUnicode text arrives in historical mark placement
        (oa marks the a: p,o,a,U+0300,ⁿ). Placement is not word identity
        (INV-17), so ingestion canonicalizes it to the modern rule
        (syllable-final oa marks the o) — otherwise the same word splits
        into two near-duplicate romanization candidates now that the
        generated moe_poj rows carry the modern placement."""
        # corpus: chi̍t + p,o,a,grave,ⁿ (grave AFTER a = historical)
        hanlo_corpus = "chi\u030d" + "-po" + "a\u0300\u207f"
        csv_data = f"KipInput,HanLoTaibunPoj,HoaBun\ntsit8-puann3,{hanlo_corpus},一半年\n"
        entries = parse_generic_csv(io.StringIO(csv_data), "kamjitian")
        # canonical (NFC composes o+grave → ò): chi̍t-pòaⁿ
        assert entries[0]["hanlo"] == "chi\u030d-p\u00f2a\u207f"

    def test_self_declared_variant_headword_demoted(self):
        """Rows whose description says 本辭典使用「X」來表示 are variant
        spellings the upstream dictionary itself declines to use; they must
        rank below the canonical headword (事志 vs 代誌, tai7-tsi3)."""
        csv_data = (
            "KipInput,HanLoTaibunKip,HoaBun,KaisoehHanLoKip\n"
            'tai7-tsi3,事志,事情,"【名】事情。本辭典使用「代誌」來表示。"\n'
            "tai7-tsi3,代誌,事情,【名】事情。\n"
        )
        entries = parse_generic_csv(io.StringIO(csv_data), "moe")
        by_hanlo = {e["hanlo"]: e for e in entries}
        assert by_hanlo["事志"]["source"] == "moe_variant"
        assert by_hanlo["代誌"]["source"] == "moe"

    def test_prefers_kip_over_poj(self):
        """When both KipInput and PojInput exist, use KipInput."""
        csv_data = (
            "KipInput,PojInput,HanLoTaibunKip,HanLoTaibunPoj,HoaBun\ntsiah8-png7,chiah8-png7,食飯kip,食飯poj,吃飯\n"
        )
        entries = parse_generic_csv(io.StringIO(csv_data), "taijit")
        assert len(entries) == 1
        assert entries[0]["kip_input"] == "tsiah8-png7"
        assert entries[0]["hanlo"] == "食飯kip"

    def test_unicode_tone_kip_input_is_normalized_to_numeric_tl(self):
        csv_data = "KipInput,HanLoTaibunKip,HoaBun\nlí-hó,你好,妳好\nkau5-sí-gín-á,猴死囡仔,小屁孩\n"
        entries = parse_generic_csv(io.StringIO(csv_data), "taihoa")
        assert entries[0]["kip_input"] == "li2-ho2"
        assert entries[0]["rime_key"] == "li2 ho2"
        assert entries[1]["kip_input"] == "kau5-si2-gin2-a2"
        assert entries[1]["rime_key"] == "kau5 si2 gin2 a2"

    def test_skips_rows_without_pronunciation(self):
        csv_data = "KipInput,HanLoTaibunKip,HoaBun\n,食飯,吃飯\nkhi3,去,去\n"
        entries = parse_generic_csv(io.StringIO(csv_data), "kamjitian")
        assert len(entries) == 1

    def test_skips_rows_without_hanlo(self):
        csv_data = "KipInput,HanLoTaibunKip,HoaBun\ntsiah8-png7,,吃飯\nkhi3,去,去\n"
        entries = parse_generic_csv(io.StringIO(csv_data), "kamjitian")
        assert len(entries) == 1

    def test_handles_slash_variants(self):
        csv_data = "KipInput,HanLoTaibunKip,HoaBun\ntsiah8/sit8,食,吃\n"
        entries = parse_generic_csv(io.StringIO(csv_data), "taijit")
        assert len(entries) == 2
        kips = [e["kip_input"] for e in entries]
        assert "tsiah8" in kips
        assert "sit8" in kips

    def test_source_name_preserved(self):
        csv_data = "KipInput,HanLoTaibunKip,HoaBun\nkhi3,去,去\n"
        entries = parse_generic_csv(io.StringIO(csv_data), "taijit")
        assert entries[0]["source"] == "taijit"

    def test_empty_hoabun_is_ok(self):
        csv_data = "KipInput,HanLoTaibunKip,HoaBun\nkhi3,去,\n"
        entries = parse_generic_csv(io.StringIO(csv_data), "taijit")
        assert len(entries) == 1
        assert entries[0]["hoabun"] == ""

    def test_sanitizes_tabs_in_hanlo_text(self):
        csv_data = "KipInput,HanLoTaibunKip,HoaBun\nkai3-tu2-ho2,蓋\tú好,剛好\n"
        entries = parse_generic_csv(io.StringIO(csv_data), "kamjitian")
        assert entries[0]["hanlo"] == "蓋ú好"
        assert entries[0]["rime_key"] == "kai3 tu2 ho2"

    def test_nfd_hanlo_row_dedupes_with_nfc_duplicate(self):
        """An NFD-encoded upstream HanLoTaibunKip must not split one identity
        into two byte-different rows: dedup_entries and the validate pair gate
        compare exact bytes, so clean_hanlo_text must canonicalize to NFC
        before the row is keyed."""
        nfc_hanlo = "ts\u0113"
        nfd_hanlo = "tse\u0304"
        assert nfc_hanlo != nfd_hanlo
        assert unicodedata.normalize("NFC", nfd_hanlo) == nfc_hanlo
        csv_data = f"KipInput,HanLoTaibunKip,HoaBun\ntsai3,{nfc_hanlo},知影\ntsai3,{nfd_hanlo},知影\n"
        entries = parse_generic_csv(io.StringIO(csv_data), "kamjitian")
        deduped = dedup_entries(entries)
        assert len(deduped) == 1
        assert deduped[0]["hanlo"] == nfc_hanlo


class TestParseKipsutianMainCsv:
    """Parse MOE KipSutian CSV entries into main input dictionary candidates."""

    def test_adds_hanzi_tl_and_poj_outputs(self):
        csv_data = "詞目id,詞目類型,漢字,羅馬字,解說\n1,主詞目,食飯,tsia̍h-pn̄g,吃飯。\n"
        entries = parse_kipsutian_main_csv(io.StringIO(csv_data))

        outputs = {entry["hanlo"]: entry for entry in entries}
        assert outputs["食飯"]["rime_key"] == "tsiah8 png7"
        assert outputs["食飯"]["source"] == "moe"
        assert outputs["tsia̍h-pn̄g"]["rime_key"] == "tsiah8 png7"
        assert outputs["tsia̍h-pn̄g"]["source"] == "moe_tl"
        assert outputs["chia̍h-pn̄g"]["rime_key"] == "tsiah8 png7"
        assert outputs["chia̍h-pn̄g"]["source"] == "moe_poj"

    def test_splits_slash_reading_variants(self):
        csv_data = "詞目id,詞目類型,漢字,羅馬字\n1,主詞目,日,ji̍t/li̍t\n"
        entries = parse_kipsutian_main_csv(io.StringIO(csv_data), include_roman_outputs=False)

        keys = {entry["rime_key"] for entry in entries}
        assert keys == {"jit8", "lit8"}

    def test_preserves_source_hanlo_mixed_output(self):
        csv_data = "詞目id,詞目類型,漢字,羅馬字\n1,主詞目,媠--bai,suí--bái\n"
        entries = parse_kipsutian_main_csv(io.StringIO(csv_data), include_roman_outputs=False)

        assert entries[0]["hanlo"] == "媠--bai"
        assert entries[0]["rime_key"] == "sui2  bai2"

    def test_removes_reading_labels_without_dropping_variant(self):
        csv_data = "詞目id,詞目類型,漢字,羅馬字\n1,主詞目,青,tsénn(白)/tshing(文)\n"
        entries = parse_kipsutian_main_csv(io.StringIO(csv_data), include_roman_outputs=False)

        assert {entry["rime_key"] for entry in entries} == {"tsenn2", "tshing1"}

    def test_alternate_and_colloquial_readings_become_entries(self):
        """教典「又唸作」「俗唸作」是仝一个詞的讀音 (家己 ka-kī 又唸作 ka-tī): 愛拍會著."""
        csv_data = (
            "詞目id,詞目類型,漢字,羅馬字,又唸作,俗唸作\n"
            '1,主詞目,家己,ka-kī,"[{""詞目id"": ""5899"", ""漢字"": ""家己"", ""羅馬字"": ""ka-tī""}]",\n'
            '2,主詞目,遮,tsia,,"[{""詞目id"": ""9"", ""漢字"": ""遮"", ""羅馬字"": ""tsiâ""}]"\n'
        )
        entries = parse_kipsutian_main_csv(io.StringIO(csv_data), include_roman_outputs=False)

        assert {(e["hanlo"], e["rime_key"]) for e in entries} == {
            ("家己", "ka1 ki7"),
            ("家己", "ka1 ti7"),
            ("遮", "tsia1"),
            ("遮", "tsia5"),
        }


class TestSourceNameFromFilename:
    """Map ChhoeTaigi CSV filenames to source identifiers."""

    def test_known_filenames(self):
        assert source_name_from_filename("ChhoeTaigi_KamJitian.csv") == "kamjitian"
        assert source_name_from_filename("ChhoeTaigi_TaijitToaSutian.csv") == "taijit"
        assert source_name_from_filename("ChhoeTaigi_KauiokpooTaigiSutian.csv") == "moe"
        assert source_name_from_filename("ChhoeTaigi_TaihoaSoanntengTuichiautian.csv") == "taihoa"

    def test_unknown_filename(self):
        assert source_name_from_filename("ChhoeTaigi_SomethingElse.csv") is None

    def test_removed_sources_not_discovered(self):
        """iTaigi、台灣植物名彙 left the pipeline; Maryknoll、Embree、台灣白話基礎語句
        have no 漢羅 column (never produced an entry). Their CSVs must be unmapped
        so generic auto-discovery never ingests them."""
        assert source_name_from_filename("ChhoeTaigi_iTaigiHoataiTuichiautian.csv") is None
        assert source_name_from_filename("ChhoeTaigi_TaioanSitbutMialui.csv") is None
        assert source_name_from_filename("ChhoeTaigi_MaryknollTaiengSutian.csv") is None
        assert source_name_from_filename("ChhoeTaigi_EmbreeTaiengSutian.csv") is None
        assert source_name_from_filename("ChhoeTaigi_TaioanPehoeKichhooGiku.csv") is None


class TestConvertWithGenericPaths:
    """End-to-end conversion with generic CSV paths."""

    def test_generic_paths_included(self, tmp_path):
        csv_data = "KipInput,HanLoTaibunKip,HoaBun\nkhi3,去,去\n"
        csv_path = tmp_path / "generic.csv"
        csv_path.write_text(csv_data, encoding="utf-8")
        output = tmp_path / "output.dict.yaml"
        convert_chhoetaigi(
            taihoa_paths=[],
            output_path=output,
            generic_paths=[(csv_path, "kamjitian")],
        )
        content = output.read_text()
        assert "去\tkhi3" in content

    def test_kipsutian_paths_include_hanzi_tl_and_poj_outputs(self, tmp_path):
        csv_data = "詞目id,詞目類型,漢字,羅馬字\n1,主詞目,食飯,tsia̍h-pn̄g\n"
        csv_path = tmp_path / "kautian.csv"
        csv_path.write_text(csv_data, encoding="utf-8")
        output = tmp_path / "output.dict.yaml"
        convert_chhoetaigi(
            taihoa_paths=[],
            output_path=output,
            kipsutian_paths=[csv_path],
        )
        content = output.read_text()
        assert "食飯\ttsiah8 png7" in content
        assert "tsia̍h-pn̄g\ttsiah8 png7" in content
        assert "chia̍h-pn̄g\ttsiah8 png7" in content


class TestConvertCli:
    """Test CLI entry point."""

    def test_cli_with_csv_files(self, tmp_path, taihoa_csv_content):
        # Create a mock ChhoeTaigiDatabase structure
        db_dir = tmp_path / "ChhoeTaigiDatabase"
        db_dir.mkdir()
        taihoa = db_dir / "ChhoeTaigi_TaihoaSoanntengTuichiautian.csv"
        taihoa.write_text(taihoa_csv_content, encoding="utf-8")
        out_dir = tmp_path / "output"
        main(["--input", str(tmp_path), "--output", str(out_dir)])
        assert (out_dir / "phah_taibun.dict.yaml").exists()

    def test_cli_corpus_keys_in_any_spelling_match_numeric_entries(self, tmp_path):
        """Corpus tables spell one reading many ways: bare tone 1/4 ("in"),
        numeric TL ("in1"), ASCII POJ (chhin-chhiuN7), Unicode TL (tshin-tshiūnn).
        Each must boost the same dictionary entry, and counts add up."""
        db_dir = tmp_path / "ChhoeTaigiDatabase"
        db_dir.mkdir()
        (db_dir / "ChhoeTaigi_TaihoaSoanntengTuichiautian.csv").write_text(
            "KipInput,HanLoTaibunKip,HoaBun\nin,因,因\ntshin-tshiunn7,親像,好像\n", encoding="utf-8"
        )

        def tsv(name, text):
            path = tmp_path / f"{name}.tsv"
            path.write_text(text, encoding="utf-8")
            return path

        bare, numeric = tsv("bare", "in\t500\n"), tsv("numeric", "in1\t500\n")
        tl = tsv("tl", "tshin1-tshiunn7\t500\n")
        poj, uni = tsv("poj", "Chhin-chhiuN7\t500\n"), tsv("uni", "tshin-tshiūnn\t500\n")

        def weight(word, *freq_files):
            out_dir = tmp_path / f"out{len(list(tmp_path.iterdir()))}"
            args = ["--input", str(tmp_path), "--output", str(out_dir)]
            if freq_files:
                args += ["--corpus-freq", *map(str, freq_files)]
            main(args)
            for line in (out_dir / "phah_taibun.dict.yaml").read_text(encoding="utf-8").splitlines():
                if line.startswith(f"{word}\t"):
                    return int(line.split("\t")[2])
            raise AssertionError(f"{word} missing")

        assert weight("因", bare) == weight("因", numeric) > weight("因")
        assert weight("因", bare, numeric) > weight("因", numeric)
        assert weight("親像", poj) == weight("親像", uni) == weight("親像", tl) > weight("親像")

    def test_cli_auto_discovers_generic_csvs_and_skips_removed_sources(self, tmp_path):
        """CLI auto-discovers additional ChhoeTaigi CSVs; CSVs of sources
        removed from the pipeline (iTaigi, 台灣植物名彙) must be
        skipped even when present in the data directory."""
        db_dir = tmp_path / "ChhoeTaigiDatabase"
        db_dir.mkdir()
        # Create a 台華線頂 CSV (known special)
        taihoa_data = "KipInput,HanLoTaibunKip,HoaBun\nkhi3,去,去\n"
        taihoa = db_dir / "ChhoeTaigi_TaihoaSoanntengTuichiautian.csv"
        taihoa.write_text(taihoa_data, encoding="utf-8")
        # Create a generic CSV (should be auto-discovered)
        generic_data = "KipInput,HanLoTaibunKip,HoaBun\ntsiah8-png7,食飯,吃飯\n"
        generic = db_dir / "ChhoeTaigi_KamJitian.csv"
        generic.write_text(generic_data, encoding="utf-8")
        # Removed-source CSVs present on disk: none of them may enter the dict
        for name in [
            "ChhoeTaigi_iTaigiHoataiTuichiautian.csv",
            "ChhoeTaigi_TaioanSitbutMialui.csv",
        ]:
            (db_dir / name).write_text("KipInput,HanLoTaibunKip,HoaBun\nkhun3-tiu7,困擾,困擾\n", encoding="utf-8")
        out_dir = tmp_path / "output"
        main(["--input", str(tmp_path), "--output", str(out_dir)])
        content = (out_dir / "phah_taibun.dict.yaml").read_text()
        assert "去" in content
        assert "食飯" in content
        assert "困擾" not in content

    def test_cli_accepts_kipsutian_csv(self, tmp_path):
        db_dir = tmp_path / "ChhoeTaigiDatabase"
        db_dir.mkdir()
        taihoa = db_dir / "ChhoeTaigi_TaihoaSoanntengTuichiautian.csv"
        taihoa.write_text("KipInput,HanLoTaibunKip,HoaBun\nkhi3,去,去\n", encoding="utf-8")
        kipsutian = tmp_path / "kautian.csv"
        kipsutian.write_text("詞目id,詞目類型,漢字,羅馬字\n1,主詞目,食飯,tsia̍h-pn̄g\n", encoding="utf-8")
        out_dir = tmp_path / "output"

        main(["--input", str(tmp_path), "--output", str(out_dir), "--kipsutian-csv", str(kipsutian)])

        content = (out_dir / "phah_taibun.dict.yaml").read_text()
        assert "食飯\ttsiah8 png7" in content
        assert "tsia̍h-pn̄g\ttsiah8 png7" in content
        assert "chia̍h-pn̄g\ttsiah8 png7" in content


class TestPojIntegrityGate:
    """Fatal gate: a poisoned TL-to-POJ converter must abort the build (PLAN 9-2F)."""

    def test_broken_converter_aborts_build(self, tmp_path, monkeypatch):
        import scripts.convert_chhoetaigi as conv

        csv = tmp_path / "kautian.csv"
        csv.write_text("漢字,羅馬字\n食飯,tsia̍h-pn̄g\n", encoding="utf-8")
        monkeypatch.setattr(conv, "tl_to_poj", lambda tl: "XX" + tl)

        with pytest.raises(SystemExit):
            conv.convert_chhoetaigi([], [], tmp_path / "out.dict.yaml", kipsutian_paths=[csv])


def test_grammar_entries_add_missing_and_only_raise(tmp_path):
    """文法虛詞組合: 無的詞加入 (食甲), 有的詞權重提起來 (去矣 蓋過 去啊), 袂共較懸的降落去."""
    from scripts.convert_chhoetaigi import apply_grammar_entries

    entries = [
        {"hanlo": "去矣", "rime_key": "khi3 ah4", "weight": 7799},
        {"hanlo": "去啊", "rime_key": "khi3  ah4", "weight": 14595},
        {"hanlo": "矣未", "rime_key": "ah4 bue7", "weight": 9500},
    ]
    rows = tmp_path / "g.tsv"
    rows.write_text(
        "# c\n去矣\tkhi3 ah4\t14700\tx\n矣未\tah4 bue7\t8900\tx\n食甲\ttsiah8 kah4\t0\tx\n", encoding="utf-8"
    )
    assert apply_grammar_entries(entries, rows) == 2
    weights = {(e["hanlo"], e["rime_key"]): e["weight"] for e in entries}
    assert weights[("去矣", "khi3 ah4")] > weights[("去啊", "khi3  ah4")]
    assert weights[("矣未", "ah4 bue7")] == 9500
    assert weights[("食甲", "tsiah8 kah4")] == 0

    bad = tmp_path / "bad.tsv"
    bad.write_text("食甲\ttsiah8 kah4\n", encoding="utf-8")
    with pytest.raises(ValueError, match="bad row"):
        apply_grammar_entries(entries, bad)


def test_shipped_grammar_entries_load():
    from scripts.convert_chhoetaigi import GRAMMAR_ENTRIES_PATH, apply_grammar_entries

    entries: list[dict] = []
    assert apply_grammar_entries(entries, GRAMMAR_ENTRIES_PATH) == len(entries) > 0


def test_weight_overrides_apply_and_reject_stale_rows(tmp_path):
    """Curated weights replace the computed one; a row for a missing entry fails loud."""
    from scripts.convert_chhoetaigi import apply_weight_overrides

    entries = [{"hanlo": "矣", "rime_key": "ah4", "weight": 1200}, {"hanlo": "啊", "rime_key": "ah4", "weight": 1320}]
    ok = tmp_path / "w.tsv"
    ok.write_text("# c\n矣\tah4\t2800\t理由\n", encoding="utf-8")
    assert apply_weight_overrides(entries, ok) == 1
    assert entries[0]["weight"] == 2800 and entries[1]["weight"] == 1320

    stale = tmp_path / "s.tsv"
    stale.write_text("矣\tah9\t2800\t舊列\n", encoding="utf-8")
    with pytest.raises(ValueError, match="no dictionary entry"):
        apply_weight_overrides(entries, stale)


def test_weight_override_zero_removes_only_that_reading(tmp_path):
    """權重 0 = 提掉這个詞身份: 甘字典「的 teh」予搭配表推贏「咧」(早的 字面捷出現)。

    仝字別个讀音 (的 ê) 愛留: 詞身份 = 漢字 + 讀音。
    """
    from scripts.convert_chhoetaigi import apply_weight_overrides, remove_overridden_entries

    entries = [
        {"hanlo": "的", "rime_key": "teh4", "weight": 200},
        {"hanlo": "的", "rime_key": "e5", "weight": 3424},
        {"hanlo": "咧", "rime_key": "teh4", "weight": 2155},
    ]
    rows = tmp_path / "w.tsv"
    rows.write_text("的\tteh4\t0\t甘字典讀音\n一的\ttsit8 e5\t0\t斷片\n", encoding="utf-8")
    # convert 時 bigram 詞組 (一的) 猶未加入: 提掉的列愛等 Step 8b 才檢查。
    assert apply_weight_overrides(entries, rows) == 0
    entries.append({"hanlo": "一的", "rime_key": "tsit8 e5", "weight": 900})
    assert remove_overridden_entries(entries, rows) == 2
    assert [(e["hanlo"], e["rime_key"]) for e in entries] == [("的", "e5"), ("咧", "teh4")]
    with pytest.raises(ValueError, match="no dictionary entry"):
        remove_overridden_entries(entries, rows)


def test_normalize_dict_cli_removes_weight_zero_rows(tmp_path):
    """build_all Step 8b (--normalize-dict) 是 bigram 詞組加入了後唯一提掉的時機。"""
    from scripts.convert_chhoetaigi import main

    dict_file = tmp_path / "d.dict.yaml"
    dict_file.write_text("---\nname: t\n...\n一个\ttsit8 e5\t16341\n一的\ttsit8 e5\t900\n", encoding="utf-8")
    rows = tmp_path / "w.tsv"
    rows.write_text("一的\ttsit8 e5\t0\t斷片\n", encoding="utf-8")
    main(["--normalize-dict", str(dict_file), "--weight-overrides", str(rows)])
    body = dict_file.read_text(encoding="utf-8")
    assert "一个\ttsit8 e5\t16341" in body and "一的" not in body
