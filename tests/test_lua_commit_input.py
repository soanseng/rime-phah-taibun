# ruff: noqa: RUF001
"""Behavior tests for the commit / input processors, driven through stub contexts.

Each test runs plain Lua against the real lua/ modules (phah_taibun_data, learn,
input, commit); only the Rime context/engine is a stub.  `procs()` builds one
engine + the two processors' envs that share one context.
"""

import shutil
import subprocess
import textwrap
import unicodedata
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
LUA_EXECUTABLE = shutil.which("lua") or shutil.which("lua5.4") or "lua"

PRELUDE = textwrap.dedent(
    r"""
    package.path = "lua/?.lua;" .. package.path
    rime_api = {
      get_user_data_dir = function() return "__TMP__" end,
      get_shared_data_dir = function() return "schema" end,
    }
    function Candidate(typ, start, end_pos, text, comment)
      return { type = typ, start = start, _end = end_pos, text = text, comment = comment, quality = 0 }
    end

    local function C(text, s, e, comment, typ)
      return { type = typ or "table", text = text, start = s, _end = e, comment = comment or "" }
    end
    _G.C = C

    function key(repr, code)
      return { keycode = code or 0, release = function() return false end, repr = function() return repr end }
    end

    -- opts: input, options{}, bools{} (schema config booleans)
    function procs(opts)
      local seg = { selected_index = 0, has_tag = function(self, t) return (opts.tags or {})[t] end }
      local ctx = { input = opts.input or "", options = opts.options or {}, cands = {}, composing = true,
                    commit_text = "", confirms = 0, popped = 0 }
      function ctx:is_composing() return self.composing end
      function ctx:has_menu() return self.composing and #self.cands > 0 end
      function ctx:get_option(n) return self.options[n] or false end
      function ctx:set_option(n, v) self.options[n] = v end
      function ctx:get_selected_candidate() return self.cands[seg.selected_index + 1] end
      function ctx:get_script_text() return self.script or self.input end
      function ctx:get_commit_text() return self.commit_text end
      function ctx:confirm_current_selection()
        self.confirms = self.confirms + 1
        if self.on_confirm then self.on_confirm(self) end
      end
      function ctx:clear() self.composing = false; self.input = "" end
      function ctx:push_input(s) self.input = self.input .. s; self.composing = true end
      function ctx:pop_input(n) self.popped = n; self.input = self.input:sub(1, #self.input - n) end
      ctx.composition = { empty = function() return false end, back = function() return seg end }
      local committed, sent = {}, {}
      local engine = {
        context = ctx,
        schema = { config = {
          get_int = function(_, k) return 8 end,
          get_string = function(_, k)
            local b = (opts.bools or {})[k]
            if b ~= nil then return tostring(b) end
            return "qwdfzxvy"
          end,
          get_bool = function(_, k) return nil end,
        } },
        commit_text = function(_, t) committed[#committed + 1] = t end,
        process_key = function(_, k) sent[#sent + 1] = k:repr() end,
      }
      KeyEvent = function(repr) return { repr = function() return repr end, keycode = 0 } end
      local input_mod = require("phah_taibun_input")
      local commit_mod = require("phah_taibun_commit")
      local ienv, cenv = { engine = engine }, { engine = engine }
      input_mod.init(ienv)
      commit_mod.init(cenv)
      return { ctx = ctx, seg = seg, committed = committed, sent = sent, input = input_mod,
               commit = commit_mod, ienv = ienv, cenv = cenv, state = ienv.state }
    end
    function show(e) print(table.concat(e.committed, "|")) end
    """
)


def nfd(text: str) -> str:
    return unicodedata.normalize("NFD", text)


def run_lua(script: str, tmp_path: Path) -> str:
    source = PRELUDE.replace("__TMP__", str(tmp_path)) + textwrap.dedent(script)
    result = subprocess.run([LUA_EXECUTABLE, "-"], input=source, capture_output=True, text=True, cwd=ROOT, check=False)
    assert result.returncode == 0, result.stderr
    return unicodedata.normalize("NFD", result.stdout)


# ---------------------------------------------------------------- F02


