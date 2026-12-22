"""Behavioral contracts for the build_all.py orchestration pipeline.

These tests pin three production properties of the full dictionary build:

1. A fresh data/ directory must feed ALL wired corpus frequencies into the
   dictionary conversion step on a SINGLE run — corpus extraction steps
   must run BEFORE the ChhoeTaigi conversion that consumes their TSVs.
   (Before the fix, nmtl/KipSutian frequencies only reached the main
   dictionary on the second run, via stale TSVs left in data/.)
2. A run whose light-tone rules source is missing must degrade gracefully
   when corpus sentences exist — no NameError from a conditionally bound
   output path.
3. A failed (or skipped) dictionary conversion must never layer appends
   onto a previous build's dictionary, and must end BUILD FAILED with a
   non-zero exit code — never a false BUILD COMPLETE.

The pipeline is driven with a fake subprocess runner that simulates each
child script's output artifacts, so ordering and wiring are asserted
without executing the real (multi-minute) extraction steps.
"""

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts.build_all import main

MINIMAL_DICT = (
    "---\n"
    "name: phah_taibun\n"
    'version: "0.9.0"\n'
    "sort: by_weight\n"
    "use_preset_vocabulary: false\n"
    "...\n"
    "食\ttsiah8\t640\n"
    "食飯\ttsiah8 png7\t1536\n"
)

FREQ_TSV = "e5\t10\ngua2\t5\n"
SENTENCE = "gua2 tsiah8 png7\n"


def _value_after(cmd: list[str], flag: str) -> str | None:
    try:
        return cmd[cmd.index(flag) + 1]
    except (ValueError, IndexError):
        return None


class FakeRunner:
    """Record every child command; simulate success outputs (or failures)."""

    def __init__(self, fail_scripts: frozenset[str] = frozenset()):
        self.commands: list[list[str]] = []
        self.fail_scripts = fail_scripts

    def __call__(self, cmd, capture_output=False):
        self.commands.append(list(cmd))
        script = Path(cmd[1]).name if len(cmd) > 1 else ""
        if script in self.fail_scripts:
            return SimpleNamespace(returncode=1)

        freq = _value_after(cmd, "--output")
        sentences = _value_after(cmd, "--sentences")
        if freq and script.startswith("extract_"):
            Path(freq).write_text(FREQ_TSV, encoding="utf-8")
            if sentences:
                Path(sentences).write_text(SENTENCE, encoding="utf-8")
        if script == "extract_naer_freq.py":
            Path(_value_after(cmd, "--identity-output")).write_text("作用\ttsok4-iong7\t3\n", encoding="utf-8")
            Path(_value_after(cmd, "--freq-output")).write_text("tsok4-iong7\t3\n", encoding="utf-8")
            Path(_value_after(cmd, "--bigram-output")).write_text("予\thoo7\t我\tgua2\t9\n", encoding="utf-8")
        if script == "build_naer_review.py" and freq:
            Path(freq).write_text("naer\t雙語\tsiang1 gi2\t600\n", encoding="utf-8")
        if script == "extract_identity_freq.py" and freq:
            Path(freq).write_text("我\tgua2\t5\n", encoding="utf-8")
            Path(_value_after(cmd, "--bigram-output")).write_text("一\ttsit8\t種\ttsiong2\t7\n", encoding="utf-8")
        if script == "convert_chhoetaigi.py" and freq:
            # --output of convert_chhoetaigi is the output *directory*;
            # the dictionary lands inside it.
            (Path(freq) / "phah_taibun.dict.yaml").write_text(MINIMAL_DICT, encoding="utf-8")
        if script == "build_dictionary_supplement.py" and freq:
            Path(freq).write_text(
                "食\ttsiah8\t900\n新詞\tsin1 su5\t700\n一種\ttsit8 tsiong2\t700\n食\ttsiah8\t700\n",
                encoding="utf-8",
            )
            report = _value_after(cmd, "--report")
            if report:
                Path(report).write_text("", encoding="utf-8")
        if script == "build_phrases.py" and freq:
            Path(freq).write_text("食飯\ttsiah8 png7\t900\n好矣\tho2 ah4\t616\n", encoding="utf-8")
        if script == "build_lighttone_entries.py" and freq:
            # 食飯 tsiah8␣␣png7 duplicates a core row's identity under the
            # double-space light-tone key at an absurd weight: the final
            # in-process invariant pass must cap it below the plain parent
            # (repro of the shipped inversion tng2␣␣lai5=7108 > tng2 lai5=3386).
            Path(freq).write_text("阿\ta2\t300\n食飯\ttsiah8  png7\t9999\n好矣\tho2 ah4\t505\n", encoding="utf-8")
        if script == "parse_lkk_rules.py" and freq:
            Path(freq).write_text("rules: {}\n", encoding="utf-8")
        if script == "parse_lighttone.py" and freq:
            Path(freq).write_text("{}\n", encoding="utf-8")
        if script == "parse_moe700.py" and freq:
            Path(freq).write_text("字:\n", encoding="utf-8")
        if script == "build_hoabun_map.py" and freq:
            Path(freq).write_text("我\tgua2\n", encoding="utf-8")
        if script == "build_wordlist.py" and freq:
            Path(freq).write_text("食\ttsiah8\n", encoding="utf-8")
        if script == "parse_stti.py" and freq:
            Path(freq).write_text("110\t110\tit4 it4 khong3\n", encoding="utf-8")
        if script == "taigitv_words.py" and freq:
            Path(freq).write_text("新創\t新創\tsin1 tshong3\n", encoding="utf-8")
        if script == "parse_placenames.py" and freq:
            Path(freq).write_text("左營\t左營\ttso2 iann5\t700\n新地名\t新地名\tsin1 tua7\t650\n", encoding="utf-8")
        return SimpleNamespace(returncode=0)

    def index_of(self, script_name: str) -> int:
        for i, cmd in enumerate(self.commands):
            if len(cmd) > 1 and Path(cmd[1]).name == script_name:
                return i
        raise AssertionError(f"{script_name} was never invoked")


