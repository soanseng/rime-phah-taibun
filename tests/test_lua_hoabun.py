"""華→台對照 hoabun_to_tl: 整詞對整詞, 毋是前綴也毋是包含。

資料維持一个大字串 (毋拆做表): 67k 行拆表佔 9 MB 活佇 Lua 堆, librime-lua 逐鍵走過整个堆。
"""

import subprocess
import textwrap
from pathlib import Path

ROOT = Path(__file__).parent.parent

MAP = "吃\ttsiah8\n偷吃\tthau tsiah8\nA型流感\ta1 hing5 liu5 kam2\n?A不週全\tlam7 lam7\n"


def lookup(words: list[str], tmp_path: Path, with_file: bool = True) -> list[str]:
    if with_file:
        (tmp_path / "hoabun_map.txt").write_text(MAP, encoding="utf-8")
    script = textwrap.dedent(
        """
        rime_api = {
          get_user_data_dir = function() return "TMP" end,
          get_shared_data_dir = function() return "TMP" end,
        }
        package.path = "lua/?.lua;" .. package.path
        local data = dofile("lua/phah_taibun_data.lua")
        for _, w in ipairs({WORDS}) do print(tostring(data.hoabun_to_tl(w))) end
        """
    )
    script = script.replace("TMP", str(tmp_path)).replace("WORDS", ",".join(f'"{w}"' for w in words))
    result = subprocess.run(["lua", "-"], input=script, capture_output=True, text=True, cwd=ROOT, check=False)
    assert result.returncode == 0, result.stderr
    return result.stdout.splitlines()


def test_whole_word_match_only(tmp_path):
    # 吃 is a suffix of 偷吃 and a substring of nothing else: each gets its own reading.
    assert lookup(["吃", "偷吃", "偷", "吃飯", "A型流感"], tmp_path) == [
        "tsiah8",
        "thau tsiah8",
        "nil",
        "nil",
        "a1 hing5 liu5 kam2",
    ]


def test_last_line_without_trailing_newline(tmp_path):
    (tmp_path / "hoabun_map.txt").write_text("吃\ttsiah8", encoding="utf-8")
    assert lookup(["吃"], tmp_path, with_file=False) == ["tsiah8"]


def test_missing_file_and_empty_word_return_nil(tmp_path):
    assert lookup(["吃"], tmp_path, with_file=False) == ["nil"]
    assert lookup([""], tmp_path) == ["nil"]