def test_full_roman_space_on_partial_candidate_keeps_the_rest_composing(tmp_path):
    out = run_lua(
        r"""
        local e = procs{ input = "tsiah8png7", options = { full_romanization = true } }
        e.ctx.cands = { C("食", 0, 6, " [tsiah8]") }
        local r = e.commit.func(key("space", 0x20), e.cenv)
        print(r, #e.committed, e.ctx.confirms, e.ctx.composing)
        -- second word completes the sentence: buffered reading is prepended
        e.ctx.cands = { C("飯", 6, 10, " [png7]") }
        e.ctx.commit_text, e.ctx.script = "食飯", "食 png7"
        e.commit.func(key("space", 0x20), e.cenv)
        show(e)
        """,
        tmp_path,
    )
    assert out.splitlines() == ["1\t0\t1\ttrue", nfd("Tsia̍h pn̄g")]


def test_han_lo_backslash_on_partial_candidate_marks_it_and_keeps_the_rest(tmp_path):
    out = run_lua(
        r"""
        local e = procs{ input = "tsiah8png7" }
        e.ctx.cands = { C("食", 0, 6, " [tsiah8]") }
        local r = e.commit.func(key("backslash", 0x5c), e.cenv)
        print(r, #e.committed, e.ctx.confirms, e.ctx.composing)
        e.ctx.cands = { C("飯", 6, 10, " [png7]") }
        e.ctx.commit_text = "食飯"
        e.commit.func(key("space", 0x20), e.cenv)
        show(e)
        """,
        tmp_path,
    )
    assert out.splitlines() == ["1\t0\t1\ttrue", nfd("tsia̍h 飯")]


def test_full_roman_backslash_on_partial_candidate_keeps_the_rest(tmp_path):
    out = run_lua(
        r"""
        local e = procs{ input = "tsiah8png7", options = { full_romanization = true } }
        e.ctx.cands = { C("食", 0, 6, " [tsiah8]") }
        local r = e.commit.func(key("backslash", 0x5c), e.cenv)
        print(r, #e.committed, e.ctx.confirms, e.ctx.composing)
        e.ctx.cands = { C("飯", 6, 10, " [png7]") }
        e.ctx.commit_text, e.ctx.script = "食飯", "食 png7"
        e.commit.func(key("space", 0x20), e.cenv)
        show(e)
        """,
        tmp_path,
    )
    assert out.splitlines() == ["1\t0\t1\ttrue", nfd("食 pn̄g")]


# ---------------------------------------------------------------- F04


def test_full_roman_long_sentence_punctuation_commits_romanization(tmp_path):
    out = run_lua(
        r"""
        local e = procs{ input = "guabehkhitaipaktshittho", options = { full_romanization = true } }
        e.ctx.cands = { C("我欲去台北𨑨迌", 0, 23, "", "sentence") }
        e.ctx.script = "gua beh khi tai pak tshit tho"
        e.ctx.commit_text = "我欲去台北𨑨迌"
        local r = e.commit.func(key("comma", 0x2c), e.cenv)
        print(r)
        show(e)
        """,
        tmp_path,
    )
    result, committed = out.splitlines()
    assert result == "1"
    assert committed.endswith(",") or committed.endswith("|,")
    assert not any("\u4e00" <= ch <= "\u9fff" or ch >= "\U00020000" for ch in committed), committed


# ---------------------------------------------------------------- F12


def test_full_roman_backspace_then_reselect_does_not_duplicate_the_word(tmp_path):
    out = run_lua(
        r"""
        local e = procs{ input = "guabeh", options = { full_romanization = true } }
        local function pick()
          e.seg.selected_index = 0
          e.ctx.cands = { C("x", 0, 3, " [x]"), C("我", 0, 3, " [gua2]") }
          e.input.func(key("w", 0x77), e.ienv)
        end
        pick()
        pick()  -- BackSpace reverted the first pick; the word is picked again
        e.seg.selected_index = 0
        e.ctx.cands = { C("欲", 3, 6, " [beh4]") }
        e.ctx.commit_text, e.ctx.script = "我欲", "我beh"
        e.commit.func(key("space", 0x20), e.cenv)
        show(e)
        """,
        tmp_path,
    )
    assert out.strip() == nfd("Guá beh")