def make_data_dir(
    root: Path, *, with_chhoetaigi: bool = True, with_lighttone: bool = True, with_naer: bool = False
) -> Path:
    """Create a data/ tree whose every pipeline input exists as a marker."""
    data = root / "data"
    (data / "icorpus_ka1_han3-ji7" / "語料").mkdir(parents=True)
    (data / "icorpus_ka1_han3-ji7" / "語料" / "自動標人工改音標.txt").write_text("", encoding="utf-8")
    (data / "icorpus_ka1_han3-ji7" / "語料" / "自動標人工改漢字.txt").write_text("", encoding="utf-8")
    for d in [
        "Ungian_2009_KIPsupin",
        "kok4hau7-kho3pun2",
        "nmtl_2006_dadwt",
    ]:
        (data / d).mkdir()
    (data / "Sin1pak8tshi7_2015_900-le7ku3").mkdir()
    (data / "Sin1pak8tshi7_2015_900-le7ku3" / "minnan900.json").write_text("[]", encoding="utf-8")
    kip = data / "KipSutianDataMirror" / "public" / "20260101" / "bunji"
    kip.mkdir(parents=True)
    (kip / "kautian.csv").write_text("漢字,羅馬字\n", encoding="utf-8")
    if with_chhoetaigi:
        (data / "ChhoeTaigiDatabase").mkdir()
    (data / "lkk_yongji.csv").write_text("字,音\n", encoding="utf-8")
    if with_lighttone:
        lt = data / "khin1siann1-hun1sik4" / "輕聲詞資料"
        lt.mkdir(parents=True)
        (lt / "全部輕聲詞.csv").write_text("詞,音\n", encoding="utf-8")
    (data / "700iongji.csv").write_text("字,音\n", encoding="utf-8")
    if with_naer:
        (data / "naer").mkdir()
        (data / "naer" / "apply-template.xlsx").write_bytes(b"")
    (data / "Taigi-Input-method-dictionary-supplement").mkdir()
    return data


