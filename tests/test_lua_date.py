# ruff: noqa: RUF002, RUF003
"""vvjit 台語日期：羅馬字版照目前的拼音系統（POJ 模式出白話字，毋是台羅）。"""

from __future__ import annotations

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run_date(poj: bool) -> list[str]:
    script = f"""
package.path = "lua/?.lua;" .. package.path
os.date = function(fmt)
  if fmt == "*t" then return {{ year = 2026, month = 12, day = 18, wday = 2 }} end
  return "2026-12-18"
end
local out = {{}}
function Candidate(t, s, e, text, comment) return {{ text = text, comment = comment }} end
function yield(c) out[#out + 1] = c.text .. "|" .. c.comment end
local date = require("phah_taibun_date")
local env = {{ engine = {{ context = {{ get_option = function(_, name)
  return name == "poj_mode" and {str(poj).lower()} end }} }} }}
date.init(env)
date.func("vvjit", {{ start = 0, _end = 5 }}, env)
print(table.concat(out, "\\n"))
"""
    result = subprocess.run(["lua", "-"], input=script, capture_output=True, text=True, cwd=ROOT, check=False)
    assert result.returncode == 0, result.stderr
    return result.stdout.strip().splitlines()


def test_tl_mode_date_is_tailo():
    assert run_date(False)[1] == "2026 nî 12 gue̍h 18 Pài-it|Tâi-gí ji̍t-kî"


def test_poj_mode_date_is_peh_oe_ji():
    lines = run_date(True)
    assert lines[1] == "2026 nî 12 goe̍h 18 Pài-it|Tâi-gí ji̍t-kî"
    # 拜三、拜五的白話字寫法（ⁿ、o͘）
    assert lines[0].startswith("2026年12月18")


def test_poj_weekday_spellings():
    script = """
package.path = "lua/?.lua;" .. package.path
local date = require("phah_taibun_date")
print(date.weekday_lo(3, true), date.weekday_lo(5, true))
"""
    result = subprocess.run(["lua", "-"], input=script, capture_output=True, text=True, cwd=ROOT, check=False)
    assert result.returncode == 0, result.stderr
    assert result.stdout.split() == ["Pài-saⁿ", "Pài-gō͘"]