def test_full_roman_backspace_without_reselect_drops_the_reverted_word(tmp_path):
    out = run_lua(
        r"""
        local e = procs{ input = "guabeh", options = { full_romanization = true } }
        e.ctx.cands = { C("x", 0, 3, " [x]"), C("我", 0, 3, " [gua2]") }
        e.input.func(key("w", 0x77), e.ienv)
        -- BackSpace reverted the pick: the whole input is composing again
        e.seg.selected_index = 0
        e.ctx.cands = { C("我欲", 0, 6, " [gua2 beh4]") }
        e.ctx.commit_text, e.ctx.script = "我欲", "gua beh"
        e.commit.func(key("space", 0x20), e.cenv)
        show(e)
        """,
        tmp_path,
    )
    assert out.strip() == nfd("Guá beh")  # 我、欲 是兩个詞, 詞間空白


def test_manual_mix_backspace_then_mark_again_keeps_every_word(tmp_path):
    out = run_lua(
        r"""
        local e = procs{ input = "guabeh", options = { hanlo_manual = true } }
        local function mark()
          e.seg.selected_index = 0
          e.ctx.cands = { C("我", 0, 3, " [gua2]") }
          e.input.func(key("backslash", 0x5c), e.ienv)
        end
        mark()
        mark()  -- BackSpace reverted the mark; marked again
        e.seg.selected_index = 0
        e.ctx.cands = { C("欲", 3, 6, " [beh4]") }
        e.ctx.commit_text = "我欲"
        e.commit.func(key("space", 0x20), e.cenv)
        show(e)
        """,
        tmp_path,
    )
    assert out.strip() == nfd("guá 欲")


# ---------------------------------------------------------------- F08


def test_select_key_pick_is_observed_by_the_learner(tmp_path):
    run_lua(
        r"""
        local e = procs{ input = "tsiah8" }
        e.ctx.cands = { C("x", 0, 6, " [x]"), C("炸", 0, 6, " [tsiah8]") }
        e.input.func(key("w", 0x77), e.ienv)
        """,
        tmp_path,
    )
    store = (tmp_path / "phah_taibun_learning.tsv").read_text(encoding="utf-8")
    assert "炸" in store and "tsiah8" in store


def test_partial_punctuation_commit_observes_each_segment_once(tmp_path):
    out = run_lua(
        r"""
        local seen = 0
        package.loaded["phah_taibun_learn"] = { observe = function() seen = seen + 1 end, init = function() end }
        local e = procs{ input = "tsiah8png7" }
        local step = 0
        e.ctx.on_confirm = function(ctx)
          step = step + 1
          if step == 1 then ctx.cands = { C("飯", 6, 10, " [png7]") } else ctx:clear() end
        end
        e.ctx.cands = { C("食", 0, 6, " [tsiah8]") }
        e.commit.func(key("comma", 0x2c), e.cenv)
        print(seen)
        """,
        tmp_path,
    )
    assert out.strip() == "2"


# ---------------------------------------------------------------- F10 / F11


def test_origin_candidate_uses_spaced_script_text_for_unseparated_input(tmp_path):
    out = run_lua(
        r"""
        package.loaded["phah_taibun_data"] = {
          format_input_romanization = function(inp, poj) return "<" .. inp .. ">" end,
        }
        local origin = require("phah_taibun_origin")
        local ctx = {
          input = "tsiah8png7",
          get_script_text = function() return "tsiah8 png7" end,
          get_option = function() return false end,
        }
        local env = { engine = { context = ctx, schema = { config = { get_bool = function() return nil end } } },
                      name_space = "*phah_taibun_origin" }
        origin.init(env)
        local out = {}
        yield = function(c) out[#out + 1] = c.text end
        local done = false
        local source = { iter = function()
          return function()
            if done then return nil end
            done = true
            return Candidate("table", 0, 10, "X", " [e5]")
          end
        end }
        origin.func(source, env)
        print(out[#out])
        """,
        tmp_path,
    )
    assert out.strip() == "<tsiah8 png7>"


