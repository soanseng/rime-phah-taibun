-- phah_taibun_roman_mode.lua
-- 羅馬字候選只留目前拼音系統的寫法。
-- 主字典同時收 TL 與 POJ 兩種純羅馬字詞條（guá / góa 同讀音 gua2），
-- 讓兩種拼音都打得到；但輸出要跟 poj_mode 一致，所以 TL 模式濾掉 POJ 寫法
-- （góa）、POJ 模式濾掉 TL 寫法（guá），不佔候選位置，也不會把另一系統的
-- 拼法直接送上屏。
-- 必須放在 phah_taibun_filter 之前：此時註解還是字典原始讀音 [gua2]。

local M = {}

local function load_data()
  local ok, mod = pcall(require, "phah_taibun_data")
  if ok and mod then return mod end
  return phah_taibun_data
end

local function has_cjk(text)
  return text:find("[\227-\233][\128-\191][\128-\191]") ~= nil
    or text:find("[\240-\244][\128-\191][\128-\191][\128-\191]") ~= nil
end

-- 比較用的素形：去連字符／空白、去聲調符（組合符與預組字母都還原成底字母）。
-- 字典文字是預組字母（ó），data 模組輸出是組合符（o + U+0301），
-- 逐位元組比較會永遠不等，所以兩邊都化成素形再比。
local BASE = {
  a = "áàâǎāăạÁÀÂǍĀĂ", e = "éèêěēĕÉÈÊĚĒĔ", i = "íìîǐīĭÍÌÎǏĪĬ", o = "óòôǒōŏÓÒÔǑŌŎ",
  u = "úùûǔūŭÚÙÛǓŪŬ", m = "ḿḾ", n = "ńǹŃǸ",
}
local PRECOMPOSED = {}
for base, set in pairs(BASE) do
  for ch in set:gmatch("[%z\1-\127\194-\244][\128-\191]*") do
    PRECOMPOSED[ch] = base
  end
end

local function plain(s)
  s = s:lower():gsub("[%-%s]", "")
  s = s:gsub("\204[\128-\191]", ""):gsub("\205[\128-\175]", "")
  return (s:gsub("[\194-\244][\128-\191]*", function(ch) return PRECOMPOSED[ch] end))
end

-- raw：字典讀音（數字調）→ 該系統的調符寫法（與 phah_taibun_filter 同公式）
local function spellings(data, raw)
  local tl = data.format_romanization(raw)
  local poj = data.format_romanization(data.tl_to_poj(raw))
  if data.poj_fix_diacritics then
    poj = data.poj_fix_diacritics(poj)
  end
  return plain(tl), plain(poj)
end

function M.func(input, env)
  local data = load_data()
  local context = env.engine.context
  local poj_mode = context:get_option("poj_mode")
  for cand in input:iter() do
    local drop = false
    local text = cand.text or ""
    if data and cand.type ~= "origin" and text ~= "" and not has_cjk(text) then
      local raw = (cand.comment or ""):match("^%s*%[([^%]]+)%]%s*$")
      if raw and raw:find("%d") then
        local tl, poj = spellings(data, raw)
        if tl ~= poj then
          local flat = plain(text)
          if poj_mode then
            drop = (flat == tl)
          else
            drop = (flat == poj)
          end
        end
      end
    end
    if not drop then
      yield(cand)
    end
  end
end

return M
