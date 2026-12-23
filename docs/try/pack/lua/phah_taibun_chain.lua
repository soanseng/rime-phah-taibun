-- phah_taibun_chain.lua
-- 候選 filter 鏈合一个：lighttone → toneless → roman_mode → filter → lookup →
-- recommend → learn → long_word → homograph，照原本的順序，逐个模組的 init／func
-- 攏無改。
--
-- 為啥：librime 每个 lua_filter 之間的候選愛過一擺 C++↔Lua 邊界（包 userdata、
-- 轉接 Translation），實測每个 filter 每个候選約 7 μs。long_word 為著揣較長的詞
-- 會往後看到 50 个候選，排佇伊前面的 7 个 filter 攏愛處理，每鍵約 40 个候選 ×
-- 8 擺邊界。佇 Lua 內底用 coroutine 串起來，候選物件免重新包裝，邊界只賰頭尾各一擺。
-- 輸出順序、惰性（愛才拉）攏佮分開的 filter 鏈仝款（見 tests/test_lua_chain.py）。

local M = {}

local STAGES = {
  "phah_taibun_lighttone",
  "phah_taibun_toneless",
  "phah_taibun_roman_mode",
  "phah_taibun_filter",
  "phah_taibun_lookup",
  "phah_taibun_recommend",
  "phah_taibun_learn",
  "phah_taibun_long_word",
  "phah_taibun_homograph",
}

-- 一个 stage 的輸出串流：回傳會連續吐候選、結束回 nil 的函式。
-- 同一个函式可以重複拿來 for 迭代（toneless、long_word 會先拿一部份、才續取）。
local function stream(func, input, env)
  local co = coroutine.create(func)
  local done = false
  return function()
    if done then return nil end
    local ok, cand = coroutine.resume(co, input, env)
    if not ok then
      done = true
      error(cand, 0)
    end
    if coroutine.status(co) == "dead" then
      done = true
      return nil
    end
    return cand
  end
end

local function iterable(next_fn)
  return { iter = function() return next_fn end }
end

function M.init(env)
  env.stages = {}
  local config = env.engine.schema and env.engine.schema.config
  env.one_sentence = config ~= nil and (config:get_int("translator/max_sentences") or 1) > 1
  local prefix = (env.name_space or ""):gsub("phah_taibun_chain$", "")
  for i, name in ipairs(STAGES) do
    local mod = require(name)
    local stage_env = { engine = env.engine, name_space = prefix .. name }
    if mod.init then mod.init(stage_env) end
    env.stages[i] = { func = mod.func, env = stage_env }
  end
end

-- translator/max_sentences > 1（整句重排版）：選單內底干焦留一个整句。重排外掛有載的時
-- 伊家己就賰一句；外掛失效（小狼毫／librime 換版本）時，無這層會予幾十个整句塞滿。
local function one_sentence(input)
  return iterable(coroutine.wrap(function()
    local seen = false
    for cand in input:iter() do
      if cand.type ~= "sentence" then
        coroutine.yield(cand)
      elseif not seen then
        seen = true
        coroutine.yield(cand)
      end
    end
  end))
end

function M.func(input, env)
  local current = input
  if env.one_sentence then current = one_sentence(current) end
  for _, stage in ipairs(env.stages) do
    current = iterable(stream(stage.func, current, stage.env))
  end
  for cand in current:iter() do
    yield(cand)
  end
end

return M