@pytest.mark.parametrize(
    ("typed", "script", "left"),
    [
        ("tai5-uan5", "tai5-uan5", "tai5-"),
        ("khi3--lai5", "khi3--lai5", "khi3--"),
        ("tsiah8png7", "tsiah8 png7", "tsiah8"),
    ],
)
def test_ctrl_backspace_deletes_only_the_last_syllable(tmp_path, typed, script, left):
    out = run_lua(
        rf"""
        local e = procs{{ input = "{typed}" }}
        e.ctx.script = "{script}"
        e.ctx.cands = {{ C("x", 0, {len(typed)}, " [x]") }}
        local r = e.input.func(key("Control+BackSpace", 0xff08), e.ienv)
        print(r, e.ctx.input)
        """,
        tmp_path,
    )
    assert out.strip() == f"1\t{left}"


# ---------------------------------------------------------------- F13


def test_empty_input_with_prediction_menu_counts_as_idle_for_homophone_key(tmp_path):
    out = run_lua(
        r"""
        local e = procs{ input = "", tags = { prediction = true } }
        e.ctx.cands = { C("預測", 0, 0, "", "prediction") }
        e.state.last_text, e.state.last_code = "重", "tang7"
        local r = e.commit.func(key("apostrophe", 0x27), e.cenv)
        print(r, e.ctx.input, #e.committed)
        """,
        tmp_path,
    )
    assert out.strip() == "1\ttang7\t0"


def test_empty_input_with_prediction_menu_does_not_commit_the_prediction_on_quote(tmp_path):
    out = run_lua(
        r"""
        local e = procs{ input = "", tags = { prediction = true } }
        e.ctx.commit_text = "預測"
        e.ctx.cands = { C("預測", 0, 0, "", "prediction") }
        e.commit.func(key("quotedbl", 0x22), e.cenv)
        show(e)
        """,
        tmp_path,
    )
    assert out.strip() == "“"


def test_shift_letter_during_prediction_menu_starts_a_capitalised_sentence(tmp_path):
    out = run_lua(
        r"""
        local e = procs{ input = "", tags = { prediction = true } }
        e.ctx.cands = { C("預測", 0, 0, "", "prediction") }
        e.state.capitalize_next = false
        e.input.func(key("Shift+A", 0x41), e.ienv)
        print(e.state.capitalize_next, e.ctx.input)
        """,
        tmp_path,
    )
    assert out.strip() == "true\ta"


# ---------------------------------------------------------------- F15


def test_question_mark_after_multi_syllable_word_commits_it_with_punctuation(tmp_path):
    out = run_lua(
        r"""
        local e = procs{ input = "liho" }
        e.ctx.script = "li ho"
        e.ctx.cands = { C("你好", 0, 4, " [li2 ho2]") }
        e.ctx.on_confirm = function(ctx) ctx:clear() end
        local r = e.input.func(key("question", 0x3f), e.ienv)
        print(r, e.ctx.confirms, table.concat(e.sent, ","))
        """,
        tmp_path,
    )
    assert out.strip() == "1\t1\tquestion"


def test_question_mark_after_single_syllable_stays_a_wildcard(tmp_path):
    out = run_lua(
        r"""
        local e = procs{ input = "si" }
        e.ctx.script = "si"
        e.ctx.cands = { C("是", 0, 2, " [si7]") }
        print(e.input.func(key("question", 0x3f), e.ienv))
        """,
        tmp_path,
    )
    assert out.strip() == "2"


def test_full_roman_space_on_bare_question_mark_commits_half_width(tmp_path):
    out = run_lua(
        r"""
        local e = procs{ input = "?", options = { full_romanization = true } }
        e.ctx.cands = { C("？", 0, 1, "", "punct") }
        e.commit.func(key("space", 0x20), e.cenv)
        show(e)
        """,
        tmp_path,
    )
    assert out.strip() == "?"


# ---------------------------------------------------------------- F16