@pytest.fixture()
def run_build(tmp_path, monkeypatch):
    """Run build_all.main against a fixture tree; return runner + paths."""

    def _run(data: Path, out: Path, fail_scripts: frozenset[str] = frozenset()):
        monkeypatch.chdir(tmp_path)  # keep dist/ snapshots inside tmp
        runner = FakeRunner(fail_scripts)
        monkeypatch.setattr(sys.modules["scripts.build_all"].subprocess, "run", runner)
        main(["--data-dir", str(data), "--output-dir", str(out)])
        return runner

    return _run


class TestCorpusOrdering:
    """D1: extraction must precede the conversion that consumes it."""

    def test_fresh_run_feeds_all_six_corpora_into_conversion(self, run_build, tmp_path):
        data = make_data_dir(tmp_path)
        out = tmp_path / "schema"
        runner = run_build(data, out)

        convert_i = runner.index_of("convert_chhoetaigi.py")
        convert_cmd = runner.commands[convert_i]
        assert "--corpus-freq" in convert_cmd
        freq_args = convert_cmd[convert_cmd.index("--corpus-freq") + 1 :]
        attached: set[str] = set()
        for arg in freq_args:
            if arg.startswith("--"):
                break
            attached.add(Path(arg).name)
        assert attached == {
            "icorpus_freq.tsv",
            "ungian_freq.tsv",
            "kok4hau7_freq.tsv",
            "900leku_freq.tsv",
            "nmtl_freq.tsv",
            "kipsutian_sent_freq.tsv",
        }

    def test_naer_corpus_feeds_tl_weights_phrases_and_hints(self, run_build, tmp_path):
        """國教院例句: TL 詞頻入權重、相連詞身份入詞組; 詞身份次數干焦排提示例詞。

        詞身份次數若入權重, 語料細, 無出現的同音字會予降 (圳 輸 俊) — 真引擎實測退步。
        """
        data = make_data_dir(tmp_path, with_naer=True)
        runner = run_build(data, tmp_path / "schema")

        def args_after(cmd, flag):
            rest = cmd[cmd.index(flag) + 1 :]
            end = next((i for i, a in enumerate(rest) if a.startswith("--")), len(rest))
            return {Path(a).name for a in rest[:end]}

        convert_i = runner.index_of("convert_chhoetaigi.py")
        assert runner.index_of("extract_naer_freq.py") < convert_i
        convert = runner.commands[convert_i]
        assert "naer_freq.tsv" in args_after(convert, "--corpus-freq")
        assert args_after(convert, "--identity-freq") == {"identity_freq.tsv"}
        phrases = runner.commands[runner.index_of("build_phrases.py")]
        assert args_after(phrases, "--identity-bigrams") == {"identity_bigrams.tsv", "naer_bigrams.tsv"}
        hints = runner.commands[runner.index_of("build_homograph_hints.py")]
        assert args_after(hints, "--identity-freq") == {"identity_freq.tsv", "naer_identity.tsv"}

    def test_grammar_is_built_from_the_final_dictionary(self, run_build, tmp_path):
        """octagram 搭配表愛用最後的字典 (正規化了) 的寫法, 毋是語料原本的寫法。"""
        data = make_data_dir(tmp_path)
        out = tmp_path / "schema"
        runner = run_build(data, out)
        grammar_i = runner.index_of("build_grammar.py")
        assert grammar_i > runner.index_of("convert_chhoetaigi.py")
        cmd = runner.commands[grammar_i]
        assert cmd[cmd.index("--dict") + 1] == str(out / "phah_taibun.dict.yaml")
        assert cmd[cmd.index("--orthography") + 1] == str(data / "orthography_pairs.tsv")

    def test_ranking_model_replaces_weights_after_every_step_that_reads_them(self, run_build, tmp_path):
        """語料機率權重是尾步: 同字異音提示、詞表愛看原本的權重; 轉兩擺會走精。"""
        data = make_data_dir(tmp_path)
        out = tmp_path / "schema"
        runner = run_build(data, out)
        model_i = runner.index_of("build_language_weights.py")
        for script in ("build_homograph_hints.py", "build_wordlist.py"):
            assert runner.index_of(script) < model_i
        model = runner.commands[model_i]
        assert model[model.index("--dict") + 1] == str(out / "phah_taibun.dict.yaml")
        assert model[model.index("--output-dir") + 1] == str(out)

    def test_wordlist_marks_phrases_from_the_grammar_pass_boundary_counts(self, run_build, tmp_path):
        """詞界統計佮搭配表仝一擺語料掃描出來; 字詞表愛等伊, 才分會出詞佮片語 (我欲)。"""
        data = make_data_dir(tmp_path)
        (data / "word_boundaries.tsv").write_text("我欲\t1\t252\n", encoding="utf-8")
        runner = run_build(data, tmp_path / "schema")
        grammar = runner.commands[runner.index_of("build_grammar.py")]
        assert grammar[grammar.index("--boundaries-out") + 1] == str(data / "word_boundaries.tsv")
        wordlist_i = runner.index_of("build_wordlist.py")
        assert wordlist_i > runner.index_of("build_grammar.py")
        wordlist = runner.commands[wordlist_i]
        assert wordlist[wordlist.index("--boundaries") + 1] == str(data / "word_boundaries.tsv")

    def test_reviewed_naer_words_are_appended_to_dictionary(self, run_build, tmp_path):
        """審核表 apply 的新詞 (雙語) 入主字典; 審核表無就無這步。"""
        data = make_data_dir(tmp_path)
        (tmp_path / "scripts").mkdir()
        (tmp_path / "scripts" / "naer_lexicon_review.tsv").write_text(
            "雙語\tsiang1 gi2\t新詞\t25\tapply\tx\n", encoding="utf-8"
        )
        out = tmp_path / "schema"
        run_build(data, out)
        lines = (out / "phah_taibun.dict.yaml").read_text(encoding="utf-8").splitlines()
        assert [ln.split("\t")[:2] for ln in lines].count(["雙語", "siang1 gi2"]) == 1

    def test_late_corpora_extract_before_conversion(self, run_build, tmp_path):
        """nmtl/KipSutian extractors must precede convert_chhoetaigi."""
        data = make_data_dir(tmp_path)
        out = tmp_path / "schema"
        runner = run_build(data, out)

        convert_i = runner.index_of("convert_chhoetaigi.py")
        for extractor in [
            "extract_nmtl.py",
            "extract_kipsutian_sentences.py",
        ]:
            assert runner.index_of(extractor) < convert_i, (
                f"{extractor} must run before convert_chhoetaigi.py on a fresh run"
            )


