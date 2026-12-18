-- phah_taibun_reverse_format.lua
-- Convert numeric tones to diacritics in reverse lookup annotations
-- Runs after reverse_lookup_filter in the filter chain
--
-- The built-in reverse_lookup_filter generates comments with numeric tones
-- (e.g. "Siau2 Siau3 tsio2"). This filter converts them to diacritics
-- (e.g. "Siáu Siàu tsió") and respects TL/POJ output mode.
--
-- Note: comment_format xform in the schema (wrapping in brackets) is applied
-- at display time, NOT stored on the candidate. The raw comment is just
-- space-separated readings like "Siau2 Siau3 siau2 siau2(文)".

local M = {}

local data_mod = nil
local ok, mod = pcall(require, "phah_taibun_data")
if ok and mod then
  data_mod = mod
end

function M.init(env)
  env.name_space = env.name_space or ""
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

-- 只有注音反查（tag reverse_lookup，輸入以 ~ 開頭）的候選註解是
-- 「數字調讀音」；說明、符號標籤、日期的註解雖然有數字，不是讀音。
local function in_reverse_lookup(context)
  local comp = context and context.composition
  if comp and not comp:empty() then
    local seg = comp:back()
    if seg and seg:has_tag("reverse_lookup") then return true end
  end
  local code = context and context.input
  return type(code) == "string" and code:sub(1, 1) == "~"
end

function M.func(input, env)
  local context = env.engine.context
  if not in_reverse_lookup(context) then
    for cand in input:iter() do yield(cand) end
    return
  end
  local poj = context and context:get_option("poj_mode")

  for cand in input:iter() do
    local comment = cand.comment or ""

    -- Only process if there are tone numbers (digits) in the comment.
    -- Normal candidates already have diacritics by this point, so this
    -- naturally targets only reverse lookup results.
    -- Wildcard candidates carry a count ("6 個字"), not readings: skip them.
    if comment ~= "" and cand.type ~= "wildcard" and comment:match("[1-9]") and data_mod then
      local tokens = {}
      for token in comment:gmatch("[^%s]+") do
        -- Separate syllable from annotation like (文) or (白)
        local syl, annotation = token:match("^(.-)(%b())$")
        if not syl or syl == "" then
          syl = token
          annotation = ""
        end

        -- Convert TL to POJ if needed (must run before adding diacritics)
        if poj then
          syl = data_mod.tl_to_poj(syl)
        end

        -- Convert tone number to diacritic
        local formatted = data_mod.format_romanization(syl)
        if poj and data_mod.poj_fix_diacritics then
          formatted = data_mod.poj_fix_diacritics(formatted)
        end

        table.insert(tokens, formatted .. annotation)
      end

      local new_comment = table.concat(tokens, " ")
      if new_comment ~= comment then
        yield(reshape(cand, new_comment))
      else
        yield(cand)
      end
    else
      yield(cand)
    end
  end
end

return M
