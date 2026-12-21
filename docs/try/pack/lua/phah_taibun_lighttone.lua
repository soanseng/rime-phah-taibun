-- phah_taibun_lighttone.lua
-- 輕聲候選產生器：動態為候選詞加上輕聲 (--) 變體
-- Dynamically generates light-tone candidate variants using lighttone_rules.json
--
-- This filter runs BEFORE phah_taibun_filter, so candidate comments still
-- contain raw romanization with numeric tones in format [kip1 input2].

local M = {}

-- Reference to data module (for format_romanization)
local data_mod = nil

-- Global cache for parsed rules
local _rules_list = nil      -- keyed by diacritical suffix → list of {hanzi, rule}
local _tone_rules = nil      -- keyed by numbered TL suffix ("lai5", "tshut4-khi3")

-- ============================================================
-- JSON parsing (Rime Lua has no json module)
-- ============================================================

local function parse_lighttone_json(content)
  local rules = {}  -- suffix → list of {hanzi, rule}
  -- Match each {"tl": "...", "hanzi": "...", "rule": "..."}
  for tl, hanzi, rule in content:gmatch('"tl"%s*:%s*"(.-)".-"hanzi"%s*:%s*"(.-)".-"rule"%s*:%s*"(.-)"') do
    if rule ~= "不處理" then
      -- Strip leading "--" from tl
      local suffix = tl:match("^%-%-(.+)") or tl
      if not rules[suffix] then
        rules[suffix] = {}
      end
      -- Avoid duplicate hanzi for same suffix
      local dominated = false
      for _, entry in ipairs(rules[suffix]) do
        if entry.hanzi == hanzi then
          dominated = true
          break
        end
      end
      if not dominated then
        table.insert(rules[suffix], {hanzi = hanzi, rule = rule})
      end
    end
  end
  return rules
end

-- ============================================================
-- File finding (same pattern as phah_taibun_data.lua)
-- ============================================================

local function find_lighttone_path()
  local dirs = {}
  if rime_api then
    local user_dir = rime_api.get_user_data_dir()
    if user_dir then
      table.insert(dirs, user_dir)
    end
    local shared_dir = rime_api.get_shared_data_dir()
    if shared_dir then
      table.insert(dirs, shared_dir)
    end
  end
  for _, dir in ipairs(dirs) do
    local path = dir .. "/lighttone_rules.json"
    local f = io.open(path, "r")
    if f then
      f:close()
      return path
    end
  end
  return nil
end

-- ============================================================
-- Tone/diacritics utilities
-- ============================================================

-- 規則的臺羅（lâi、tshut-khì、lo̍h）→ 數字調（lai5、tshut4-khi3、loh8），
-- 與候選註解的字典讀音同一把鑰匙；比對連聲調一起比，
-- 不是只比去調字母（e7 的「裡」不是 ê 的「的」）。無調符＝第 1 調，
-- 入聲收尾（p t k h）無調符＝第 4 調。
local MARK_TONE = {
  [0x300] = 3, [0x301] = 2, [0x302] = 5, [0x304] = 7,
  [0x306] = 9, [0x30B] = 9, [0x30D] = 8,
}
-- 預組帶調字母 → {底字母, 調}
local PRECOMPOSED_TONE = {}
for _, row in ipairs({
  { "a", 0xE1, 2, 0xE0, 3, 0xE2, 5, 0x101, 7 },
  { "e", 0xE9, 2, 0xE8, 3, 0xEA, 5, 0x113, 7 },
  { "i", 0xED, 2, 0xEC, 3, 0xEE, 5, 0x12B, 7 },
  { "o", 0xF3, 2, 0xF2, 3, 0xF4, 5, 0x14D, 7, 0x151, 9 },
  { "u", 0xFA, 2, 0xF9, 3, 0xFB, 5, 0x16B, 7, 0x171, 9 },
  { "n", 0x144, 2, 0x1F9, 3 },
  { "m", 0x1E3F, 2 },
}) do
  for i = 2, #row, 2 do
    PRECOMPOSED_TONE[row[i]] = { row[1], row[i + 1] }
  end
