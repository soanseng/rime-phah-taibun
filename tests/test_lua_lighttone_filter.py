"""F05: light-tone variants follow the toned rule, pure-Han text and the
dictionary's own parents.

Rules are indexed by *toned* TL (`--lâi` = lai5), not by toneless letters,
so 好e7 never grows a 好--的 (的 = ê, tone 5). Variants are only made from
parents that are pure Han with one character per syllable (no `t--矣`).
A dictionary `--` entry whose parent the dictionary does not have is
yielded where it came, not parked at the end.
"""

import json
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


def _script(rules_dir: str, items: str, data_stub: str = "{}", tail: str = "") -> str:
    return (
        textwrap.dedent(
            f"""
        package.path = "lua/?.lua;" .. package.path
        package.loaded["phah_taibun_data"] = {data_stub}
        rime_api = {{
          get_user_data_dir = function() return "{rules_dir}" end,
          get_shared_data_dir = function() return "{rules_dir}" end,
        }}
        function Candidate(type, start, end_pos, text, comment)
          return {{ type = type, start = start, _end = end_pos, text = text,
                   comment = comment, quality = 0 }}
        end
        local yielded = {{}}
        function yield(cand) table.insert(yielded, cand) end
        local filter = require("phah_taibun_lighttone")
        filter.init({{}})
        """
        )
        + textwrap.dedent(items)
        + textwrap.dedent(
            """
        local pos = 0
        local input = { iter = function()
          return function() pos = pos + 1; return items[pos] end
        end }
        filter.func(input, {})
        for _, cand in ipairs(yielded) do print(cand.text .. "|" .. (cand.comment or "")) end
        """
        )
        + textwrap.dedent(tail)
    )


def _texts(lines: list[str]) -> list[str]:
    return [line.split("|", 1)[0] for line in lines]


def _rules(tmp_path: Path, rows: list[tuple[str, str]]) -> str:
    (tmp_path / "lighttone_rules.json").write_text(
        json.dumps([{"tl": tl, "hanzi": hz, "rule": "分寫"} for tl, hz in rows], ensure_ascii=False),
        encoding="utf-8",
    )
    return str(tmp_path)


def test_variant_needs_the_rules_tone_not_just_its_letters(tmp_path):
    """`--ê` is e5: 好的 (e5) grows 好--的, a tone-7 e does not."""
    rules = _rules(tmp_path, [("--ê", "的")])
    out = run_lua(
        _script(
            rules,
            r"""
            local items = {
              Candidate("table", 0, 8, "好裡", " [ho2 e7]"),
              Candidate("table", 0, 8, "好的", " [ho2 e5]"),
            }
            """,
        )
    )
    assert _texts(out) == ["好裡", "好的", "好--的"]


def test_toneless_rule_suffix_means_tone_one_or_four(tmp_path):
    """An unmarked `--ka` is ka1; a stop-final unmarked `--loh` is loh4."""
    rules = _rules(tmp_path, [("--ka", "家"), ("--loh", "落")])
    out = run_lua(
        _script(
            rules,
            r"""
            local items = {
              Candidate("table", 0, 8, "阿價", " [a1 ka3]"),
              Candidate("table", 0, 8, "阿家", " [a1 ka1]"),
              Candidate("table", 0, 8, "跌樂", " [tih4 loh8]"),
              Candidate("table", 0, 8, "跌落", " [tih4 loh4]"),
            }
            """,
        )
    )
    assert _texts(out) == ["阿價", "阿家", "阿--家", "跌樂", "跌落", "跌--落"]


def test_variants_only_from_pure_han_one_character_per_syllable(tmp_path):
    """Romanized, mixed or length-mismatched parents never get a `--` form."""
    rules = _rules(tmp_path, [("--ê", "的")])
    out = run_lua(
        _script(
            rules,
            r"""
            local items = {
              Candidate("table", 0, 8, "tsiah-ê", " [tsiah8 e5]"),
              Candidate("table", 0, 8, "食ê", " [tsiah8 e5]"),
              Candidate("table", 0, 12, "雞母囝", " [ke1 e5]"),
              Candidate("table", 0, 8, "好好的", " [ho2 e5]"),
              Candidate("table", 0, 8, "食的", " [tsiah8 e5]"),
            }
            """,
        )
    )
    assert _texts(out) == ["tsiah-ê", "食ê", "雞母囝", "好好的", "食的", "食--的"]
    assert not any(line.startswith(("t--", "食--ê")) for line in out)


def test_shipped_rules_give_chhut_lai_and_chhut_khi_the_right_hanzi():
    """`--tshut-lâi` is 出來 and `--tshut-khì` is 出去 (the source had them swapped)."""
    out = run_lua(
        _script(
            "schema",
            r"""
            local items = {
              Candidate("table", 0, 12, "走出來", " [tsau2 tshut4 lai5]"),
              Candidate("table", 0, 12, "走出去", " [tsau2 tshut4 khi3]"),
            }
            """,
        )
    )
    assert _texts(out) == ["走出來", "走--出來", "走出去", "走--出去"]


class _Wordlist:
    STUB = """{
      has_wordlist = function() return true end,
      wordlist_codes = function(word)
        if word == "予人" then return "u7 lang5" end
        if word == "佇" then return "ti7" end
        return nil
      end,
    }"""


def test_dictionary_variant_without_a_dictionary_parent_stays_in_place(tmp_path):
    """俾--人 has no 俾人 parent in the dictionary: it keeps its stream position."""
    out = run_lua(
        _script(
            _rules(tmp_path, [("--lâng", "人")]),
            r"""
            local items = {
              Candidate("table", 0, 8, "俾--人", " [pi7--lang5]"),
              Candidate("table", 8, 15, "予人", " [u7 lang5]"),
            }
            """,
            _Wordlist.STUB,
        )
    )
    assert _texts(out) == ["俾--人", "予人", "予--人"]


def test_dictionary_variant_with_a_dictionary_parent_still_waits_for_it(tmp_path):
    """予--人 comes before its parent in the stream: it waits and follows 予人."""
    out = run_lua(
        _script(
            _rules(tmp_path, [("--lâng", "人")]),
            r"""
            local items = {
              Candidate("table", 0, 8, "予--人", " [u7--lang5]"),
              Candidate("table", 0, 8, "予人", " [u7 lang5]"),
            }
            """,
            _Wordlist.STUB,
        )
    )
    assert _texts(out) == ["予人", "予--人"]


def test_romanized_dictionary_variant_is_not_judged_by_the_han_wordlist(tmp_path):
    """The wordlist only holds Han words: a romanized `tńg--lâi` entry says nothing
    about whether its parent exists, so it keeps waiting behind the Han candidates."""
    out = run_lua(
        _script(
            _rules(tmp_path, [("--lâng", "人")]),
            r"""
            local items = {
              Candidate("table", 0, 8, "tńg--lâi", " [tng2--lai5]"),
              Candidate("table", 0, 8, "返來", " [tng2 lai5]"),
            }
            """,
            _Wordlist.STUB,
        )
    )
    assert _texts(out) == ["返來", "tńg--lâi"]
