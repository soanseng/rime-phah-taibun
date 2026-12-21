# ruff: noqa: RUF001, RUF002
"""同字異音提示 filter: 單字候選補「文白·例詞｜另 其他讀音·例詞」。

真引擎實測 (2026-12-15): 拍 tsoh 干焦出 作 [tsoh], tsok 的 作 根本袂佇仝一頁
—— 用者毋知 作 閣有 tsok (作用) 這个音, 所以提示愛佇單字候選本身講出來。
"""

import subprocess
import textwrap
import unicodedata
from pathlib import Path

ROOT = Path(__file__).parent.parent

HINTS = (
    "作\ttsoh4\t白\t種作、作田\n作\ttsok4\t文\t作用、製作\n重\ttang7\t白\t重擔\n重\ttiong7\t文\t重要\n重\ttiong5\t\t\n"
)


def run_filter(candidates: list[tuple[str, str]], tmp_path: Path, poj: bool = False) -> list[str]:
    (tmp_path / "homograph_hints.txt").write_text(HINTS, encoding="utf-8")
    cand_lua = ",".join(f'{{ "{t}", "{c}" }}' for t, c in candidates)
    script = textwrap.dedent(
        r"""
        package.path = "lua/?.lua;" .. package.path
        rime_api = {
          get_user_data_dir = function() return TMP end,
          get_shared_data_dir = function() return TMP end,
        }
        package.loaded["phah_taibun_data"] = dofile("lua/phah_taibun_data.lua")
        function Candidate(type, s, e, text, comment)
          return { type = type, start = s, _end = e, text = text, comment = comment, quality = 0 }
        end
        local out = {}
        function yield(c) out[#out + 1] = c end
        local filter = require("phah_taibun_homograph")
        local env = { engine = { context = { get_option = function(_, name) return name == "poj_mode" and POJ end } } }
        filter.init(env)
        local cands = { CANDS }
        local input = { iter = function()
          local n = 0
          return function() n = n + 1; local c = cands[n]; if c then return Candidate("table", 0, 1, c[1], c[2]) end end
        end }
        filter.func(input, env)
        for _, c in ipairs(out) do print(c.text .. "|" .. c.comment) end
        """
    )
    script = (
        script.replace("TMP", '"' + str(tmp_path) + '"')
        .replace("POJ", "true" if poj else "false")
        .replace("CANDS", cand_lua)
    )
    result = subprocess.run(["lua", "-"], input=script, capture_output=True, text=True, cwd=ROOT, check=False)
    assert result.returncode == 0, result.stderr
    # format_romanization 出 NFD 調符 (o + U+0304); 比較用 NFC
    return [unicodedata.normalize("NFC", line) for line in result.stdout.splitlines()]


def test_single_char_names_its_meaning_and_the_other_reading(tmp_path):
    out = run_filter([("作", " [tsoh4]"), ("做", " [tso3]")], tmp_path)
    assert out == ["作| [tsoh4] 白·種作、作田｜另 tsok·作用", "做| [tso3]"]


def test_displayed_tone_one_and_four_readings_still_match(tmp_path):
    """真引擎註解是調符形: 第 4 調 [TL:tsoh POJ:choh] 無數字嘛無調符, 愛當做 tsoh4。"""
    out = run_filter([("作", " [TL:tsoh POJ:choh]"), ("重", " [tāng]")], tmp_path)
    assert out == ["作| [TL:tsoh POJ:choh] 白·種作、作田｜另 tsok·作用", "重| [tāng] 白·重擔｜另 tiōng·重要 tiông"]


def test_other_readings_follow_poj_mode(tmp_path):
    """POJ 用者看著的其他讀音嘛愛是 POJ (chok), 毋是 TL (tsok)。"""
    out = run_filter([("作", " [TL:tsoh4 POJ:choh4]")], tmp_path, poj=True)
    assert out == ["作| [TL:tsoh4 POJ:choh4] 白·種作、作田｜另 chok·作用"]


def test_up_to_two_other_readings_and_bare_entries(tmp_path):
    out = run_filter([("重", " [tang7]")], tmp_path)
    assert out == ["重| [tang7] 白·重擔｜另 tiōng·重要 tiông"]


def test_multi_char_words_and_unknown_readings_are_untouched(tmp_path):
    """詞已經講清楚意思; 字典外的讀音 (組句碎片) 無對應就莫亂貼。"""
    out = run_filter([("作用", " [tsok4 iong7]"), ("作", " [tso3]"), ("作", " ◆ [tsok4]")], tmp_path)
    assert out == ["作用| [tsok4 iong7]", "作| [tso3]", "作| ◆ [tsok4] 文·作用、製作｜另 tsoh·種作"]


def test_hints_lookup_matches_whole_key_and_keeps_every_line_in_file_order(tmp_path: Path):
    """資料檔留一个字串、查著才拆：作 毋可揣著 作用 的行；仝字無黏做伙的行嘛愛照檔案順序湊做伙。"""
    (tmp_path / "homograph_hints.txt").write_text(
        "作\ttsoh4\t白\t種作\n作用\ttsok4-iong7\t\t\n重\ttang7\t白\t重擔\n作\ttsok4\t文\t作用\n", encoding="utf-8"
    )
    script = textwrap.dedent(
        r"""
        rime_api = {
          get_user_data_dir = function() return TMP end,
          get_shared_data_dir = function() return TMP end,
        }
        local data = dofile("lua/phah_taibun_data.lua")
        local hints = data.get_homograph_hints()
        local function codes(han)
          local list = hints[han]
          if not list then return "nil" end
          local out = {}
          for _, e in ipairs(list) do out[#out + 1] = e.code .. "/" .. e.tag .. "/" .. e.ex end
          return table.concat(out, ",")
        end
        print(codes("作"))
        print(codes("作"))     -- 第二擺走記憶
        print(codes("作用"))
        print(codes("無"))
        print(next(hints) ~= nil)
        """
    ).replace("TMP", f'"{tmp_path}"')
    result = subprocess.run(["lua", "-"], input=script, capture_output=True, text=True, cwd=ROOT, check=False)
    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == [
        "tsoh4/白/種作,tsok4/文/作用",
        "tsoh4/白/種作,tsok4/文/作用",
        "tsok4-iong7//",
        "nil",
        "true",
    ]
