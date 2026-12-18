# ruff: noqa: RUF001, RUF002
"""tl_to_poj：預先組 pattern＋記憶化版佮原本逐對 gsub 的寫法結果相仝。

filter／roman_mode／lighttone 每鍵對每个候選轉 POJ；舊寫法每擺 96 个 gsub 佔去每鍵
大半 Lua 時間，優化袂使改變輸出。
"""

from __future__ import annotations

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

SCRIPT = r"""
package.path = "lua/?.lua;" .. package.path
rime_api = { get_user_data_dir = function() return "schema" end, get_shared_data_dir = function() return "schema" end }
local data = require("phah_taibun_data")

local MARKED = {
  { "\195\173", "\195\169" }, { "\195\172", "\195\168" }, { "\195\174", "\195\170" },
  { "\196\171", "\196\147" }, { "\196\173", "\196\149" },
  { "\195\141", "\195\137" }, { "\195\140", "\195\136" }, { "\195\142", "\195\138" },
  { "\196\170", "\196\146" }, { "\196\172", "\196\148" },
  { "i", "e" }, { "I", "E" },
}
local function ref_i_to_e(text)
  for _, pair in ipairs(MARKED) do
    local from, to = pair[1], pair[2]
    text = text:gsub(from .. "(\204[\128-\191])ng([^a-z])", to .. "%1ng%2")
    text = text:gsub(from .. "(\204[\128-\191])ng$", to .. "%1ng")
    text = text:gsub(from .. "(\204[\128-\191])k([^a-z])", to .. "%1k%2")
    text = text:gsub(from .. "(\204[\128-\191])k$", to .. "%1k")
    text = text:gsub(from .. "ng([^a-z])", to .. "ng%1")
    text = text:gsub(from .. "ng$", to .. "ng")
    text = text:gsub(from .. "k([^a-z])", to .. "k%1")
    text = text:gsub(from .. "k$", to .. "k")
  end
  return text
end
local function ref(tl)
  if not tl or tl == "" then return tl end
  local r = tl
  r = r:gsub("Tsh", "Chh"); r = r:gsub("tsh", "chh"); r = r:gsub("Ts", "Ch"); r = r:gsub("ts", "ch")
  r = ref_i_to_e(r)
  r = r:gsub("nn([^g\204\205])", "\226\129\191%1")
  r = r:gsub("nn$", "\226\129\191")
  r = r:gsub("([oO])(\204[\128-\191])o", "%1%2\205\152")
  r = r:gsub("([oO])o", "%1\205\152")
  r = r:gsub("Ua", "Oa"); r = r:gsub("ua", "oa"); r = r:gsub("Ue", "Oe"); r = r:gsub("ue", "oe")
  -- 預組（NFC）帶調 a／e／o：uā → oā、óo → ó͘
  for _, v in ipairs({ "á", "à", "â", "ā", "ă", "ǎ", "é", "è", "ê", "ē", "ĕ", "ě" }) do
    r = r:gsub("u" .. v, "o" .. v); r = r:gsub("U" .. v, "O" .. v)
  end
  for _, o in ipairs({ "ó", "ò", "ô", "ō", "ŏ", "ǒ", "Ó", "Ò", "Ô", "Ō", "Ŏ" }) do
    r = r:gsub(o .. "o", o .. "\205\152")
  end
  return r
end

local inputs, seen = {}, {}
local function add(t) if not seen[t] then seen[t] = true; inputs[#inputs + 1] = t end end
for line in io.lines("schema/phah_taibun.dict.yaml") do
  local code = line:match("^[^\t#][^\t]*\t([^\t]+)\t")
  if code and #inputs < 8000 then
    add(data.format_romanization(code))
    add(code)
  end
end
-- 手工邊界：i 佮 ng／k 相黏、大小寫、調符、詞尾、連字符
for _, t in ipairs({
  "tsîng", "Tsîng-kok", "ìng-ê", "ī-ing", "Ik-ik", "ing ik", "ik-ing", "tsiok", "tsi̍k", "kî", "Íng", "Īk",
  "chhìng-khuànn", "pn̄g", "Ua-ue", "thnn", "kho͘", "hōo-ing", "ngng", "king", "kik", "ik", "ing", "ngk",
}) do add(t); add(t:upper()) end

local bad = 0
for round = 1, 2 do -- 第二輪走快取
  for _, t in ipairs(inputs) do
    local want, got = ref(t), data.tl_to_poj(t)
    if want ~= got then
      bad = bad + 1
      if bad <= 5 then print("MISMATCH", t, want, got) end
    end
  end
end
print("inputs", #inputs, "bad", bad)
"""


def test_tl_to_poj_matches_reference_implementation():
    result = subprocess.run(["lua", "-"], input=SCRIPT, capture_output=True, text=True, cwd=ROOT, check=False)
    assert result.returncode == 0, result.stderr
    fields = result.stdout.strip().splitlines()[-1].split("\t")
    summary = dict(zip(fields[::2], fields[1::2], strict=True))
    assert summary["bad"] == "0", result.stdout
    assert int(summary["inputs"]) > 1000, result.stdout
