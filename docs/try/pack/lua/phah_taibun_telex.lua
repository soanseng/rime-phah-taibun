-- phah_taibun_telex.lua
-- Telex input layer for 寫台文(Telex).
-- Immediately normalizes Telex spellings to numeric TL keys so the shared
-- dictionary, user dict, filters, and romanization output stay unchanged.
--
--   v = tone 2 / 8 (checked -p/-t/-k/-h)
--   x = tone 1 / 4 (checked -p/-t/-k/-h)
--   y = tone 3
--   d = tone 5
--   w = tone 7
--   q = tone 9
--   z / zh stay 1:1 in composition; prism derive/^ts/z/ and derive/^tsh/zh/
--   map them onto the shared TL dictionary
--   f  → syllable hyphen after a complete syllable; ff = -- (manual
--        light-tone liân-jī marker)
--
-- Vietnamese-Telex habits (Unikey):
--   same tone key twice cancels the tone (taidd → tai); another tone key
--   replaces it (taidv → tai2)
--   Space on a word that is not Taigi (hello) commits the letters as typed
-- Digits are not tones here: they pick candidates (phah_taibun_input).

local M = {}

local data_mod = nil
local ok, mod = pcall(require, "phah_taibun_data")
if ok and mod then
  data_mod = mod
end

local TL_FINALS = {
  "iaunnh", "iaunn", "aunnh", "ainnh", "uainnh", "iannh", "iunnh", "uinnh",
  "iann", "uann",
  "iauh", "iau", "iam", "ian", "iang", "iap", "iat", "iak", "iah", "ia",
  "ioh", "iok", "iong", "ionn", "io", "iuh", "iu", "iunn",
  "uaih", "uai", "uainn", "uah", "uak", "uan", "uang", "uat", "ua",
  "ueh", "ue", "uih", "ui", "uinn",
  "ainn", "aih", "ai", "aunn", "auh", "au",
  "annh", "ann", "ennh", "enn", "innh", "inn", "onnh", "onn", "unnh", "unn",
  "ooh", "oo", "erh", "ere", "er", "irh", "irn", "ir", "ioo",
  "ang", "eng", "ing", "ong", "am", "im", "om", "an", "in", "un",
  "ak", "ek", "ik", "ok", "ap", "ip", "op", "at", "it", "ut",
  "ah", "eh", "ih", "oh", "uh",
  "ngh", "nng", "ng", "mh", "m",
  "a", "e", "i", "o", "u",
}

local function poj_variant(final)
  local variant = final
  variant = variant:gsub("ua", "oa")
  variant = variant:gsub("ue", "oe")
  variant = variant:gsub("oo", "ou")
  variant = variant:gsub("ing", "eng")
  variant = variant:gsub("ik", "ek")
  return variant
end

