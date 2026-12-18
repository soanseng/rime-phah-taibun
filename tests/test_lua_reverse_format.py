"""F06: reverse_format only rewrites the reverse-lookup segment's readings.

Help lines (`vvh`), symbol labels and the date comment all carry digits;
they are not numbered readings and must reach the menu untouched.
"""

import shutil
import subprocess
import textwrap
from pathlib import Path

ROOT = Path(__file__).parent.parent
LUA_EXECUTABLE = shutil.which("lua") or shutil.which("lua5.4") or "lua"


def run_lua(script: str) -> list[str]:
    result = subprocess.run(
        [LUA_EXECUTABLE, "-"],
        input=script,
        capture_output=True,
        text=True,
        cwd=ROOT,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    return result.stdout.strip().splitlines()


def _script(tags: str, input_text: str, items: str) -> str:
    return (
        textwrap.dedent(
            f"""
        package.path = "lua/?.lua;" .. package.path
        package.loaded["phah_taibun_data"] = {{
          tl_to_poj = function(s) return s end,
          format_romanization = function(s) return (s:gsub("(%a+)2", "%1!")) end,
          poj_fix_diacritics = function(s) return s end,
        }}
        function Candidate(type, start, end_pos, text, comment)
          return {{ type = type, start = start, _end = end_pos, text = text,
                   comment = comment, quality = 0 }}
        end
        local yielded = {{}}
        function yield(cand) table.insert(yielded, cand) end
        local filter = require("phah_taibun_reverse_format")
        local segment = {{ has_tag = function(_, tag) return ({tags})[tag] == true end }}
        local env = {{ engine = {{ context = {{
          input = "{input_text}",
          composition = {{ empty = function() return false end, back = function() return segment end }},
          get_option = function() return false end,
        }} }} }}
        """
        )
        + textwrap.dedent(items)
        + textwrap.dedent(
            """
        local pos = 0
        local input = { iter = function()
          return function() pos = pos + 1; return items[pos] end
        end }
        filter.func(input, env)
        for _, cand in ipairs(yielded) do print(cand.text .. "|<" .. cand.comment .. ">") end
        """
        )
    )


def test_reverse_lookup_segment_readings_get_diacritics():
    out = run_lua(
        _script(
            "{ reverse_lookup = true }",
            "~ji",
            r"""
            local items = { Candidate("table", 0, 3, "字", "li2 li7") }
            """,
        )
    )
    assert out == ["字|<li! li7>"]


def test_help_symbol_and_date_comments_are_not_rewritten():
    out = run_lua(
        _script(
            "{}",
            "vvh",
            r"""
            local items = {
              Candidate("help", 0, 3, "寫台文(Telex)", " v=2/ x=1/ y="),
              Candidate("table", 0, 3, "♂", " `25 性別"),
              Candidate("table", 0, 3, "F4", "F4 切換"),
            }
            """,
        )
    )
    assert out == ["寫台文(Telex)|< v=2/ x=1/ y=>", "♂|< `25 性別>", "F4|<F4 切換>"]
