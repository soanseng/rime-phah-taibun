-- phah_taibun_origin.lua
-- 羅馬字原文：在候選清單最後附加一個「照你打的音」候選。
-- 用途：字典沒有的台羅／POJ 詞（人名、地名、新詞），可直接送出自己輸入的音，
-- 支援 `-` 音節連字符與 `--` 輕聲標記，並轉成 Unicode 調符。任何模式都會出現。
--
-- 全羅模式＋逐音節攏拍聲調：結果已經確定（像越南文 Unikey），干焦留第一个
-- 涵蓋全部輸入的候選（字典分詞予羅馬字詞間空白），其他同音漢字候選佇全羅
-- 輸出攏仝款，毋免揀。

local M = {}

local function load_data()
  local ok, mod = pcall(require, "phah_taibun_data")
  if ok and mod then return mod end
  return phah_taibun_data
end

-- 只在「像羅馬字」的輸入才附加：字母開頭，後接字母／數字／空白／連字符。
local ROMAN_PATTERN = "^[A-Za-z][A-Za-z0-9%s%-]*$"

-- 特殊模式不附加：注音反查 ~、萬用查字 ?、造詞 ;、說明 vv*，以及非羅馬字輸入。
local function should_skip(input)
  if not input or input == "" then return true end
  if input:sub(1, 1) == "~" then return true end
  if input:find("?", 1, true) then return true end
  if input:sub(1, 1) == ";" then return true end
  if input:match("^vv") then return true end
  if not input:match(ROMAN_PATTERN) then return true end
  return false
end

function M.init(env)
  local config = env.engine.schema.config
  env.name_space = env.name_space:gsub("^*", "")
  local setting = config:get_bool(env.name_space .. "/enabled")
  -- 預設開啟：nil（未設定）→ true，false → false
  env.enabled = (setting ~= false)
end

-- Every syllable carries its tone digit ("kio5-tiann2", "tsiah8png7"):
-- nothing but toned syllables and single separators.
local function fully_toned(text)
  return not text:find("--", 1, true)
    and text:gsub("[a-z]+[1-9]", ""):match("^[%s%-]*$") ~= nil
end

-- The typed letters of [seg_start, seg_end) with the syllable breaks the
-- composition shows. context.input has none; the script text has them as
-- spaces (spaces are not input characters, hyphens are). Falls back to the
-- raw slice when the script text does not line up with the input.
local function spaced_slice(context, full_input, seg_start, seg_end)
  local raw = full_input:sub(seg_start + 1, seg_end)
  local ok, script = pcall(function() return context:get_script_text() end)
  if not ok or type(script) ~= "string" or script == "" then return raw end
  local count = 0
  local first
  for i = #script, 1, -1 do
    if script:sub(i, i) ~= " " then
      count = count + 1
      if count == #full_input - seg_start then
        first = i
        break
      end
    end
  end
  if not first then return raw end
  local out, taken, want = {}, 0, seg_end - seg_start
  for i = first, #script do
    local ch = script:sub(i, i)
    if ch ~= " " then
      if taken == want then break end
      taken = taken + 1
    end
    out[#out + 1] = ch
  end
  local spaced = (table.concat(out):gsub("%s+$", ""))
  if spaced:gsub("%s", "") ~= raw then return raw end
  return spaced
end

local function origin_candidate(data, context, text, seg_start, seg_end)
  local poj = context:get_option("poj_mode")
  local roman = data.format_input_romanization(text, poj)
  if not roman or roman == "" then return nil end
  return Candidate("origin", seg_start, seg_end, roman, "〔羅馬字原文〕")
end

function M.func(input, env)
  local data = load_data()
  local context = env.engine.context
  local active = env.enabled and data and not context:get_option("ascii_mode")
  local full_input = context.input or ""

  -- 先原樣放行所有候選，並記下 segment 範圍。
  local seg_start, seg_end
  local seen = false
  for cand in input:iter() do
    if not seen then
      seg_start = cand.start
      seg_end = cand._end
      seen = true
      -- 全羅＋全句有調：第一个候選就涵蓋全部輸入 → 干焦留伊。
      if active and context:get_option("full_romanization")
         and seg_start == 0 and seg_end == #full_input
         and not should_skip(full_input) and fully_toned(full_input) then
        yield(cand)
        return
      end
    end
    yield(cand)
  end

  if not active or not seen then return end

  local text = spaced_slice(context, full_input, seg_start, seg_end)
  if should_skip(text) then return end

  local cand = origin_candidate(data, context, text, seg_start, seg_end)
  if not cand then return end
  cand.quality = -1
  yield(cand)
end

return M