class TestDegradedRuns:
    """D2: missing light-tone rules must not crash the pipeline."""

    def test_missing_lighttone_rules_with_sentences_completes(self, run_build, tmp_path, capsys):
        data = make_data_dir(tmp_path, with_lighttone=False)
        out = tmp_path / "schema"
        run_build(data, out)  # must not raise NameError
        captured = capsys.readouterr().out
        assert "BUILD COMPLETE" in captured


class TestSupplementAppend:
    """Step 3b appends must never duplicate existing (text, code) rows.

    The supplement is editorial curation for words the core dictionaries
    miss; a (text, code) row already in the freshly built dictionary is a
    fatal validate_dict gate (duplicate entry), so the append must skip it.
    Rows sourced from written_supplement.tsv (weight 700) follow the same
    gate: a core duplicate is skipped, a unique word is appended at 700.
    """

    def test_supplement_rows_dedup_against_core_dict(self, run_build, tmp_path):
        data = make_data_dir(tmp_path)
        out = tmp_path / "schema"
        run_build(data, out)

        lines = (out / "phah_taibun.dict.yaml").read_text(encoding="utf-8").splitlines()
        tsiah = [ln for ln in lines if ln.split("\t")[:2] == ["食", "tsiah8"]]
        new_row = [ln for ln in lines if ln.startswith("新詞\t")]
        written_unique = [ln for ln in lines if ln.split("\t")[:2] == ["一種", "tsit8 tsiong2"]]
        assert len(tsiah) == 1, "supplement duplicate of a core row must be skipped"
        assert tsiah[0] == "食\ttsiah8\t640", "the freshly built core row wins"
        assert new_row == ["新詞\tsin1 su5\t700"]
        assert written_unique == ["一種\ttsit8 tsiong2\t700"]

    def test_step_3b_passes_written_supplement_extra_file(self, run_build, tmp_path):
        """Step 3b must wire scripts/data/written_supplement.tsv when it exists."""
        data = make_data_dir(tmp_path)
        written = tmp_path / "scripts" / "data" / "written_supplement.tsv"
        written.parent.mkdir(parents=True)
        written.write_text("一種\ttsit8 tsiong2\n", encoding="utf-8")
        out = tmp_path / "schema"
        runner = run_build(data, out)

        cmd = runner.commands[runner.index_of("build_dictionary_supplement.py")]
        extra = _value_after(cmd, "--extra-file")
        assert extra is not None, "build_all must pass --extra-file for the written supplement"
        assert Path(extra).name == "written_supplement.tsv"


