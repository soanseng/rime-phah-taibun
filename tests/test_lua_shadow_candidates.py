# ruff: noqa: RUF001
"""F07: filters that only re-label a genuine dictionary candidate must wrap it
in a ShadowCandidate.

librime's user-dictionary learning (`Memory::OnCommit`) and Tab / Shift+Tab
syllable navigation both unwrap the selected candidate with
`GetGenuineCandidate` and need the engine's own Phrase. A fresh
`Candidate()` (SimpleCandidate) is not one, so a pick through the filter chain
was never learned and Tab jumped over the whole composition. Synthetic
candidates (the LKK lo form, light-tone variants) have no genuine original and
stay plain `Candidate()`.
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
    GENUINE = { marker = "phrase" }
    candidate_calls = 0
    function Candidate(type, start, end_pos, text, comment)
      candidate_calls = candidate_calls + 1
      return { type = type, start = start, _end = end_pos, text = text, comment = comment, quality = 0 }
    end
    function ShadowCandidate(genuine, type, text, comment)
      return { type = type, start = genuine.start, _end = genuine._end, text = text,
               comment = comment, quality = 0, genuine = genuine }
    end
    local function genuine_cand(type, text, comment)
      return { type = type, start = 0, _end = 6, text = text, comment = comment, quality = 0,
               genuine = GENUINE, get_genuine = function(self) return self.genuine end }
    end
    local yielded = {}
    function yield(cand) table.insert(yielded, cand) end
    local function run(filter, env, items)
      local pos = 0
      local input = { iter = function()
        return function() pos = pos + 1; return items[pos] end
      end }
      filter.func(input, env)
    end
    local function report()
      for _, c in ipairs(yielded) do
        print(c.text .. "|" .. (c.comment or "") .. "|" .. tostring(c.genuine == GENUINE))
      end
      print("candidate_calls=" .. candidate_calls)
    end
    local function ctx(options)
      return { engine = { context = { get_option = function(_, name) return options[name] or false end } } }
    end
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


def test_filter_relabelled_hanlo_candidate_is_a_shadow_of_the_genuine_one():
    out = run_lua(
        r"""
        local filter = require("phah_taibun_filter")
        run(filter, ctx({}), { genuine_cand("table", "食", " [tsiah8]") })
        report()
        """
    )
    assert out[0].endswith("|true"), out
    assert out[-1] == "candidate_calls=0"


def test_filter_full_romanization_candidate_is_a_shadow_of_the_genuine_one():
    out = run_lua(
        r"""
        local filter = require("phah_taibun_filter")
        run(filter, ctx({ full_romanization = true }), { genuine_cand("table", "食", " [tsiah8]") })
        report()
        """
    )
    assert out[0].endswith("|true"), out
    assert out[-1] == "candidate_calls=0"


def test_lookup_dual_annotation_is_a_shadow_of_the_genuine_candidate():
    out = run_lua(
        r"""
        local filter = require("phah_taibun_lookup")
        run(filter, {}, { genuine_cand("table", "食", " [tsiah8]") })
        report()
        """
    )
    assert out[0].startswith("食| [TL:"), out
    assert out[0].endswith("|true"), out
    assert out[-1] == "candidate_calls=0"


def test_recommend_badge_is_a_shadow_of_the_genuine_candidate():
    out = run_lua(
        r"""
        package.loaded["phah_taibun_data"] = {
          check_lkk_recommend = function(text) return text == "伊", false end,
          check_moe700 = function() return false end,
        }
        local filter = require("phah_taibun_recommend")
        local env = { name_space = "", engine = { schema = { config = { get_bool = function() return true end } } } }
        filter.init(env)
        run(filter, env, { genuine_cand("table", "伊", " [i1]") })
        report()
        """
    )
    assert out[0] == "伊| ◆ [i1]|true", out
    assert out[-1] == "candidate_calls=0"


def test_homograph_hint_is_a_shadow_of_the_genuine_candidate():
    out = run_lua(
        r"""
        package.loaded["phah_taibun_data"] = {
          get_homograph_hints = function()
            return { ["作"] = {
              { code = "tsoh4", tag = "白", ex = "種作" },
              { code = "tsok4", tag = "", ex = "作用" },
            } }
          end,
          extract_raw_code = function() return "tsoh4" end,
          format_romanization = function(s) return s end,
        }
        local filter = require("phah_taibun_homograph")
        local env = { engine = { context = { get_option = function() return false end } } }
        filter.init(env)
        run(filter, env, { genuine_cand("table", "作", " [tsoh]") })
        report()
        """
    )
    assert out[0].startswith("作| [tsoh] 白·種作｜另 tsok4·作用"), out
    assert out[0].endswith("|true"), out
    assert out[-1] == "candidate_calls=0"


def test_reverse_format_reading_is_a_shadow_of_the_genuine_candidate():
    out = run_lua(
        r"""
        package.loaded["phah_taibun_data"] = {
          tl_to_poj = function(s) return s end,
          format_romanization = function(s) return (s:gsub("2", "!")) end,
          poj_fix_diacritics = function(s) return s end,
        }
        local filter = require("phah_taibun_reverse_format")
        local env = { engine = { context = {
          input = "~ji",
          get_option = function() return false end,
        } } }
        run(filter, env, { genuine_cand("table", "字", "li2") })
        report()
        """
    )
    assert out[0] == "字|li!|true", out
    assert out[-1] == "candidate_calls=0"


def test_lkk_lo_form_is_a_synthetic_candidate_not_a_shadow():
    out = run_lua(
        r"""
        package.loaded["phah_taibun_data"] = {
          get_hanlo_type = function(word) return word == "ê" and "lo" or nil end,
          format_romanization = function(roman) return roman == "e5" and "ê" or roman end,
        }
        local filter = require("phah_taibun_filter")
        run(filter, ctx({}), { genuine_cand("table", "的", " [e5]") })
        report()
        """
    )
    assert out[0] == "ê| [ê]|false", out
    assert out[1].startswith("的|"), out
