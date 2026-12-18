"""Pre-1.0 audit fixes in the shared Lua data layer and its small filters.

F16  Return-path romanization follows the typed spelling system.
F17  extract_raw_code always yields a numbered reading.
F18  Candidates appear in the spelling system of the current mode.
F20  `;` / `?` modes read readings from the dictionary entry's code.
F23  The toneless filter does not drain the translation for nothing.
"""

import shutil
import subprocess
import textwrap
from pathlib import Path

ROOT = Path(__file__).parent.parent
LUA_EXECUTABLE = shutil.which("lua") or shutil.which("lua5.4") or "lua"

PREAMBLE = textwrap.dedent(
    r"""
    package.path = "lua/?.lua;" .. package.path
    local data = require("phah_taibun_data")
    local function eq(name, got, want)
      assert(got == want, name .. ": got " .. tostring(got) .. " (want " .. tostring(want) .. ")")
    end
    function Candidate(type, start, end_pos, text, comment)
      return { type = type, start = start, _end = end_pos, text = text, comment = comment, quality = 0 }
    end
    local yielded = {}
    function yield(cand) table.insert(yielded, cand) end
    """
)


def run_lua(body: str) -> list[str]:
    result = subprocess.run(
        [LUA_EXECUTABLE, "-"],
        input=PREAMBLE + textwrap.dedent(body),
        capture_output=True,
        text=True,
        cwd=ROOT,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    return result.stdout.strip().splitlines()


# ---------------------------------------------------------------- F16


def test_return_path_poj_input_gets_poj_orthography():
    """POJ koann2 is kóaⁿ and hou7 is hō͘ — not the typed letters with tone marks."""
    out = run_lua(
        r"""
        eq("koann2", data.format_input_romanization("koann2", true), "ko\u{0301}a\u{207F}")
        eq("hou7", data.format_input_romanization("hou7", true), "ho\u{0304}\u{0358}")
        eq("chhit-thô", data.format_input_romanization("chhit4-tho5", true), "chhit-tho\u{0302}")
        print("OK")
        """
    )
    assert out == ["OK"]


def test_return_path_tl_input_gets_tl_orthography():
    """TL spelling of POJ goa2 is guá; chh/ch become tsh/ts."""
    out = run_lua(
        r"""
        eq("goa2", data.format_input_romanization("goa2", false), "gua\u{0301}")
        eq("chhit4", data.format_input_romanization("chhit4-ti7", false), "tshit-ti\u{0304}")
        print("OK")
        """
    )
    assert out == ["OK"]


def test_return_path_telex_initials_become_tl_initials():
    """Telex z / zh are ts / tsh."""
    out = run_lua(
        r"""
        eq("zit8", data.format_input_romanization("zit8", false), "tsi\u{030D}t")
        eq("zhia", data.format_input_romanization("zhia", false), "tshia")
        print("OK")
        """
    )
    assert out == ["OK"]


# ---------------------------------------------------------------- F17


def test_extract_raw_code_numbers_untoned_readings():
    """Tone 1/4 readings carry no digit in the display comment; the raw code needs one."""
    out = run_lua(
        r"""
        local function code(comment) return data.extract_raw_code({ comment = comment }) end
        eq("tl 作", code(" [tsoh]"), "tsoh4")
        eq("poj 作", code(" [choh]"), "tsoh4")
        eq("先生 tl", code(" [sin-senn]"), "sin1-senn1")
        eq("先生 poj", code(" [sin1-senn1]"), "sin1-senn1")
        eq("dual", code(" [TL:tsoh POJ:choh]"), "tsoh4")
        eq("toned keeps digit", code(" [tang7]"), "tang7")
        eq("diacritic", code(" [tāng]"), "tang7")
        print("OK")
        """
    )
    assert out == ["OK"]


# ---------------------------------------------------------------- F18


def test_tl_to_poj_handles_precomposed_ua_ue_oo():
    out = run_lua(
        r"""
        eq("tshuā", data.tl_to_poj("tshu\u{0101}"), "chho\u{0101}")
        eq("kuè", data.tl_to_poj("ku\u{00E8}"), "ko\u{00E8}")
        eq("tóo", data.tl_to_poj("t\u{00F3}o"), "t\u{00F3}\u{0358}")
        eq("Tóo", data.tl_to_poj("T\u{00F3}o"), "T\u{00F3}\u{0358}")
        print("OK")
        """
    )
    assert out == ["OK"]


def _filter_script(poj: bool, text: str, comment: str) -> str:
    return textwrap.dedent(
        f"""
        local filter = require("phah_taibun_filter")
        local env = {{ engine = {{ context = {{ get_option = function(_, name)
          return name == "poj_mode" and {str(poj).lower()} or false end }} }} }}
        local items = {{ Candidate("table", 0, 12, "{text}", " [{comment}]") }}
        local pos = 0
        filter.func({{ iter = function() return function() pos = pos + 1; return items[pos] end end }}, env)
        for _, c in ipairs(yielded) do print(c.text .. "|" .. c.comment) end
        """
    )


def test_mixed_entry_written_in_poj_shows_tl_in_tl_mode():
    """四界chhit-thô is a POJ-only dictionary spelling; TL mode shows tshit-thô."""
    out = run_lua(_filter_script(False, "四界chhit-tho\u0302", "si3 kue3 tshit4 tho5"))
    assert out[0].split("|")[0] == "四界tshit-tho\u0302", out


def test_mixed_entry_written_in_tl_shows_poj_in_poj_mode():
    """無偌tsē is TL; POJ mode shows 無偌chē."""
    out = run_lua(_filter_script(True, "無偌tse\u0304", "bo5 gua7 tse7"))
    assert out[0].split("|")[0] == "無偌che\u0304", out


def test_mixed_entry_already_in_mode_keeps_its_precomposed_text():
    """á無 (NFC á) in TL mode is already right: the committed text must stay NFC, not turn into a+U+0301."""
    out = run_lua(_filter_script(False, "\u00e1\u7121", "a2 bo5"))
    assert out[0].split("|")[0] == "\u00e1\u7121", out


def test_mixed_entry_with_unalignable_latin_is_left_alone():
    """Latin run whose syllable count does not fit the reading is not guessed at."""
    out = run_lua(_filter_script(False, "好chhit-tsha\u030dp", "ho2 tshit4"))
    assert out[0].split("|")[0] == "好chhit-tsha\u030dp", out


def _roman_mode_script(poj: bool, items: str) -> str:
    return textwrap.dedent(
        f"""
        local filter = require("phah_taibun_roman_mode")
        local env = {{ engine = {{ context = {{ get_option = function(_, name)
          return name == "poj_mode" and {str(poj).lower()} or false end }} }} }}
        local items = {{ {items} }}
        local pos = 0
        filter.func({{ iter = function() return function() pos = pos + 1; return items[pos] end end }}, env)
        for _, c in ipairs(yielded) do print(c.text) end
        """
    )


CAPITALISED = r"""
  Candidate("table", 0, 11, "Tshit-niu\u{0302}-ma\u{0301}", " [tshit4 niu5 ma2]"),
  Candidate("table", 0, 11, "Chhit-niu\u{0302}-ma\u{0301}", " [tshit4 niu5 ma2]"),
"""


def test_capitalised_romanization_is_filtered_by_mode_in_tl():
    out = run_lua(_roman_mode_script(False, CAPITALISED))
    assert out == ["Tshit-niu\u0302-ma\u0301"]


def test_capitalised_romanization_is_filtered_by_mode_in_poj():
    out = run_lua(_roman_mode_script(True, CAPITALISED))
    assert out == ["Chhit-niu\u0302-ma\u0301"]


# ---------------------------------------------------------------- F20


def _mem_script(entries: str, call: str) -> str:
    return textwrap.dedent(
        f"""
        function Memory(engine, schema)
          local entries = {{ {entries} }}
          local i = 0
          return {{
            dict_lookup = function() return true end,
            iter_dict = function() return function() i = i + 1; return entries[i] end end,
            decode = function(_, code) return code end,
          }}
        end
        """
    ) + textwrap.dedent(call)


def test_phrase_mode_reads_readings_from_the_entry_code():
    """Static dictionary entries have an empty custom_code; the reading is in `code`."""
    out = run_lua(
        _mem_script(
            r"""
            { text = "食", custom_code = "", code = { "tsiah8" } },
            { text = "食堂", custom_code = "", code = { "sit8", "tng5" } },
            { text = "隻", custom_code = "", code = { "tsiah4" } },
            """,
            r"""
            local phrase = require("phah_taibun_phrase")
            local env = { engine = { schema = {} } }
            phrase.init(env)
            phrase.func(";tsiah", { start = 0, _end = 6 }, env)
            for _, c in ipairs(yielded) do print(c.text .. "|" .. c.comment) end
            """,
        )
    )
    assert out == ["食| [tsiah8]", "隻| [tsiah4]"]


def test_wildcard_counts_only_single_syllable_entries():
    out = run_lua(
        _mem_script(
            r"""
            { text = "灣", custom_code = "", code = { "uan1" } },
            { text = "台灣", custom_code = "", code = { "tai5", "uan5" } },
            """,
            r"""
            local wildcard = require("phah_taibun_wildcard")
            local env = { engine = { schema = {} } }
            wildcard.init(env)
            wildcard.func("?uan", { start = 0, _end = 4 }, env)
            print(yielded[1].comment)
            """,
        )
    )
    assert out[0].startswith("1 個字"), out


# ---------------------------------------------------------------- F23


def _toneless_script(ctx_input: str, total: int, covered_at: int, take: int, start: int = 0) -> str:
    """Run the filter as librime does: consumer stops after `take` candidates."""
    return textwrap.dedent(
        f"""
        local filter = require("phah_taibun_toneless")
        local pulled = 0
        local function candidate(n)
          local covered = n == {covered_at}
          local c = Candidate("table", {start}, #"{ctx_input}", covered and "林" or ("字" .. n),
            covered and " [lim5]" or " [x1-y1]")
          c.preedit = covered and ("{ctx_input}"):sub({start} + 1) or "{ctx_input}x"
          return c
        end
        local input = {{ iter = function()
          return function()
            if pulled >= {total} then return nil end
            pulled = pulled + 1
            return candidate(pulled)
          end
        end }}
        local env = {{ engine = {{ context = {{ input = "{ctx_input}" }} }} }}
        local got = {{}}
        local co = coroutine.wrap(function() filter.func(input, env) end)
        function yield(c) coroutine.yield(c) end
        for _ = 1, {take} do
          local c = co()
          if not c then break end
          got[#got + 1] = c.text
        end
        print(table.concat(got, ","))
        print("pulled=" .. pulled)
        """
    )


def test_toneless_does_not_drain_input_that_ends_in_a_tone_digit_or_hyphen():
    """No candidate can be a full-coverage toneless span when the input ends in a digit."""
    out = run_lua(_toneless_script("tai5", 5000, covered_at=2, take=3))
    assert out[1] == "pulled=3", out


def test_toneless_scans_a_bounded_prefix_of_a_pure_letter_input():
    out = run_lua(_toneless_script("lim", 5000, covered_at=2, take=3))
    assert out[0].split(",")[0] == "林", out
    pulled = int(out[1].split("=")[1])
    assert pulled <= 128, out


def test_toneless_still_promotes_a_tail_syllable_after_a_toned_one():
    """tai5lim: the tail `lim` is still the syllable being typed."""
    out = run_lua(_toneless_script("tai5lim", 50, covered_at=2, take=3, start=4))
    assert out[0].split(",")[0] == "林", out
