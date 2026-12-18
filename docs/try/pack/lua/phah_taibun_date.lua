-- phah_taibun_date.lua
-- 台語日期 vvjit
-- 移植自 rime-liur (ryanwuson/rime-liur) 日期模組，改為台語格式

local M = {}

-- 台語星期對照
local WEEKDAYS = {
  [0] = "禮拜日",  -- Sunday
  [1] = "拜一",
  [2] = "拜二",
  [3] = "拜三",
  [4] = "拜四",
  [5] = "拜五",
  [6] = "拜六",
}

local WEEKDAYS_LO = {
  [0] = "Lé-pài-ji̍t",
  [1] = "Pài-it",
  [2] = "Pài-jī",
  [3] = "Pài-sann",
  [4] = "Pài-sì",
  [5] = "Pài-gōo",
  [6] = "Pài-la̍k",
}

-- 白話字：ⁿ、o͘ 寫法無仝，其他拜幾佮台羅仝款
local WEEKDAYS_POJ = {
  [3] = "Pài-saⁿ",
  [5] = "Pài-gō͘",
}

function M.weekday_lo(wday, poj)
  return poj and WEEKDAYS_POJ[wday] or WEEKDAYS_LO[wday]
end

function M.init(env)
  env.name_space = env.name_space or ""
end

function M.func(input, seg, env)
  if input == "vvjit" then
    local now = os.date("*t")
    local y, m, d = now.year, now.month, now.day
    local wday = now.wday - 1  -- Lua: 1=Sunday, we want 0=Sunday

    -- 漢字版
    local han = string.format("%d年%d月%d %s", y, m, d, WEEKDAYS[wday])
    yield(Candidate("date", seg.start, seg._end, han, "台語日期"))

    -- 羅馬字版
    local context = env.engine and env.engine.context
    local poj = context and context:get_option("poj_mode") or false
    local lo = string.format("%d nî %d %s %d %s", y, m, poj and "goe̍h" or "gue̍h", d, M.weekday_lo(wday, poj))
    yield(Candidate("date", seg.start, seg._end, lo, "Tâi-gí ji̍t-kî"))

    -- ISO 格式
    local iso = os.date("%Y-%m-%d")
    yield(Candidate("date", seg.start, seg._end, iso, "ISO 8601"))
  end
end

return M