def test_han_lo_return_and_origin_do_not_capitalise(tmp_path):
    out = run_lua(
        r"""
        local e = procs{ input = "tsiah8" }
        e.state.capitalize_next = true
        e.ctx.cands = { C("食", 0, 6, " [tsiah8]") }
        e.commit.func(key("Return", 0xff0d), e.cenv)
        local f = procs{ input = "tsiah8", options = { full_romanization = true } }
        f.state.capitalize_next = true
        f.ctx.cands = { C("食", 0, 6, " [tsiah8]") }
        f.commit.func(key("Return", 0xff0d), f.cenv)
        local g = procs{ input = "tsiah8" }
        g.state.capitalize_next = true
        g.ctx.cands = { C("tsiah", 0, 6, "〔羅馬字原文〕", "origin") }
        g.commit.func(key("space", 0x20), g.cenv)
        print(e.committed[1], f.committed[1], g.committed[1])
        """,
        tmp_path,
    )
    assert out.strip() == nfd("tsia̍h\tTsia̍h\ttsiah")


def test_manual_mix_punctuation_uses_the_punctuators_full_width_marks(tmp_path):
    out = run_lua(
        r"""
        local e = procs{ input = "guabeh", options = { hanlo_manual = true } }
        e.seg.selected_index = 0
        e.ctx.cands = { C("我", 0, 3, " [gua2]") }
        e.input.func(key("backslash", 0x5c), e.ienv)
        e.ctx.cands = { C("欲", 3, 6, " [beh4]") }
        e.ctx.commit_text = "我欲"
        e.commit.func(key("comma", 0x2c), e.cenv)
        print(table.concat(e.committed, "|"), table.concat(e.sent, ","))
        """,
        tmp_path,
    )
    assert out.strip() == nfd("guá 欲\tcomma")


# ---------------------------------------------------------------- F19 / F24


@pytest.mark.parametrize(
    ("typed", "digit_keys", "ch", "picks"),
    [
        ("vvjit", False, "w", True),  # date menu: select keys pick
        ("vvh", False, "w", True),
        ("`25", False, "w", True),  # leaf symbol menu
        ("`e1", False, "w", True),  # leaf emoji menu
        ("`25", True, "3", True),  # Telex: digits are the select keys
        ("`e1", True, "2", True),
        ("`2", True, "3", False),  # half-typed category code: digits keep typing
        ("`", True, "3", False),
        # ? wildcard and ; lookup queries spell TL/POJ letters only, so select keys pick
        ("?iah", False, "w", True),
        ("si?", False, "q", True),
        (";tsiah", False, "w", True),
        ("?iah", True, "2", True),
        (";tsiah", True, "2", True),
        # ~ zhuyin reverse lookup types every letter and digit: keep typing
        ("~su", False, "w", False),
        ("~su", True, "2", False),
    ],
)
def test_select_keys_pick_in_menus_and_queries(tmp_path, typed, digit_keys, ch, picks):
    keys = "12345678" if digit_keys else "qwdfzxvy"
    out = run_lua(
        rf"""
        local e = procs{{ input = "{typed}" }}
        e.ienv.select_map = {{}}
        local keys = "{keys}"
        for i = 1, #keys do e.ienv.select_map[keys:sub(i, i)] = i - 1 end
        e.ienv.digit_after_tone = not {str(digit_keys).lower()}
        e.ctx.cands = {{ C("a", 0, 5, "", "symbol"), C("b", 0, 5, "", "symbol"), C("c", 0, 5, "", "symbol"),
                         C("d", 0, 5, "", "symbol") }}
        local r = e.input.func(key("{ch}", string.byte("{ch}")), e.ienv)
        print(r, e.ctx.confirms)
        """,
        tmp_path,
    )
    assert out.strip() == ("1\t1" if picks else "2\t0")


def test_symbol_directory_line_pushes_its_code_instead_of_committing(tmp_path):
    out = run_lua(
        r"""
        local e = procs{ input = "`" }
        e.ctx.cands = { C("[01]一般  [02]括號  [03]引號  [04]豎標  [05]數學", 0, 1, "分類", "symbol_hint") }
        local r = e.commit.func(key("space", 0x20), e.cenv)
        local keyed = procs{ input = "`" }
        local line = "[06]單位  [07]貨幣  [08]分數  [09]上標  [10]下標"
        keyed.ctx.cands = { C("x", 0, 1, "", "symbol"), C(line, 0, 1, "分類", "symbol_hint") }
        keyed.input.func(key("w", 0x77), keyed.ienv)
        print(r, e.ctx.input, #e.committed, keyed.ctx.input, keyed.ctx.confirms)
        """,
        tmp_path,
    )
    assert out.strip() == "1\t`01\t0\t`06\t0"


