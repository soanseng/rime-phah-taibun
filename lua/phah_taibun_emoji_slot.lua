-- phah_taibun_emoji_slot.lua
-- Emoji 候選往後放。
-- rime-emoji（simplifier）把 emoji 緊接在原詞後面，常見詞的第 2、4 位都被
-- emoji 占走（你好、🙂、你、🫵）。台文書寫以字為主：前 N 個非 emoji 候選
-- 先出，emoji 再接上，數量與順序不變。
-- 特殊模式（` 符號選單、~ 反查、? 萬用、; 造詞、vv 說明）整串都是符號或
-- 非詞典候選，原樣放行。必須放在 simplifier@emoji_conversion 之後。

local M = {}

function M.init(env)
  local config = env.engine.schema.config
  env.name_space = env.name_space:gsub("^*", "")
  env.before_emoji = config:get_int(env.name_space .. "/after") or 3
end

-- 至少含一個 emoji 區碼位，且其餘只能是 emoji 組合用碼位（ZWJ、VS16、keycap、數字、#、*、
-- 旗幟的 tag 字元）。U+1F000–1FAFF 以外（如 U+20000 起的漢字擴展區）不是 emoji。
local function is_emoji(text)
  if text == "" then return false end
  local ok, result = pcall(function()
    local has_symbol = false
    for _, cp in utf8.codes(text) do
      if (cp >= 0x1F000 and cp <= 0x1FAFF) or (cp >= 0x2190 and cp <= 0x2BFF) or cp == 0x20E3
         or cp == 0xA9 or cp == 0xAE then
        has_symbol = true
      elseif not (cp == 0xFE0F or cp == 0x200D or cp == 0x23 or cp == 0x2A
                  or (cp >= 0xE0020 and cp <= 0xE007F)
                  or (cp >= 0x30 and cp <= 0x39)) then
        return false
      end
    end
    return has_symbol
  end)
  return ok and result
end

local function is_special_input(input)
  return input:match("^[`;~]") ~= nil
    or input:find("?", 1, true) ~= nil
    or input:match("^vv") ~= nil
end

function M.func(input, env)
  if is_special_input(env.engine.context.input or "") then
    for cand in input:iter() do yield(cand) end
    return
  end

  local held = {}
  local shown = 0
  local flushed = false
  for cand in input:iter() do
    if flushed then
      yield(cand)
    elseif is_emoji(cand.text) then
      held[#held + 1] = cand
    else
      yield(cand)
      shown = shown + 1
      if shown >= env.before_emoji then
        for _, e in ipairs(held) do yield(e) end
        held = {}
        flushed = true
      end
    end
  end
  for _, e in ipairs(held) do yield(e) end
end

return M