class TestMoeSourcesAppend:
    """Step 3d parses MOE STTI/placenames and appends fresh TSVs only."""

    def make_moe_markers(self, data: Path) -> None:
        (data / "stti_ttg").mkdir()
        (data / "stti_ttg" / "ttg_20241219.ods").write_text("", encoding="utf-8")
        (data / "moe_placenames" / "odt").mkdir(parents=True)
        (data / "moe_placenames" / "odt" / "list.odt").write_text("", encoding="utf-8")

    def test_parses_and_appends_with_weight_column(self, run_build, tmp_path):
        data = make_data_dir(tmp_path)
        self.make_moe_markers(data)
        out = tmp_path / "schema"
        runner = run_build(data, out)

        stti_cmd = runner.commands[runner.index_of("parse_stti.py")]
        assert Path(_value_after(stti_cmd, "--output")).name == "stti_entries.tsv"
        placename_cmd = runner.commands[runner.index_of("parse_placenames.py")]
        assert Path(_value_after(placename_cmd, "--output")).name == "placename_entries.tsv"

        dict_text = (out / "phah_taibun.dict.yaml").read_text(encoding="utf-8")
        assert "110\tit4 it4 khong3\t600\n" in dict_text  # STTI default tier
        assert "左營\ttso2 iann5\t700\n" in dict_text  # placename primary weight
        assert "新地名\tsin1 tua7\t650\n" in dict_text  # placename secondary weight
        assert "新詞\tsin1 su5\t700\n" in dict_text  # supplement path untouched

        hoabun_cmd = runner.commands[runner.index_of("build_hoabun_map.py")]
        extras = {Path(hoabun_cmd[i + 1]).name for i, arg in enumerate(hoabun_cmd) if arg == "--extra-tsv"}
        assert extras == {"stti_entries.tsv", "placename_entries.tsv"}

    def test_taigitv_snapshot_is_appended_and_feeds_hoabun_map(self, run_build, tmp_path):
        """台語台新詞辭庫快照 (committed, 免網路) 入主字典佮華語對照。"""
        data = make_data_dir(tmp_path)
        (tmp_path / "scripts").mkdir()
        (tmp_path / "scripts" / "taigitv_words.tsv").write_text("1\t新創\tsin-tshòng\t新創\t\n", encoding="utf-8")
        out = tmp_path / "schema"
        runner = run_build(data, out)

        cmd = runner.commands[runner.index_of("taigitv_words.py")]
        assert cmd[2] == "entries"
        assert Path(_value_after(cmd, "--output")).name == "taigitv_entries.tsv"
        # 辭庫新詞佮 NAER 審核同一層 (600)
        assert "新創\tsin1 tshong3\t600\n" in (out / "phah_taibun.dict.yaml").read_text(encoding="utf-8")
        hoabun_cmd = runner.commands[runner.index_of("build_hoabun_map.py")]
        extras = {Path(hoabun_cmd[i + 1]).name for i, arg in enumerate(hoabun_cmd) if arg == "--extra-tsv"}
        assert "taigitv_entries.tsv" in extras

    def test_taigitv_entry_without_snapshot_is_skipped(self, run_build, tmp_path):
        data = make_data_dir(tmp_path)
        runner = run_build(data, tmp_path / "schema")
        with pytest.raises(AssertionError):
            runner.index_of("taigitv_words.py")

    def test_failed_parse_leaves_stale_tsv_unconsumed(self, run_build, tmp_path):
        data = make_data_dir(tmp_path)
        (data / "moe_placenames" / "odt").mkdir(parents=True)
        (data / "moe_placenames" / "odt" / "list.odt").write_text("", encoding="utf-8")
        stale = data / "placename_entries.tsv"
        stale.write_text("舊地名\t舊地名\tku7 tua7\t700\n", encoding="utf-8")
        out = tmp_path / "schema"

        with pytest.raises(SystemExit):
            run_build(data, out, fail_scripts=frozenset({"parse_placenames.py"}))

        dict_text = (out / "phah_taibun.dict.yaml").read_text(encoding="utf-8")
        assert "舊地名" not in dict_text

    def test_moe700_step_merges_900_corpus(self, run_build, tmp_path):
        data = make_data_dir(tmp_path)
        out = tmp_path / "schema"
        runner = run_build(data, out)

        cmd = runner.commands[runner.index_of("parse_moe700.py")]
        leku = _value_after(cmd, "--leku900")
        assert leku is not None and leku.endswith("minnan900.json")


