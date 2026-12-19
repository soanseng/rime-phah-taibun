"""Romanization behavior tests for the real Lua core (phah_taibun_data).

Covers tone-mark placement — TL per the MOE Tâi-lô handbook, POJ per the
standard Pe̍h-ōe-jī convention ("iu"/"ui" mark the u; open-syllable "oa"/"oe"
mark the o; vowel-less syllables mark the nasal consonant, e.g. mn̂g) — and
the POJ formal glyphs (ⁿ, o͘) in tl_to_poj. Drives the actual Lua modules
via a plain-Lua subprocess like test_lua_learn.py.
"""

import shutil
import subprocess
import textwrap
import unicodedata
from pathlib import Path

ROOT = Path(__file__).parent.parent
LUA_EXECUTABLE = shutil.which("lua") or shutil.which("lua5.4") or "lua"

PREAMBLE = textwrap.dedent(
    r"""
    package.path = "lua/?.lua;" .. package.path
    local data = require("phah_taibun_data")
    local function eq(name, got, want)
      assert(got == want,
             name .. ": got " .. got .. " (want " .. want .. ")")
    end
    """
)


def run_lua(script: str) -> str:
    result = subprocess.run(
        [LUA_EXECUTABLE, "-"],
        input=script,
        capture_output=True,
        text=True,
        cwd=ROOT,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    return result.stdout.strip()


def test_syllabic_nasals_mark_the_n_of_ng():
    """Vowel-less syllables mark ng's n (mn̂g), never the onset m; bare m → m̄.

    POJ convention: "If the syllable has no vowel, mark the nasal
    consonant: m̄, ǹg, mn̂g" (amoytainan.wordpress.com, POJ tone markings).
    """
    out = run_lua(
        PREAMBLE
        + textwrap.dedent(
            r"""
        eq("mng5 門", data.format_romanization("mng5"), "mn\u{0302}g")
        eq("mng7 問", data.format_romanization("mng7"), "mn\u{0304}g")
        eq("nng7 卵", data.format_romanization("nng7"), "nn\u{0304}g")
        eq("ng5 黃", data.format_romanization("ng5"), "n\u{0302}g")
        eq("m7 毋", data.format_romanization("m7"), "m\u{0304}")
        print("OK")
        """
        )
    )
    assert out == "OK"


def test_tl_to_poj_emits_formal_glyphs():
    """nn → ⁿ (nng guarded), oo → o͘ (tone mark stays on the first o)."""
    out = run_lua(
        PREAMBLE
        + textwrap.dedent(
            r"""
        eq("nasal + h coda", data.tl_to_poj("sannh4"), "sa\u{207F}h4")
        eq("syllabic nng keeps nn", data.tl_to_poj("nng7"), "nng7")
        eq("toned nn̄g keeps nn", data.tl_to_poj("nn\u{0304}g"), "nn\u{0304}g")
        eq("nasalization", data.tl_to_poj("khuann3"), "khoa\u{207F}3")
        eq("toned oo → tó͘", data.tl_to_poj("t\u{0301}oo"), "t\u{0301}o\u{0358}")
        print("OK")
        """
        )
    )
    assert out == "OK"


def test_poj_diphthong_tone_mark_repositioning():
    """POJ placement: oa/oe open (and +ⁿ) mark the o; codas keep a/e;
    ui/iu both mark the u; syllabic nasals mark the nasal (mn̂g)."""
    out = run_lua(
        PREAMBLE
        + textwrap.dedent(
            r"""
        local pj = function(num)
          return data.poj_fix_diacritics(
            data.format_romanization(data.tl_to_poj(num)))
        end
        eq("gōa (open)", pj("gua7"), "go\u{0304}a")
        eq("koán (coda n → a)", pj("kuan2"), "koa\u{0301}n")
        eq("khòaⁿ (nasalization → o)", pj("khuann3"), "kho\u{0300}a\u{207F}")
        eq("hōe (open)", pj("ue7"), "o\u{0304}e")
        eq("goe̍h (coda h → e)", pj("gueh8"), "goe\u{030D}h")
        eq("chúi (ui → u)", pj("tsui2"), "chu\u{0301}i")
        eq("khiû (iu → u, same as TL)", pj("khiu5"), "khiu\u{0302}")
        eq("mn̂g (POJ too)", pj("mng5"), "mn\u{0302}g")
        print("OK")
        """
        )
    )
    assert out == "OK"


def test_tl_to_poj_converts_toned_ing_ik_and_capitals():
    """Hanlo/Latin candidate text arrives already tone-marked (sīng酒) and
    sometimes capitalized (Tsu-ná-mih); POJ mode must still spell eng/ek,
    ch/chh, oa/oe and o͘ — otherwise POJ users see TL spellings."""
    out = run_lua(
        PREAMBLE
        + textwrap.dedent(
            r"""
        eq("precomposed ī+ng", data.tl_to_poj("s\u{012B}ng酒"), "s\u{0113}ng酒")
        eq("í+ng inside hanlo", data.tl_to_poj("尾ts\u{00ED}ng指"), "尾ch\u{00E9}ng指")
        eq("î+ng at end", data.tl_to_poj("p\u{00EE}ng"), "p\u{00EA}ng")
        eq("i+U+030D+k", data.tl_to_poj("li\u{030D}k"), "le\u{030D}k")
        eq("ì+k before hyphen", data.tl_to_poj("s\u{00EC}k-tsu\u{00ED}"), "s\u{00E8}k-chu\u{00ED}")
        eq("capital Ts", data.tl_to_poj("Tsu-n\u{00E1}-mih"), "Chu-n\u{00E1}-mih")
        eq("capital Tsh", data.tl_to_poj("Tshit-ni\u{00FB}-m\u{00E1}"), "Chhit-ni\u{00FB}-m\u{00E1}")
        eq("capital Ua", data.tl_to_poj("Ua-tsu\u{00ED}"), "Oa-chu\u{00ED}")
        eq("capital Ing", data.tl_to_poj("Ing-ko"), "Eng-ko")
        eq("capital Í+k", data.tl_to_poj("\u{00CD}k"), "\u{00C9}k")
        eq("capital Oo", data.tl_to_poj("Oo"), "O\u{0358}")
        eq("tiong unchanged", data.tl_to_poj("tiong"), "tiong")
        eq("ingenious boundary", data.tl_to_poj("s\u{012B}nga"), "s\u{012B}nga")
        eq("capital Oé → Óe", data.poj_fix_diacritics("Oe\u{0301}"), "O\u{0301}e")
        eq("capital Uí → Úi", data.poj_fix_diacritics("Ui\u{0301}"), "U\u{0301}i")
        print("OK")
        """
        )
    )
    assert out == "OK"


def _sentence_script(wordlist: str, body: str) -> str:
    """Load phah_taibun_data against a temp wordlist (rime_api user dir stub).

    `dir` (the temp user dir) stays visible to `body`: modules load data files
    lazily, so the body may add more of them before calling in.
    """
    return (
        textwrap.dedent(
            r"""
            local dir = os.tmpname()
            os.remove(dir)
            os.execute("mkdir -p " .. dir)
            local f = assert(io.open(dir .. "/phah_taibun.wordlist", "w"))
            f:write([==[WORDLIST]==])
            f:close()
            rime_api = { get_user_data_dir = function() return dir end,
                         get_shared_data_dir = function() return nil end }
            """
        ).replace("WORDLIST", wordlist)
        + PREAMBLE
        + textwrap.dedent(body)
    )


LKK_RULES = """\
beh:
  type: lo
  kip: beh4
  hanji: beh4=欲/要
tshit-thô:
  type: lo
  kip: tshit4 tho5
  hanji: tshit4-tho5=𨑨迌
m̄-koh:
  type: lo
  kip: m7 koh4
  hanji: m7-koh4=毋過
m̄:
  type: lo
  kip: m7
  hanji: m7=毋
  keep: 毋知=m7-tsai1/毋免=m7-bian2
ê:
  type: lo
  kip: e5
  hanji: e5=的
  scope: char
bē:
  type: lo
  kip: be7
  hanji: be7=袂/未
"""

LKK_WORDLIST = "我\tgua2\n我欲\tgua2 beh4\n去\tkhi3\n毋知\tm7 tsai1\n新\tsin1\n新的\tsin1 e5\n毋過\tm7 koh4\n"


def _lkk_script(body: str) -> str:
    return _sentence_script(
        LKK_WORDLIST,
        textwrap.dedent(
            r"""
            local rf = assert(io.open(dir .. "/hanlo_rules.yaml", "w"))
            rf:write([==[RULES]==])
            rf:close()
            local function show(v) return v == nil and "nil" or v end
            """
        ).replace("RULES", LKK_RULES)
        + textwrap.dedent(body),
    )


def test_lkk_first_sentence_writes_lkk_roman_words_in_roman():
    """LKK 漢羅第一: 組句出來的 欲, 𨑨迌, 的 照 LKK 寫羅馬字, 仝音別詞 (賣) 毋動."""
    out = run_lua(
        _lkk_script(
            r"""
            print(show(data.lkk_romanize("我欲去𨑨迌", "gua2 beh4 khi3 tshit4 tho5")))
            print(show(data.lkk_romanize("欲𨑨迌", "beh4 tshit4 tho5")))
            print(show(data.lkk_romanize("新的", "sin1 e5")))
            print(show(data.lkk_romanize("鬥跤手--的", "tau3 kha1 tshiu2--e5")))
            print(show(data.lkk_romanize("我毋知", "gua2 m7 tsai1")))
            print(show(data.lkk_romanize("我欲去", "gua2 beh4 khi3")))
            print(show(data.lkk_romanize("毋知", "m7 tsai7")))
            print(show(data.lkk_romanize("我賣", "gua2 be7")))
            print(show(data.lkk_romanize("我袂去", "gua2 be7 khi3")))
            """
        )
    )
    # the formatter writes tone marks as combining characters
    assert [unicodedata.normalize("NFC", line) for line in out.splitlines()] == [
        "我beh去tshit-thô",
        # two roman words side by side stay two words
        "beh tshit-thô",
        "新ê",
        "鬥跤手--ê",
        # 毋 inside the 教典 word 毋知 is not a word of its own
        "nil",
        # 我欲 is only a corpus bigram in the wordlist, not a word: 欲 stands alone
        "我beh去",
        # kept is the word 毋知 read m7 tsai1; another reading is another word
        "m̄知",
        "nil",
        "我bē去",
    ]


def test_lkk_whole_word_candidate_offers_roman_form():
    """單獨一个 LKK 詞的候選 (毋過) 愛先出羅馬字; 毋是 LKK 詞的 (毋知) 無."""
    out = run_lua(
        _lkk_script(
            r"""
            print(show(data.lkk_whole_word("毋過", "m7 koh4")))
            print(show(data.lkk_whole_word("欲", "beh4")))
            print(show(data.lkk_whole_word("毋知", "m7 tsai1")))
            print(show(data.lkk_whole_word("新的", "sin1 e5")))
            """
        )
    )
    assert [unicodedata.normalize("NFC", line) for line in out.splitlines()] == ["m̄-koh", "beh", "nil", "nil"]


SENTENCE_WORDLIST = (
    "一\ttsit8|it4\n"
    "个\te5\n"
    "人\tlang5|jin5\n"
    "食飯\ttsiah8 png7\n"
    "轉\ttng2\n"
    "來\tlai5\n"
    "會\te7|hue7|e1\n"
    "曉\thiau2\n"
    "做\ttso3|tsue3\n"
    "工課\tkhang1 khue3\n"
    "日頭\tjit8 thau5\n"
    "字\tji7|li7\n"
    "作\ttso3|tsoh4\n"
)


def test_lkk_recommend_does_not_match_a_latin_substring():
    """A syllable containing the LKK key ``hu`` is not the whole LKK word."""
    out = run_lua(
        textwrap.dedent(
            r"""
        package.path = "lua/?.lua;" .. package.path
        rime_api = {
          get_user_data_dir = function() return "schema" end,
          get_shared_data_dir = function() return "schema" end,
        }
        local data = require("phah_taibun_data")
        local han, lo = data.check_lkk_recommend("khuánn", "khuann3")
        assert(not han and not lo, "khuánn must not inherit the LKK hu badge")
        print("OK")
        """
        )
    )
    assert out == "OK"


def test_sentence_romanization_toneless_tl_gets_tones_and_word_hyphens():
    """全羅免調連打: 送出愛有聲調佮詞內連字號 (毋是照抄拍的鍵)。

    國教院打字基準 (test_real_rime_naer) 量著全羅讀音干焦約 6%:
    「tsiah png」原本送出 tsiah png, 應該是 tsia̍h-pn̄g。
    """
    out = run_lua(
        _sentence_script(
            SENTENCE_WORDLIST,
            r"""
            eq("TL", data.format_sentence_romanization("一个人食飯", "tsit e lang tsiah png", false),
               "tsi\u{030D}t e\u{0302} la\u{0302}ng tsia\u{030D}h-pn\u{0304}g")
            print("OK")
            """,
        )
    )
    assert out == "OK"


def test_segment_roman_light_tone_marker_joins_the_word_before_it():
    """輕聲 -- 黏前一詞, 毋是詞界: 食飯--人 是 tsia̍h-pn̄g--lâng, 句中有輕聲嘛毋會規句變連字號。"""
    out = run_lua(
        _sentence_script(
            SENTENCE_WORDLIST,
            r"""
            eq("light tail", data.segment_roman("一个食飯--人", "tsit8 e5 tsiah8 png7--lang5", false),
               "tsi\u{030D}t e\u{0302} tsia\u{030D}h-pn\u{0304}g--la\u{0302}ng")
            eq("one syllable each side", data.segment_roman("人--个", "lang5--e5", false),
               "la\u{0302}ng--e\u{0302}")
            assert(data.segment_roman("食飯人", "tsiah8 png7--lang5", false) == nil, "marker only in the reading")
            print("OK")
            """,
        )
    )
    assert out == "OK"


def test_sentence_romanization_poj_typing_maps_to_dictionary_reading():
    """POJ 用者拍 chit e lang chiah png: 認做 TL 讀音, 送出 POJ 字形。"""
    out = run_lua(
        _sentence_script(
            SENTENCE_WORDLIST,
            r"""
            eq("POJ", data.format_sentence_romanization("一个人食飯", "chit e lang chiah png", true),
               "chi\u{030D}t e\u{0302} la\u{0302}ng chia\u{030D}h-pn\u{0304}g")
            eq("POJ oe", data.format_sentence_romanization("做工課", "cho khang khoe", true),
               "cho\u{0300} khang-kho\u{0300}e")
            print("OK")
            """,
        )
    )
    assert out == "OK"


def test_sentence_romanization_typed_tone_and_fuzzy_initial():
    """有拍調就照調揀讀音 (會 e7, e1); j, l 模糊音仝款認 (lit thau → 日頭)。"""
    out = run_lua(
        _sentence_script(
            SENTENCE_WORDLIST,
            r"""
            eq("tone typed", data.format_sentence_romanization("會曉", "e1 hiau", false), "e hia\u{0301}u")
            eq("toneless picks first", data.format_sentence_romanization("會曉", "e hiau", false),
               "e\u{0304} hia\u{0301}u")
            eq("j/l", data.format_sentence_romanization("日頭", "lit thau", false), "ji\u{030D}t-tha\u{0302}u")
            print("OK")
            """,
        )
    )
    assert out == "OK"


def test_sentence_romanization_unknown_syllable_keeps_typed_key():
    """字典查無 (簡拼、詞表無收): 保留拍的鍵, 毋通吞掉音節。"""
    out = run_lua(
        _sentence_script(
            SENTENCE_WORDLIST,
            r"""
            eq("abbrev", data.format_sentence_romanization("一个人", "tsit e l", false), "tsi\u{030D}t e\u{0302} l")
            print("OK")
            """,
        )
    )
    assert out == "OK"


def test_sentence_romanization_exact_spelling_beats_fuzzy_heavier_reading():
    """模糊音 (j/l、尾 h) 干焦是後備: 字典有拍的拼法就用伊, 毋通揀權重較懸的模糊讀音。"""
    out = run_lua(
        _sentence_script(
            SENTENCE_WORDLIST,
            r"""
            eq("li", data.format_sentence_romanization("一字", "tsit li", false), "tsi\u{030D}t li\u{0304}")
            eq("ji", data.format_sentence_romanization("一字", "tsit ji", false), "tsi\u{030D}t ji\u{0304}")
            eq("tsoh", data.format_sentence_romanization("一作", "tsit tsoh", false), "tsi\u{030D}t tsoh")
            eq("tso", data.format_sentence_romanization("一作", "tsit tso", false), "tsi\u{030D}t tso\u{0300}")
            eq("POJ chok", data.format_sentence_romanization("一作", "chit choh", true), "chi\u{030D}t choh")
            print("OK")
            """,
        )
    )
    assert out == "OK"


def test_sentence_romanization_typed_hyphen_joins_syllables():
    """使用者家己拍的 `-` 就是連字號 (家己定詞界); `'` 佮空白干焦切音節, 詞界照字典。"""
    out = run_lua(
        _sentence_script(
            SENTENCE_WORDLIST,
            r"""
            eq("hyphens", data.format_sentence_romanization("一个人食飯", "tsit-e-lang-tsiah-png", false),
               "tsi\u{030D}t-e\u{0302}-la\u{0302}ng-tsia\u{030D}h-pn\u{0304}g")
            eq("mixed", data.format_sentence_romanization("一个人食飯", "tsit'e lang-tsiah png", false),
               "tsi\u{030D}t e\u{0302} la\u{0302}ng-tsia\u{030D}h-pn\u{0304}g")
            eq("apostrophes", data.format_sentence_romanization("一个人食飯", "tsit'e'lang'tsiah'png", false),
               "tsi\u{030D}t e\u{0302} la\u{0302}ng tsia\u{030D}h-pn\u{0304}g")
            print("OK")
            """,
        )
    )
    assert out == "OK"


# 語料片語 (build_phrases, 讀音前加 ~) 會使揀讀音, 毋過毋是詞: 詞內才有連字號
PHRASE_WORDLIST = (
    "我\tgua2\n"
    "欲\tbeh4\n"
    "去\tkhi3\n"
    "看\tkhuann3\n"
    "電影\ttian7 iann2\n"
    "我欲\t~gua2 beh4\n"
    "去看\t~khi3 khuann3\n"
    "看電影\t~khuann3 tian7 iann2\n"
    "台灣\ttai5 uan5\n"
    "愛\tai3\n"
)


def test_sentence_romanization_corpus_phrase_is_not_one_word():
    """我欲去看電影: 我欲、去看 是語料片語, 送出 guá beh khì khuànn tiān-iánn, 毋是 guá-beh khì-khuànn。"""
    out = run_lua(
        _sentence_script(
            PHRASE_WORDLIST,
            r"""
            eq("phrases split",
               data.format_sentence_romanization("我欲去看電影", "gua beh khi khuann tian iann", false),
               "gua\u{0301} beh khi\u{0300} khua\u{0300}nn tia\u{0304}n-ia\u{0301}nn")
            print("OK")
            """,
        )
    )
    assert out == "OK"


def test_candidate_romanization_spaces_words_not_syllables():
    """候選家己有讀音 (字典詞條、組句註解) 嘛愛照詞分: 我愛台灣 → guá ài tâi-uân。"""
    out = run_lua(
        _sentence_script(
            PHRASE_WORDLIST,
            r"""
            local function cand(text, comment) return { text = text, comment = comment } end
            eq("numbered", data.extract_roman(cand("我愛台灣", " [gua2 ai3 tai5 uan5]")),
               "gua\u{0301} a\u{0300}i ta\u{0302}i-ua\u{0302}n")
            -- 全羅 filter 已經改寫做調符連字號的註解
            eq("formatted", data.extract_roman(cand("我欲去看電影",
               " [gua\u{0301}-beh-khi\u{0300}-khua\u{0300}nn-tia\u{0304}n-ia\u{0301}nn]")),
               "gua\u{0301} beh khi\u{0300} khua\u{0300}nn tia\u{0304}n-ia\u{0301}nn")
            -- 全羅候選文字夾羅馬字 (LKK 的 beh、tshit-thô): 羅馬字段家己一个詞
            eq("mixed", data.extract_roman(cand("我beh去", " [gua2-beh4-khi3]")),
               "gua\u{0301} beh khi\u{0300}")
            eq("mixed run", data.extract_roman(cand("我tshit-thô", " [gua2 tshit4 tho5]")),
               "gua\u{0301} tshit-tho\u{0302}")
            eq("one word", data.extract_roman(cand("電影", " [tian7 iann2]")), "tia\u{0304}n-ia\u{0301}nn")
            eq("light tone untouched", data.extract_roman(cand("轉--來", " [tng2--lai5]")),
               data.format_romanization("tng2--lai5"))
            print("OK")
            """,
        )
    )
    assert out == "OK"


def test_typed_hyphens_join_committed_words():
    """拍 gua-beh 的人欲愛 guá-beh: 拍的 `-` 位置共詞間空白改做連字號; 音節數對袂齊就毋動。"""
    out = run_lua(
        _sentence_script(
            PHRASE_WORDLIST,
            r"""
            eq("join", data.apply_typed_hyphens("gua\u{0301} beh khi\u{0300}", "gua-beh khi"),
               "gua\u{0301}-beh khi\u{0300}")
            eq("light tone kept", data.apply_typed_hyphens("tn\u{0300}g--la\u{0302}i", "tng--lai"),
               "tn\u{0300}g--la\u{0302}i")
            eq("count mismatch", data.apply_typed_hyphens("gua\u{0301} beh", "gua-beh-khi"), "gua\u{0301} beh")
            eq("no hyphen typed", data.apply_typed_hyphens("gua\u{0301} beh", "gua beh"), "gua\u{0301} beh")
            print("OK")
            """,
        )
    )
    assert out == "OK"