local FINALS = {}
do
  local seen = {}
  local function add(final)
    if final ~= "" and not seen[final] then
      seen[final] = true
      FINALS[#FINALS + 1] = final
    end
  end
  for _, final in ipairs(TL_FINALS) do
    add(final)
    add(poj_variant(final))
  end
  table.sort(FINALS, function(a, b)
    if #a == #b then
      return a < b
    end
    return #a > #b
  end)
end

-- Longest raw initial first. z/zh stay as typed (prism derive maps them).
local INITIALS = {
  { "tsh", "tsh" },
  { "zh", "zh" },
  { "chh", "chh" },
  { "ts", "ts" },
  { "z", "z" },
  { "th", "th" },
  { "ph", "ph" },
  { "kh", "kh" },
  { "ng", "ng" },
  { "ch", "ch" },
  { "p", "p" },
  { "b", "b" },
  { "m", "m" },
  { "t", "t" },
  { "n", "n" },
  { "l", "l" },
  { "k", "k" },
  { "g", "g" },
  { "h", "h" },
  { "s", "s" },
  { "j", "j" },
  { "", "" },
}

local TONE_LETTER = {
  v = true,
  x = true,
  y = true,
  d = true,
  w = true,
  q = true,
}

local function is_checked(final)
  return final:find("[ptkh]$") ~= nil
end

local function tone_digit(letter, checked)
  if letter == "v" then
    return checked and "8" or "2"
  elseif letter == "x" then
    return checked and "4" or "1"
  elseif letter == "y" then
    return "3"
  elseif letter == "d" then
    return "5"
  elseif letter == "w" then
    return "7"
  elseif letter == "q" then
    return "9"
  end
end

local function match_syllable(s, i)
  local best_end, best_out
  for _, init in ipairs(INITIALS) do
    local raw, canon = init[1], init[2]
    local raw_len = #raw
    if raw_len == 0 or s:sub(i, i + raw_len - 1) == raw then
      local j = i + raw_len
      for _, final in ipairs(FINALS) do
        local fin_len = #final
        if s:sub(j, j + fin_len - 1) == final then
          local k = j + fin_len
          local base = canon .. final
          local out, endpos = base, k
          local mark = s:sub(k, k)
          if mark:match("[1-9]") then
            out = base .. mark
            endpos = k + 1
          elseif TONE_LETTER[mark] then
            out = base .. tone_digit(mark, is_checked(final))
            endpos = k + 1
          end
          if not best_end or endpos > best_end then
            best_end = endpos
            best_out = out
          end
          break
        end
      end
    end
  end
  return best_end, best_out
end

local SKIP_EXACT = {
  vvh = true,
  vvjit = true,
}

-- Returns the normalized input and whether any letter fell outside a Taigi
-- syllable (has_raw: "hello" → h-e + raw l + lo).
local function normalize_parts(input)
  if not input or input == "" then
    return input
  end
  if SKIP_EXACT[input] or input:sub(1, 1) == "~" or input:sub(1, 1) == ";"
      or input:sub(1, 1) == "`" or input:find("?", 1, true) then
    return input
  end

  local i = 1
  local n = #input
  local out = {}
  local last_kind
  local has_raw = false

  local function emit(piece, kind)
    out[#out + 1] = piece
    last_kind = kind
  end

  while i <= n do
    local endpos, canon = match_syllable(input, i)
    if endpos then
      emit(canon, "syl")
      i = endpos
    elseif input:sub(i, i + 1) == "--" then
      emit("--", "delim")
      i = i + 2
    elseif input:sub(i, i) == "-" or input:sub(i, i) == " " or input:sub(i, i) == "'" then
      emit(input:sub(i, i), "delim")
      i = i + 1
    elseif input:sub(i, i) == "f" and (last_kind == "syl" or (out[#out] or ""):match("%-$")) then
      -- 音節後 f 成 -；接在任何連字號之後繼續成 -（ff = -- 手動輕聲連字；
      -- 不限次數，與字面 - 連打行為一致）
      emit("-", "delim")
      i = i + 1
    else
      emit(input:sub(i, i), "raw")
      has_raw = true
      i = i + 1
    end
  end

  return table.concat(out), has_raw
end

function M.normalize(input)
  return (normalize_parts(input))
end

-- Is `input` a run of Taigi syllables and separators (nothing left over)?
function M.is_taigi(input)
  local _, has_raw = normalize_parts(input)
  return not has_raw
end

local function should_skip_input(input, next_char)
  input = (input or "") .. (next_char or "")
  if input == "" then
    return true
  end
  if SKIP_EXACT[input] then
    return true
  end
  local first = input:sub(1, 1)
  if first == "~" or first == ";" or first == "`" then
    return true
  end
  return input:find("?", 1, true) ~= nil
end

-- Only 1:1 rewrites: tone letters and f. z/zh pass through to the prism.
local INTERCEPT_KEY = {
  [0x76] = true, -- v
  [0x78] = true, -- x
  [0x79] = true, -- y
  [0x64] = true, -- d
  [0x77] = true, -- w
  [0x71] = true, -- q
  [0x66] = true, -- f
}

function M.init(env)
  env.shared = data_mod and data_mod.get_shared_state() or {}
  env.raw, env.seen = "", ""
end

-- Keep env.raw (the letters as typed) in step with the composition. Keys this
-- module passes on reach the speller unchanged, so an input that grew past
-- what we last saw grew by those very letters; anything else (BackSpace,
-- caret moves) resyncs to the composition, with each tone digit turned back
-- into its tone key (tai5 → taid) so a restored word never carries digits.
local DIGIT_LETTER = { ["1"] = "x", ["2"] = "v", ["3"] = "y", ["4"] = "x",
                       ["5"] = "d", ["7"] = "w", ["8"] = "v", ["9"] = "q" }

local function sync_raw(env, input)
  if input == env.seen then return end
  if env.seen ~= "" and input:sub(1, #env.seen) == env.seen then
    env.raw = env.raw .. input:sub(#env.seen + 1)
  else
    env.raw = input:gsub("(%a)([1-9])", function(letter, digit)
      return letter .. (DIGIT_LETTER[digit] or digit)
    end)
  end
  env.seen = input
end

local function rewrite(env, context, new_input, raw)
  context:clear()
  context:push_input(new_input)
  env.raw = raw
  env.seen = context.input or new_input
end

function M.func(key, env)
  if key:release() then
    return 2  -- kNoop
  end
  local repr = key:repr()
  if repr:find("Shift+", 1, true) or repr:find("Control+", 1, true)
      or repr:find("Alt+", 1, true) or repr:find("Super+", 1, true) then
    return 2  -- modifiers: uppercase / shortcuts stay with phah_taibun_input
  end
  local context = env.engine.context
  if context:get_option("ascii_mode") then
    return 2
  end
  local input = context.input or ""
  if not context:is_composing() then
    env.raw, env.seen = "", ""
  else
    sync_raw(env, input)
  end

  local code = key.keycode
  -- Space on a word that is not Taigi: commit the letters as typed.
  if code == 0x20 and input ~= "" and not should_skip_input(input, nil)
      and not input:match("^vv") and not M.is_taigi(input) then
    env.engine:commit_text(env.raw ~= "" and env.raw or input)
    context:clear()
    env.raw, env.seen = "", ""
    return 1  -- kAccepted
  end

  if not INTERCEPT_KEY[code] then
    return 2
  end

  local next_char = string.char(code)
  if should_skip_input(input, next_char) then
    return 2
  end

  -- A tone key right after a toned syllable edits that tone: the same key
  -- cancels it, another key replaces it. (No tone letter starts a syllable.)
  if TONE_LETTER[next_char] then
    local syl, digit = input:match("([a-z]+)([1-9])$")
    if syl then
      local wanted = tone_digit(next_char, is_checked(syl))
      local edited = input:sub(1, -2) .. (wanted == digit and "" or wanted)
      rewrite(env, context, edited, env.raw .. next_char)
      return 1  -- kAccepted
    end
  end

  local new_input = input .. next_char
  local normalized = M.normalize(new_input)
  if normalized == new_input then
    return 2  -- let the speller handle the plain pass-through key
  end

  rewrite(env, context, normalized, env.raw .. next_char)
  return 1  -- kAccepted: the key is already part of the rewritten input
end

function M.fini(env)
  env.shared = nil
end

return M
