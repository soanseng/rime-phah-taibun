# ruff: noqa: RUF001, RUF002, RUF003
"""推薦用字查詢（check_lkk_recommend / check_moe700）：索引＋快取版佮逐條 find 的原始寫法結果相仝。

recommend filter 每鍵對每个候選查一擺；逐條 find 幾百个多字詞會予每鍵慢 10 毫秒，
所以改成依頭一字索引。優化袂使改變結果。
"""

from __future__ import annotations

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

SCRIPT = r"""
package.path = "lua/?.lua;" .. package.path
rime_api = { get_user_data_dir = function() return "schema" end, get_shared_data_dir = function() return "schema" end }
local data = require("phah_taibun_data")
local pat = "[%z\1-\127\194-\244][\128-\191]*"

local function naive_lkk(text)
  local rules = data.get_hanlo_rules()
  local han, lo = false, false
  for ch in text:gmatch(pat) do
    local e = rules[ch]
    if e then
      if e.type == "han" then han = true end
      if e.type == "lo" then lo = true end
    end
  end
  for key, e in pairs(rules) do
    local n = 0
    for _ in key:gmatch(pat) do n = n + 1 end
    if n > 1 and text:find(key, 1, true) then
      if e.type == "han" then han = true end
      if e.type == "lo" then lo = true end
    end
  end
  return han, lo
end

local function naive_moe(text)
  local single, multi = data.get_moe700()
  for ch in text:gmatch(pat) do
    if single[ch] then return true end
  end
  for _, w in ipairs(multi) do
    if text:find(w, 1, true) then return true end
  end
  return false
end

local texts, seen = {}, {}
-- 字典詞條 + 規則表本身的詞（含多字鍵）+ 交界組合
for line in io.lines("schema/phah_taibun.dict.yaml") do
  local w = line:match("^([^\t#][^\t]*)\t")
  if w and not seen[w] and #texts < 6000 then seen[w] = true; texts[#texts + 1] = w end
end
local rules = data.get_hanlo_rules()
local keys = {}
for k in pairs(rules) do keys[#keys + 1] = k end
for i = 1, math.min(#keys, 400) do
  texts[#texts + 1] = keys[i]
  texts[#texts + 1] = "的" .. keys[i] .. "矣"
end
local _, multi = data.get_moe700()
for i = 1, math.min(#multi, 200) do texts[#texts + 1] = "啊" .. multi[i] end

local bad, multi_hits = 0, 0
for round = 1, 2 do -- 第二輪走快取
  for _, t in ipairs(texts) do
    local h1, l1 = naive_lkk(t)
    local h2, l2 = data.check_lkk_recommend(t)
    local m1, m2 = naive_moe(t), data.check_moe700(t)
    if h1 ~= h2 or l1 ~= l2 or m1 ~= m2 then
      bad = bad + 1
      if bad <= 5 then print("MISMATCH", t, h1, h2, l1, l2, m1, m2) end
    end
    if round == 1 and (h1 or l1 or m1) then multi_hits = multi_hits + 1 end
  end
end
print("texts", #texts, "bad", bad, "hits", multi_hits)
"""


def test_indexed_lookup_matches_linear_scan():
    result = subprocess.run(["lua", "-"], input=SCRIPT, capture_output=True, text=True, cwd=ROOT, check=False)
    assert result.returncode == 0, result.stderr
    fields = result.stdout.strip().splitlines()[-1].split("\t")
    summary = dict(zip(fields[::2], fields[1::2], strict=True))
    assert summary["bad"] == "0", result.stdout
    # 比對樣本愛真正有命中，無就是空轉
    assert int(summary["hits"]) > 100, result.stdout
