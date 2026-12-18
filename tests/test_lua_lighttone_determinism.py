# ruff: noqa: RUF002
"""輕聲變體的先後愛穩定：兩个輕聲詞共一个無調鍵 (矣／伊 → i) 的時，
變體候選的順序毋通照 pairs() (逐个 Lua 狀態雜湊種子無仝) 逐擺變。"""

from __future__ import annotations

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

SCRIPT = r"""
package.path = "lua/?.lua;" .. package.path
package.loaded["phah_taibun_data"] = {}
rime_api = {
  get_user_data_dir = function() return "schema" end,
  get_shared_data_dir = function() return "schema" end,
}
function Candidate(type, start, end_pos, text, comment)
  return { type = type, start = start, _end = end_pos, text = text, comment = comment, quality = 0 }
end
local out = {}
function yield(cand) out[#out + 1] = cand.text end
local filter = require("phah_taibun_lighttone")
filter.init({})
local items = {
  Candidate("table", 0, 8, "嘛矣", " [ma7 i2]"),
  Candidate("table", 0, 8, "敬矣", " [king3 i3]"),
  Candidate("table", 0, 8, "所矣", " [soo2 i2]"),
}
local pos = 0
filter.func({ iter = function() return function() pos = pos + 1; return items[pos] end end }, {})
print(table.concat(out, " "))
"""


def _run_once() -> str:
    result = subprocess.run(["lua", "-"], input=SCRIPT, capture_output=True, text=True, cwd=ROOT, check=False)
    assert result.returncode == 0, result.stderr
    return result.stdout.strip()


def test_variant_order_is_the_same_in_every_lua_state():
    outputs = {_run_once() for _ in range(12)}
    assert len(outputs) == 1, outputs
    assert "--" in next(iter(outputs)), outputs  # 真正有產生輕聲變體
