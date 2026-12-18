-- phah_taibun_homograph.lua
-- 同字異音提示：單字候選若仝字有其他常用讀音（作 tsoh／tsok），佇註解後壁補
--   「文白·例詞｜另 其他讀音·例詞」
-- 例：作 [tsoh] 白·種作、作田｜另 tsok·作用
-- 予用者免查字典就知影這个音是佗一个意思、欲寫另一个意思愛拍啥。
-- 其他讀音照 poj_mode 顯示 TL 抑 POJ。
-- 資料 homograph_hints.txt 由 scripts/build_homograph_hints.py 產生
-- （例詞先照 iCorpus／國教院 TAT_MOE 語料用法排，才照字典權重）。

local M = {}

local MAX_OTHERS = 2

local ok, data_mod = pcall(require, "phah_taibun_data")
if not ok then data_mod = nil end

local function is_single_han(text)
  if not text or text == "" or utf8.len(text) ~= 1 then return false end
  local cp = utf8.codepoint(text, 1)
  return (cp >= 0x3400 and cp <= 0x9FFF) or cp >= 0x20000
end

local function display_roman(code, poj)
  local roman = code
  if poj and data_mod.tl_to_poj then roman = data_mod.tl_to_poj(roman) end
  if data_mod.format_romanization then roman = data_mod.format_romanization(roman) end
  if poj and data_mod.poj_fix_diacritics then roman = data_mod.poj_fix_diacritics(roman) end
  return roman
end

-- 「、」是 3 byte，袂使囥 Lua 字元類 [^、]（會逐 byte 比，切破後一字）
local function first_example(ex)
  local sep = ex:find("、", 1, true)
  return sep and ex:sub(1, sep - 1) or ex
end

local function build_hint(entries, code, poj)
  local own
  local others = {}
  for _, e in ipairs(entries) do
    if e.code == code then
      own = e
    elseif #others < MAX_OTHERS then
      local roman = display_roman(e.code, poj)
      others[#others + 1] = e.ex ~= "" and (roman .. "·" .. first_example(e.ex)) or roman
    end
  end
  if not own or #others == 0 then return nil end
  local head = own.tag
  if own.ex ~= "" then head = head ~= "" and (head .. "·" .. own.ex) or own.ex end
  local tail = "另 " .. table.concat(others, " ")
  return head ~= "" and (head .. "｜" .. tail) or tail
end

function M.init(env)
  env.hints = data_mod and data_mod.get_homograph_hints and data_mod.get_homograph_hints() or {}
end

-- 重新標示引擎產生的候選：ShadowCandidate 保住原 Phrase，使用者詞典
-- 學習與音節導覽才認得（見 phah_taibun_filter.lua 的 reshape）。
local function reshape(cand, comment)
  if ShadowCandidate and cand.get_genuine then
    local shadow = ShadowCandidate(cand:get_genuine(), cand.type, cand.text, comment)
    shadow.quality = cand.quality
    return shadow
  end
  local new_cand = Candidate(cand.type, cand.start, cand._end, cand.text, comment)
  new_cand.quality = cand.quality
  new_cand.preedit = cand.preedit
  return new_cand
end

function M.func(input, env)
  local hints = env.hints
  if not hints or next(hints) == nil then
    for cand in input:iter() do yield(cand) end
    return
  end
  local context = env.engine and env.engine.context
  local poj = context and context:get_option("poj_mode") or false

  for cand in input:iter() do
    local text = cand.text
    local entries = is_single_han(text) and hints[text]
    local hint
    if entries then
      local code = data_mod.extract_raw_code(cand)
      -- 第 1／4 調顯示無調符（[tsoh]），還原做數字調才對得著提示表的 tsoh4
      if code and not code:find("%d$") then
        code = code .. (code:find("[ptkh]$") and "4" or "1")
      end
      if code then hint = build_hint(entries, code, poj) end
    end
    if hint then
      yield(reshape(cand, (cand.comment or "") .. " " .. hint))
    else
      yield(cand)
    end
  end
end

return M