end

local function numbered_syllable(syl)
  local letters, tone = {}, nil
  for _, cp in utf8.codes(syl) do
    local pre = PRECOMPOSED_TONE[cp]
    if pre then
      letters[#letters + 1] = pre[1]
      tone = tone or pre[2]
    elseif MARK_TONE[cp] then
      tone = tone or MARK_TONE[cp]
    elseif cp == 0x358 then
      -- o͘ 的點：TL 規則寫 oo，無對應字母
    elseif cp == 0x207F then
      letters[#letters + 1] = "nn"
    elseif cp == 0x131 then
      letters[#letters + 1] = "i"
    elseif cp < 128 then
      letters[#letters + 1] = string.char(cp):lower()
    else
      return nil
    end
  end
  local base = table.concat(letters)
  if not base:match("^[a-z]+$") then return nil end
  if tone then return base .. tone end
  return base .. (base:match("[ptkh]$") and "4" or "1")
end

local function numbered_suffix(suffix)
  local parts = {}
  for syl in suffix:gmatch("[^%-]+") do
    local numbered = numbered_syllable(syl)
    if not numbered then return nil end
    parts[#parts + 1] = numbered
  end
  if #parts == 0 then return nil end
  return table.concat(parts, "-")
end

-- 單一純漢字（不含拉丁字母、數字、標點）。
local function is_han_char(char)
  local ok, cp = pcall(utf8.codepoint, char)
  if not ok then return false end
  return (cp >= 0x3400 and cp <= 0x9FFF) or (cp >= 0xF900 and cp <= 0xFAFF)
    or (cp >= 0x20000 and cp <= 0x3FFFF)
end

-- ============================================================
-- Text manipulation utilities
-- ============================================================

-- Split a string into UTF-8 characters
local function utf8_chars(s)
  local chars = {}
  if not s or s == "" then return chars end
  for char in s:gmatch("[%z\1-\127\194-\244][\128-\191]*") do
    table.insert(chars, char)
  end
  return chars
end

-- Split space-separated syllables
local function split_syllables(raw_roman)
  local syllables = {}
  for syl in raw_roman:gmatch("[^%s]+") do
    table.insert(syllables, syl)
  end
  return syllables
end

-- Insert "--" into romanization comment
-- syllables is an array, match_count is number of tail syllables that matched
local function insert_lighttone_marker_roman(syllables, match_count)
  if match_count <= 0 or match_count >= #syllables then
    return nil
  end
  local prefix_count = #syllables - match_count
  local prefix = table.concat(syllables, " ", 1, prefix_count)
  local suffix = table.concat(syllables, " ", prefix_count + 1)
  return prefix .. "--" .. suffix
end

-- ============================================================
-- Rule loading and indexing
-- ============================================================

local function load_rules()
  if _rules_list then return end

  local path = find_lighttone_path()
  local f = path and io.open(path, "r")
  if not f then
    _rules_list = {}
    _tone_rules = {}
    return
  end

  local content = f:read("*all")
  f:close()

  _rules_list = parse_lighttone_json(content)

  -- 以數字調索引，與候選註解（字典讀音）逐音節同調才算符合。
  -- 排序後才走：pairs 的順序佇每个 Lua 狀態攏無仝（字串雜湊種子），
  -- 兩个輕聲詞共一个鍵時，變體候選的先後就會逐擺無仝款。
  _tone_rules = {}
  local suffixes = {}
  for suffix in pairs(_rules_list) do
    suffixes[#suffixes + 1] = suffix
  end
  table.sort(suffixes)
  for _, suffix in ipairs(suffixes) do
    local entries = _rules_list[suffix]
    local key = numbered_suffix(suffix)
    if key then
      local bucket = _tone_rules[key]
      if not bucket then
        bucket = {}
        _tone_rules[key] = bucket
      end
      for _, entry in ipairs(entries) do
        table.insert(bucket, entry)
      end
    end
  end
end

-- ============================================================
-- Matching logic
-- ============================================================

-- Try to match the tail N syllables (1 to max_tail) against rules
-- Returns: match_count, entries (list of {hanzi, rule}) or nil
local function find_tail_match(syllables, max_tail)
  if not _tone_rules or not syllables or #syllables < 2 then
    return nil, nil
  end

  -- Try longest match first (3-syllable, then 2, then 1)
  local limit = math.min(max_tail, #syllables - 1)  -- must leave at least 1 prefix syllable
  for n = limit, 1, -1 do
    local tail_parts = {}
    for i = #syllables - n + 1, #syllables do
      table.insert(tail_parts, (syllables[i]:lower()))
    end
    local tail_key = table.concat(tail_parts, "-")
    local entries = _tone_rules[tail_key]
    if entries and #entries > 0 then
      return n, entries
    end
  end

  return nil, nil
end

-- ============================================================
-- Filter interface
-- ============================================================

function M.init(env)
  env.name_space = env.name_space or ""

  -- Load data module for format_romanization
  if not data_mod then
    local ok, mod = pcall(require, "phah_taibun_data")
    if ok and mod then
      data_mod = mod
    end
  end

  -- Load lighttone rules
  load_rules()
end

-- ============================================================
-- Variant positioning
-- ============================================================

-- 去掉候選文字中的輕聲符號，得到母詞形（俾--人 → 俾人）。
local function collapse_marker(text)
  if not text then return "" end
  if not text:find("--", 1, true) then return text end
  return (text:gsub("%-%-", ""))
end

-- 串流裡既有的輕聲形候選（詞典 -- 詞條）。
local function is_variant_text(text)
  return type(text) == "string" and text:find("--", 1, true) ~= nil
end

-- 母詞配對鍵：收合文字 + 輸入位置（同碼同字才算同一個詞的變體）。
local function parent_key(cand)
  return collapse_marker(cand.text) .. "\0" .. tostring(cand.start)
    .. "\0" .. tostring(cand._end)
end

-- 為單一母詞候選產生輕聲變體。只回傳 list，不 yield——位置由
-- M.func 的定位邏輯決定（quality 不會讓 librime filter 重排）。
local function generate_variants(cand)
  local variants = {}
  local comment = cand.comment or ""

  -- Extract raw romanization from comment: " [khi3 lai5]"
  local raw_roman = comment:match("%[(.-)%]")

  -- If no romanization, pass through
  if not raw_roman or raw_roman == "" then
    return variants
  end

  -- 單音節（無空白隔開的第二个音節）免繼續：後壁嘛是回空 list。先查這个，
  -- 才免佇每个單字候選拆字。
  if not raw_roman:find("%S%s+%S") then
    return variants
  end

  -- 只從純漢字、一字一音節的母詞造變體；羅馬字或夾雜的母詞
  -- 切字會得到 t--矣、好---裡 這類碎片。
  local chars = utf8_chars(cand.text or "")
  for _, char in ipairs(chars) do
    if not is_han_char(char) then return variants end
  end

  -- Split into syllables
  local syllables = split_syllables(raw_roman)

  -- Only process multi-syllable candidates, one character per syllable
  if #syllables < 2 or #syllables ~= #chars then
    return variants
  end

  -- Try to match tail syllables against lighttone rules (up to 3)
  local match_count, entries = find_tail_match(syllables, 3)

  if not (match_count and entries) then
    return variants
  end

  -- Insert "--" into the romanization
  local new_roman = insert_lighttone_marker_roman(syllables, match_count)

  if not new_roman then
    return variants
  end

  -- Build new comment with "--" marker in romanization
  local new_comment = " [" .. new_roman .. "]"

  -- Generate one candidate per hanzi variant from the rules
  -- (most rules have just one entry)
  local prefix_count = #syllables - match_count
  local prefix_text = table.concat(chars, "", 1, prefix_count)
  local yielded_texts = {}
  for _, entry in ipairs(entries) do
    -- Build hanzi-specific text: prefix hanzi + "--" + rule hanzi
    local variant_text = prefix_text .. "--" .. entry.hanzi
    -- Avoid yielding duplicate texts
    if not yielded_texts[variant_text] then
      yielded_texts[variant_text] = true
      local new_cand = Candidate(cand.type, cand.start, cand._end,
                                 variant_text, new_comment)
      new_cand.quality = cand.quality - 0.3
      new_cand.preedit = cand.preedit
      variants[#variants + 1] = new_cand
    end
  end
  return variants
end

-- 詞典有沒有這個 -- 詞條的母詞（收合 -- 後同字、同讀音）？
-- 回傳 true / false；無詞表可查（nil）時視為「不知道」，維持等母詞的舊行為。
local function dictionary_has_parent(cand)
  if not (data_mod and data_mod.has_wordlist and data_mod.wordlist_codes) then
    return nil
  end
  -- 詞表只收漢字詞；羅馬字的 -- 詞條（tńg--lâi）查無母詞不代表字典沒有，
  -- 仍維持等母詞（超過耐心就放行）的舊行為。
  if not (cand.text or ""):find("[\227-\244]") then return nil end
  if not data_mod.has_wordlist() then return nil end
  local codes = data_mod.wordlist_codes(collapse_marker(cand.text))
  if not codes then return false end
  local raw = (cand.comment or ""):match("%[(.-)%]")
  if not raw then return false end
  local parent_code = raw:gsub("%-%-", " "):gsub("%s+", " ")
  for code in codes:gmatch("[^|]+") do
    -- "~" marks a corpus-phrase reading (phah_taibun_data); it is still a reading
    if code:gsub("^~", ""):gsub("%s+", " ") == parent_code then return true end
  end
  return false
end

function M.func(input, env)
  -- 串流式定位（v0.9.2 修復）：蓄積整個迭代器再重 yield 會逼 translator
  -- 完全展開，librime 實測 (telex zhiah8) 連組字 preedit 都被翻成
  -- 'zhi ah8' 兩段顯示。改為 lazy：
  --   * 母詞進流即 yield，動態變體立刻跟在後面；
  --   * 串流裡的詞典 -- 詞條：母詞已見過 → 依 seen 去重後 yield；
  --     還沒見過 → 暫存（PATIENCE 上限內等母詞，超過或流結束就 flush）。
  --     詞典序裡變體可能在母詞前（俾--人 7843 > 予人 4107），暫存保證
  --     變體不搶在母詞前面（W3 目標），且不需要抽乾迭代器。
  local PATIENCE = 16
  local seen_slots = {}
  local held = {}
  local held_wait = 0
  local emitted = {}  -- 本輪已 yield 過的變體文字（跨 slot 去重）

  local function try_yield_variant(cand)
    if emitted[cand.text] then return end
    emitted[cand.text] = true
    yield(cand)
  end

  local function flush_held()
    for _, cand in ipairs(held) do
      local slot = seen_slots[parent_key(cand)]
      if slot then
        if not slot[cand.text] then
          slot[cand.text] = true
          try_yield_variant(cand)
        end
      else
        try_yield_variant(cand)
      end
    end
    held = {}
    held_wait = 0
  end

  for cand in input:iter() do
    local text = cand.text
    -- 引擎組的整句 (type sentence) 用著輕聲詞條 (呢被--伊) 嘛是整句,
    -- 無母詞通等: 照原位 yield, 若無會予 PATIENCE 壓去第 17 位以後。
    if is_variant_text(text) and cand.type ~= "sentence" then
      local slot = seen_slots[parent_key(cand)]
      if slot then
        if not slot[text] then
          slot[text] = true
          try_yield_variant(cand)
        end
      elseif dictionary_has_parent(cand) == false then
        -- 詞典根本無這个母詞（4,912 條 -- 詞中 3,837 條）: 無啥通等,
        -- 照原位放出，毋是壓去尾溜。
        try_yield_variant(cand)
      else
        held[#held + 1] = cand
      end
    else
      yield(cand)
      local slot = {}
      for _, v in ipairs(generate_variants(cand)) do
        slot[v.text] = true
        try_yield_variant(v)
      end
      seen_slots[parent_key(cand)] = slot
      held_wait = held_wait + 1
      if #held > 0 and held_wait >= PATIENCE then
        flush_held()
      end
    end
  end
  flush_held()
end

return M