def test_wildcard_syllable_picked_by_select_key_opens_its_characters(tmp_path):
    """?iah + w picks the 2nd syllable (piah) and lists its characters, like Space does."""
    out = run_lua(
        r"""
        local e = procs{ input = "?iah" }
        e.ienv.select_map = { q = 0, w = 1 }
        e.ctx.cands = { C("iah", 0, 4, "20 個字", "wildcard"), C("piah", 0, 4, "6 個字", "wildcard") }
        local r = e.input.func(key("w", 0x77), e.ienv)
        print(r, e.ctx.input, #e.committed)
        """,
        tmp_path,
    )
    assert out.strip() == "1\tpiah\t0"


def test_emoji_directory_line_pushes_its_code_instead_of_committing(tmp_path):
    out = run_lua(
        r"""
        local e = procs{ input = "`e" }
        e.ctx.cands = { C("e3 動物與自然 (170)", 0, 2, "Emoji", "emoji_hint") }
        local r = e.commit.func(key("space", 0x20), e.cenv)
        print(r, e.ctx.input, #e.committed)
        """,
        tmp_path,
    )
    assert out.strip() == "1\t`e3\t0"


def test_digit_after_hyphen_selects_instead_of_typing(tmp_path):
    out = run_lua(
        r"""
        local e = procs{ input = "khi3-" }
        e.ienv.digit_after_tone = true
        e.ienv.select_map = {}
        e.ctx.cands = { C("a", 0, 5, " [a]"), C("氣", 0, 4, " [khi3]") }
        print(e.input.func(key("2", 0x32), e.ienv), e.ctx.confirms)
        """,
        tmp_path,
    )
    assert out.strip() == "1\t1"


# ---------------------------------------------------------------- F21


def test_return_commits_romanization_unless_the_schema_opts_out(tmp_path):
    out = run_lua(
        r"""
        local e = procs{ input = "tsiah8" }
        print(e.commit.func(key("Return", 0xff0d), e.cenv), e.committed[1])
        local f = procs{ input = "tsiah8", bools = { ["phah_taibun_commit/return_roman"] = false } }
        print(f.commit.func(key("Return", 0xff0d), f.cenv), #f.committed)
        """,
        tmp_path,
    )
    assert out.splitlines() == [nfd("1\ttsia̍h"), "2\t0"]


# ---------------------------------------------------------------- F09


def test_emoji_slot_leaves_supplementary_plane_han_characters_in_place(tmp_path):
    out = run_lua(
        r"""
        local slot = require("phah_taibun_emoji_slot")
        local config = { get_int = function() return 3 end }
        local env = { engine = { context = { input = "gau5" }, schema = { config = config } },
                      name_space = "*phah_taibun_emoji_slot" }
        slot.init(env)
        local list = { C("𠢕"), C("gâu"), C("🙂"), C("賢"), C("贒"), C("𣁳") }
        local i = 0
        local out = {}
        yield = function(c) out[#out + 1] = c.text end
        slot.func({ iter = function() return function() i = i + 1; return list[i] end end }, env)
        print(table.concat(out, ","))
        """,
        tmp_path,
    )
    assert out.strip() == nfd("𠢕,gâu,賢,🙂,贒,𣁳")


def test_emoji_menu_directory_lines_are_typed_as_hints_leaf_emoji_are_not(tmp_path):
    out = run_lua(
        r"""
        local menu = require("phah_taibun_emoji_menu")
        local types = {}
        yield = function(c) types[#types + 1] = c.type .. ":" .. c.text end
        menu.func("`e", { start = 0, _end = 2 }, {})
        local directory = types[1]
        types = {}
        menu.func("`e1", { start = 0, _end = 3 }, {})
        print(directory:match("^[%w_]+"), types[1]:match("^[%w_]+"))
        """,
        tmp_path,
    )
    assert out.strip() == "emoji_hint\temoji_menu"
