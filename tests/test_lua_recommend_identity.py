"""F03: recommendation badges follow word identity, never substrings.

LKK ★/◆ and the MOE-700 ◆ belong to a whole word: the candidate equals an
LKK key, or its reading equals the rule's `kip`. A candidate that merely
contains one recommended character (到受 ⊃ 到) or a Latin substring
(khuánn ⊃ hu) is not that word. The nudge only reorders candidates that
cover the same span (`_end`); a shorter span never passes a longer one.
"""

import shutil
import subprocess
import textwrap
from pathlib import Path

ROOT = Path(__file__).parent.parent
LUA_EXECUTABLE = shutil.which("lua") or shutil.which("lua5.4") or "lua"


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


HANLO_FIXTURE = """\
---
到:
  type: han
  kip: kàu
  hoabun: 到
受:
  type: han
  kip: siū
  hoabun: 受
教授:
  type: han
  kip: kàu-siū
  hoabun: 教授
ê:
  type: lo
  kip: e5
  hoabun: 的
guá:
  type: lo
  kip: gua2
  hoabun: 我
hu:
  type: lo
  kip: hu1
  hoabun: 撫摸
"""

MOE_FIXTURE = """\
---
words:
- 氣
- 汽油
"""


def _data_script(body: str, tmp_path: Path) -> str:
    (tmp_path / "hanlo_rules.yaml").write_text(HANLO_FIXTURE, encoding="utf-8")
    (tmp_path / "moe700.yaml").write_text(MOE_FIXTURE, encoding="utf-8")
    return textwrap.dedent(
        f"""
        package.path = "lua/?.lua;" .. package.path
        rime_api = {{
          get_user_data_dir = function() return "{tmp_path}" end,
          get_shared_data_dir = function() return "{tmp_path}" end,
        }}
        local data = require("phah_taibun_data")
        local function flags(han, lo) return tostring(han) .. "/" .. tostring(lo) end
        """
    ) + textwrap.dedent(body)


def test_lkk_han_badge_needs_the_whole_candidate_to_be_the_key(tmp_path):
    out = run_lua(
        _data_script(
            r"""
        print(flags(data.check_lkk_recommend("教授")))
        print(flags(data.check_lkk_recommend("到")))
        print(flags(data.check_lkk_recommend("到受")))
        print(flags(data.check_lkk_recommend("受到教授")))
        """,
            tmp_path,
        )
    )
    assert out.splitlines() == ["true/false", "true/false", "false/false", "false/false"]


def test_lkk_lo_badge_follows_key_or_reading_not_latin_substrings(tmp_path):
    out = run_lua(
        _data_script(
            r"""
        -- NFC key, text identity
        print(flags(data.check_lkk_recommend("ê")))
        -- romanized candidate in POJ spelling: identity is its reading
        print(flags(data.check_lkk_recommend("go\u{0301}a", "gua2")))
        -- a syllable containing the key `hu` is not the lo word
        print(flags(data.check_lkk_recommend("khuánn", "khuann3")))
        -- Han text is never ★ through a reading
        print(flags(data.check_lkk_recommend("我", "gua2")))
        """,
            tmp_path,
        )
    )
    assert out.splitlines() == ["false/true", "false/true", "false/false", "false/false"]


def test_moe700_badge_is_whole_word_identity(tmp_path):
    out = run_lua(
        _data_script(
            r"""
        print(tostring(data.check_moe700("氣")))
        print(tostring(data.check_moe700("汽油")))
        print(tostring(data.check_moe700("氣油")))
        print(tostring(data.check_moe700("汽油費")))
        """,
            tmp_path,
        )
    )
    assert out.splitlines() == ["true", "true", "false", "false"]


def _nudge_script(items_lua: str) -> str:
    return (
        textwrap.dedent(
            r"""
        package.path = "lua/?.lua;" .. package.path
        function Candidate(type, start, end_pos, text, comment)
          return { type = type, start = start, _end = end_pos, text = text, comment = comment, quality = 0 }
        end
        package.loaded["phah_taibun_data"] = {
          check_lkk_recommend = function(text) return text:find("伊", 1, true) ~= nil, false end,
          check_moe700 = function() return false end,
        }
        local yielded = {}
        function yield(cand) table.insert(yielded, cand) end
        local filter = require("phah_taibun_recommend")
        local env = { name_space = "", engine = { schema = { config = { get_bool = function() return true end } } } }
        filter.init(env)
        """
        )
        + textwrap.dedent(items_lua)
        + textwrap.dedent(
            r"""
        local pos = 0
        local input = { iter = function() return function() pos = pos + 1; return items[pos] end end }
        filter.func(input, env)
        for _, cand in ipairs(yielded) do print(cand.text) end
        """
        )
    )


def test_nudge_never_lets_a_shorter_span_pass_a_longer_one():
    """伊 covers 4 bytes, the two words before it cover 8: it stays behind."""
    script = _nudge_script(
        r"""
        local items = {
          Candidate("table", 0, 8, "甲乙", " [a1-b1]"),
          Candidate("table", 0, 8, "丙丁", " [c1-d1]"),
          Candidate("table", 0, 4, "伊", " [i1]"),
        }
        """
    )
    assert run_lua(script).splitlines() == ["甲乙", "丙丁", "伊"]


def test_nudge_still_reorders_within_the_same_span_after_a_longer_one():
    """The badge passes same-span rivals but stops at the longer span."""
    script = _nudge_script(
        r"""
        local items = {
          Candidate("table", 0, 8, "甲乙", " [a1-b1]"),
          Candidate("table", 0, 4, "衣", " [i1]"),
          Candidate("table", 0, 4, "乙", " [it1]"),
          Candidate("table", 0, 4, "伊", " [i1]"),
        }
        """
    )
    assert run_lua(script).splitlines() == ["甲乙", "伊", "衣", "乙"]
