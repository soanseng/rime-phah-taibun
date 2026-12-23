# ruff: noqa: RUF001, RUF002, RUF003
"""phah_taibun_chain：九个 filter 合一个，輸出佮惰性攏愛佮分開的 filter 鏈仝款。

librime 每个 lua_filter 之間的候選過一擺 C++↔Lua 邊界；合佇 Lua 內底用 coroutine 串，
行為袂使變：順序、每个 stage 家己的 init、愛才拉（long_word 看到 50 个、一頁干焦 8 个）、
stage 先取一部份才續取仝一个迭代器（toneless、long_word 的做法）。
"""

import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

SCRIPT = r"""
local pulled = 0
local log = {}
local names = {
  "lighttone", "toneless", "roman_mode", "filter", "lookup",
  "recommend", "learn", "long_word", "homograph",
}
for _, n in ipairs(names) do
  package.preload["phah_taibun_" .. n] = function()
    local m = {}
    function m.init(env) log[#log + 1] = "init " .. n .. " " .. tostring(env.name_space) end
    if n == "toneless" then
      -- 先取兩个、才續取仝一个迭代器（真的 toneless／long_word 就按呢）
      function m.func(input, env)
        local head = {}
        for c in input:iter() do
          head[#head + 1] = c
          if #head == 2 then break end
        end
        for i = #head, 1, -1 do yield(head[i]) end
        for c in input:iter() do yield(c) end
      end
    elseif n == "roman_mode" then
      -- 濾掉 "drop"
      function m.func(input, env)
        for c in input:iter() do
          if c ~= "drop" then yield(c) end
        end
      end
    elseif n == "filter" then
      -- 一變二
      function m.func(input, env)
        for c in input:iter() do yield(c); yield(c .. "'") end
      end
    elseif n == "homograph" then
      function m.func(input, env)
        for c in input:iter() do yield("<" .. c .. ">") end
      end
    else
      function m.func(input, env)
        for c in input:iter() do yield(c) end
      end
    end
    return m
  end
end

local source = { "a", "drop", "b", "c", "d", "e" }
local out = {}
function yield(c) out[#out + 1] = c end
-- 模擬 librime-lua：filter 函式佇 coroutine 內底跑，yield 就是 coroutine.yield
local real_yield = coroutine.yield
function yield(c) return real_yield(c) end

local chain = dofile("lua/phah_taibun_chain.lua")
local env = { engine = {}, name_space = "*phah_taibun_chain" }
chain.init(env)

local function run(limit)
  local i = 0
  local input = { iter = function()
    return function()
      i = i + 1
      pulled = i
      return source[i]
    end
  end }
  local co = coroutine.wrap(function() chain.func(input, env) end)
  local got = {}
  for _ = 1, limit do
    local c = co()
    if c == nil then break end
    got[#got + 1] = c
  end
  return got
end

print(table.concat(log, "|"))
print(table.concat(run(100), " "))
print(pulled)           -- 全部拉完
print(table.concat(run(1), " "))
print(pulled)           -- 愛才拉：toneless 先取 2 个（a、b；drop 佇 roman_mode 濾掉）才放第 1 个
"""


def test_chain_composes_stages_in_order_and_stays_lazy():
    result = subprocess.run(["lua", "-"], input=SCRIPT, capture_output=True, text=True, cwd=ROOT, check=False)
    assert result.returncode == 0, result.stderr
    lines = result.stdout.splitlines()
    assert lines[0].split("|") == [
        f"init {n} *phah_taibun_{n}"
        for n in [
            "lighttone",
            "toneless",
            "roman_mode",
            "filter",
            "lookup",
            "recommend",
            "learn",
            "long_word",
            "homograph",
        ]
    ]
    # source a,drop,b,c,d,e → toneless 先取頭 2 个（a,b；roman_mode 愛佇 toneless 後壁，所以 toneless 看著 a,drop）
    # 逐步：toneless 收 a、drop，倒轉放 drop、a；後面 roman_mode 濾掉 drop；filter 一變二；homograph 加角括號。
    assert lines[1] == "<a> <a'> <b> <b'> <c> <c'> <d> <d'> <e> <e'>"
    assert lines[2] == "7"  # 6 个來源 + 結尾探一擺
    # 只要第 1 个：toneless 頭 2 个取了（a、drop），其他猶未拉
    assert lines[3] == "<a>"
    assert lines[4] == "2"


ONE_SENTENCE = r"""
local names = {"lighttone","toneless","roman_mode","filter","lookup","recommend","learn","long_word","homograph"}
for _, n in ipairs(names) do
  package.preload["phah_taibun_" .. n] = function()
    return { func = function(input) for c in input:iter() do coroutine.yield(c) end end }
  end
end
function yield(c) return coroutine.yield(c) end
local chain = dofile("lua/phah_taibun_chain.lua")
local function run(max_sentences)
  local config = { get_int = function(_, key) assert(key == "translator/max_sentences"); return max_sentences end }
  local env = { engine = { schema = { config = config } }, name_space = "*phah_taibun_chain" }
  chain.init(env)
  local source = { {text="甲", type="sentence"}, {text="乙", type="sentence"}, {text="丙", type="phrase"},
                   {text="丁", type="sentence"} }
  local i = 0
  local input = { iter = function() return function() i = i + 1; return source[i] end end }
  local got = {}
  local co = coroutine.wrap(function() chain.func(input, env) end)
  for c in co do got[#got + 1] = c.text end
  print(table.concat(got))
end
run(32)
run(nil)
"""


def test_only_one_sentence_survives_when_the_rank_plugin_is_missing():
    """重排版方案設 max_sentences 32: 外掛失效 (小狼毫、librime 換版) 時, 選單袂使塞幾十个整句。
    基本款方案 (無設) 照原樣放行。"""
    lua = next(x for x in ("lua5.4", "lua", "lua5.3") if shutil.which(x))
    out = subprocess.run([lua, "-e", ONE_SENTENCE], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    assert out.split() == ["甲丙", "甲乙丙丁"]