class TestFailLoud:
    """D3: no dictionary rebuild ⇒ no appends to stale dict, exit non-zero."""

    def test_failed_conversion_leaves_stale_dict_untouched(self, run_build, tmp_path):
        data = make_data_dir(tmp_path)
        out = tmp_path / "schema"
        out.mkdir()
        stale = out / "phah_taibun.dict.yaml"
        stale.write_text(MINIMAL_DICT, encoding="utf-8")
        stale_bytes = stale.read_bytes()

        with pytest.raises(SystemExit) as exc:
            run_build(data, out, fail_scripts=frozenset({"convert_chhoetaigi.py"}))

        assert exc.value.code == 1
        assert stale.read_bytes() == stale_bytes, "appends must never layer onto a previous build's dictionary"

    def test_missing_chhoetaigi_fails_build(self, run_build, tmp_path, capsys):
        data = make_data_dir(tmp_path, with_chhoetaigi=False)
        out = tmp_path / "schema"

        with pytest.raises(SystemExit) as exc:
            run_build(data, out)

        assert exc.value.code == 1
        assert "BUILD FAILED" in capsys.readouterr().out


class TestLighttoneCap:
    """Step 9 (enforce_dict_file_invariant) must cap light-tone rows below parent.

    The fake light-tone TSV ships 食飯 tsiah8␣␣png7=9999, duplicating the
    core row 食飯 tsiah8 png7=1536 (re-appended at 900 by the phrase
    builder). The final in-process pass is the single cap authority, so
    the assembled dict must ship the LT row at most parent-100; without
    it the row stays 9999 — the shipped 轉來 tng2␣␣lai5=7108 > 3386
    inversion.
    """

    def test_appended_double_space_row_capped_below_parent(self, run_build, tmp_path):
        data = make_data_dir(tmp_path)
        out = tmp_path / "schema"
        run_build(data, out)

        lines = (out / "phah_taibun.dict.yaml").read_text(encoding="utf-8").splitlines()
        parents = [int(ln.split("\t")[2]) for ln in lines if ln.split("\t")[:2] == ["食飯", "tsiah8 png7"]]
        lt = [ln for ln in lines if ln.split("\t")[:2] == ["食飯", "tsiah8  png7"]]
        assert max(parents) == 1536, "core parent row must survive the pipeline"
        assert lt == ["食飯\ttsiah8  png7\t1436"], "LT row must sit at parent-100 after Step 9"

    def test_identity_mined_by_both_phrases_and_light_tone_is_appended_once(self, run_build, tmp_path):
        """好矣 ho2 ah4: 詞組佮輕聲兩步攏對仝一本字典挖出來, 袂使重複 (validate 會擋 release)。"""
        data = make_data_dir(tmp_path)
        out = tmp_path / "schema"
        run_build(data, out)

        lines = (out / "phah_taibun.dict.yaml").read_text(encoding="utf-8").splitlines()
        assert [ln.split("\t")[:2] for ln in lines].count(["好矣", "ho2 ah4"]) == 1
