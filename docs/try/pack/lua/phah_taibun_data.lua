-- phah_taibun_data.lua
-- Centralized data loader for hanlo_rules
-- Caches loaded data globally to avoid repeated I/O

local M = {}

-- Global cache
local _hanlo_rules = nil
local _moe700_single = nil   -- set of single-char MOE 700 words
local _moe700_multi = nil    -- list of multi-char MOE 700 words
local _lkk_multi_keys = nil  -- list of multi-char hanlo_rules keys

-- Parse a simple YAML file into a Lua table
-- Only handles the specific format of hanlo_rules.yaml:
--   word:
--     type: han/lo
--     kip: pronunciation
--     hoabun: meaning
local function parse_hanlo_yaml(content)
  local rules = {}
  local current_word = nil

  for line in content:gmatch("[^\r\n]+") do
    -- Skip comments and empty lines
    if line:match("^%s*#") or line:match("^%s*$") then
      goto continue
    end

    -- Top-level key (word entry): "食飯:" or "ê:"
    local word = line:match("^([^%s].-):$")
    if word then
      current_word = word
      rules[current_word] = {}
      goto continue
    end

    -- Nested key-value: "  type: han"
    if current_word then
      local key, value = line:match("^%s+(%w+):%s*(.*)$")
      if key and value then
        -- Remove quotes from values like "''"
        value = value:gsub("^'(.*)'$", "%1")
        rules[current_word][key] = value
      end
    end

    ::continue::
  end

  return rules
end

-- Find the hanlo_rules.yaml file path
local function find_rules_path()
  local dirs = {}

  -- Try Rime API paths first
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
    local path = dir .. "/hanlo_rules.yaml"
    local f = io.open(path, "r")
    if f then
      f:close()
      return path
    end
  end

  return nil
end


--- Canonical word identity: the (hanlo, normalized reading) pair (PLAN 9-1D).
-- Same hanji with different readings are different words (重/tîng ≠ 重/tāng);
-- case and hyphen/space spacing are typography, not identity. Data is
-- expected to be in NFC already (the build pipeline normalizes).
-- All per-word maps (dedup, recommendation state, future wen/bai
function M.word_identity(hanlo, reading)
  local function norm(s)
    s = tostring(s or ""):lower()
    s = s:gsub("-", " ")
    return s:gsub("%s+", " "):gsub("^%s+", ""):gsub("%s+$", "")
  end

  return norm(hanlo) .. "\t" .. norm(reading)
end

-- Load and cache hanlo_rules
function M.get_hanlo_rules()
  if _hanlo_rules then
    return _hanlo_rules
  end

  local path = find_rules_path()
  if not path then
    _hanlo_rules = {}
    return _hanlo_rules
  end

  local f = io.open(path, "r")
  if not f then
    _hanlo_rules = {}
    return _hanlo_rules
  end

  local content = f:read("*all")
  f:close()

  _hanlo_rules = parse_hanlo_yaml(content)
  return _hanlo_rules
end

-- Lookup a word in hanlo_rules
-- Returns "han", "lo", or nil (default to han)
function M.get_hanlo_type(word)
  local rules = M.get_hanlo_rules()
  local entry = rules[word]
  if entry then
    return entry.type
  end
  return nil
end

-- ============================================================
-- MOE 700字推薦用字
-- ============================================================

-- Find the moe700.yaml file path
local function find_moe700_path()
  local dirs = {}
  if rime_api then
    local user_dir = rime_api.get_user_data_dir()
    if user_dir then table.insert(dirs, user_dir) end
    local shared_dir = rime_api.get_shared_data_dir()
    if shared_dir then table.insert(dirs, shared_dir) end
  end
  for _, dir in ipairs(dirs) do
    local path = dir .. "/moe700.yaml"
    local f = io.open(path, "r")
    if f then
      f:close()
      return path
    end
  end
  return nil
end

-- Parse moe700.yaml (simple YAML list: "- word" per line)
local function parse_moe700_yaml(content)
  local single = {}
  local multi = {}
  for line in content:gmatch("[^\r\n]+") do
    if line:match("^%s*#") or line:match("^%s*$") then
      goto continue
    end
    local word = line:match("^%-%s*(.+)$")
    if word then
      word = word:gsub("^'(.*)'$", "%1")
      local char_count = 0
      for _ in word:gmatch("[%z\1-\127\194-\244][\128-\191]*") do
        char_count = char_count + 1
      end
      if char_count == 1 then
        single[word] = true
      else
        table.insert(multi, word)
      end
    end
    ::continue::
  end
  return single, multi
end

-- Load and cache MOE 700 data
function M.get_moe700()
  if _moe700_single then
    return _moe700_single, _moe700_multi
  end

  local path = find_moe700_path()
  if not path then
    _moe700_single = {}
    _moe700_multi = {}
    return _moe700_single, _moe700_multi
  end

  local f = io.open(path, "r")
  if not f then
    _moe700_single = {}
    _moe700_multi = {}
    return _moe700_single, _moe700_multi
  end

  local content = f:read("*all")
  f:close()
  _moe700_single, _moe700_multi = parse_moe700_yaml(content)
  return _moe700_single, _moe700_multi
end

-- 每个候選每鍵都會查推薦用字（recommend filter）；多字詞表有幾百條，逐條 find
-- 會予每鍵慢上 10 毫秒。改成：多字詞依頭一字索引，文字內每个字頭干焦比對
-- 同頭的詞；結果再按文字快取（候選佇鍵與鍵之間大部分重複）。
local CHAR_PATTERN = "[%z\1-\127\194-\244][\128-\191]*"
local CACHE_LIMIT = 20000

local function index_by_first_char(keys)
  local index = {}
  for _, key in ipairs(keys) do
    local first = key:match("^" .. CHAR_PATTERN)
    if first then
      local bucket = index[first]
      if not bucket then
        bucket = {}
        index[first] = bucket
      end
      bucket[#bucket + 1] = key
    end
  end
  return index
end

-- Calls hit(key) for every indexed key that occurs in text (hit returns true to stop).
local function each_indexed_hit(text, index, hit)
  for pos, char in text:gmatch("()(" .. CHAR_PATTERN .. ")") do
    local bucket = index[char]
    if bucket then
      for _, key in ipairs(bucket) do
        if text:find(key, pos, true) and hit(key) then return true end
      end
    end
  end
  return false
end

local function new_cache()
  return { map = {}, n = 0 }
end

local function remember(cache, text, ...)
  if cache.n >= CACHE_LIMIT then
    cache.map = {}
    cache.n = 0
  end
  cache.n = cache.n + 1
  cache.map[text] = { ... }
  return ...
end

local _moe700_index = nil
local _moe700_cache = new_cache()

-- Check if any part of text matches MOE 700
function M.check_moe700(text)
  if not text or text == "" then return false end
  local cached = _moe700_cache.map[text]
  if cached then return cached[1] end
  local single = M.get_moe700()
  local found = false

  -- Check individual characters
  for char in text:gmatch(CHAR_PATTERN) do
    if single[char] then
      found = true
      break
    end
  end

  -- Check multi-char words
  if not found then
    if not _moe700_index then
      local _, multi = M.get_moe700()
      _moe700_index = index_by_first_char(multi)
    end
    found = each_indexed_hit(text, _moe700_index, function() return true end)
  end

  return remember(_moe700_cache, text, found)
end

-- ============================================================
-- LKK推薦用字查詢
-- ============================================================

-- Build multi-char key list from hanlo_rules (cached)
local function get_lkk_multi_keys()
  if _lkk_multi_keys then return _lkk_multi_keys end
  local rules = M.get_hanlo_rules()
  _lkk_multi_keys = {}
  for key, _ in pairs(rules) do
    local char_count = 0
    for _ in key:gmatch("[%z\1-\127\194-\244][\128-\191]*") do
      char_count = char_count + 1
    end
    if char_count > 1 then
      table.insert(_lkk_multi_keys, key)
    end
  end
  return _lkk_multi_keys
end

local _lkk_index = nil
local _lkk_cache = new_cache()

-- Check if text has LKK recommended han or lo characters
-- Returns: has_han, has_lo
function M.check_lkk_recommend(text)
  if not text or text == "" then return false, false end
  local cached = _lkk_cache.map[text]
  if cached then return cached[1], cached[2] end
  local rules = M.get_hanlo_rules()
  local has_han = false
  local has_lo = false

  -- Check individual characters
  for char in text:gmatch(CHAR_PATTERN) do
    local entry = rules[char]
    if entry then
      if entry.type == "han" then has_han = true end
      if entry.type == "lo" then has_lo = true end
    end
  end

  -- Check multi-char keys
  if not _lkk_index then
    _lkk_index = index_by_first_char(get_lkk_multi_keys())
  end
  each_indexed_hit(text, _lkk_index, function(key)
    local entry = rules[key]
    if entry then
      if entry.type == "han" then has_han = true end
      if entry.type == "lo" then has_lo = true end
    end
    return false
  end)

  return remember(_lkk_cache, text, has_han, has_lo)
end

-- ============================================================
-- Tone number → Unicode diacritics (shared utility)
-- ============================================================
local TONE_MARKS = {
  ["2"] = "\xCC\x81",  -- U+0301 combining acute accent
  ["3"] = "\xCC\x80",  -- U+0300 combining grave accent
  ["5"] = "\xCC\x82",  -- U+0302 combining circumflex
  ["7"] = "\xCC\x84",  -- U+0304 combining macron
  ["8"] = "\xCC\x8D",  -- U+030D combining vertical line above
  ["9"] = "\xCC\x86",  -- U+0306 combining breve
}

-- Add tone diacritic to a single syllable (e.g. "gua2" → "guá")
-- 教育部台羅拼音方案 tone mark placement rules:
--   Priority: a > oo > e > o
--   When i,u both present: mark the SECOND one (main vowel, not glide)
--     iu → iú (mark u), ui → uí (mark i)
--   Special: ere → mark second e (erê)
--   Syllabic nasals: mark the n of final "ng" (mn̂g, nn̄g, n̂g); bare m → m̄
local function add_tone_to_syllable(syl)
  local tone = syl:sub(-1)
  if not tone:match("[1-9]") then return syl end  -- no tone number
  local base = syl:sub(1, -2)
  local mark = TONE_MARKS[tone]
  if not mark then return base end  -- tone 1, 4: strip number, no diacritic
  local pos = base:find("oo")
  if not pos then pos = base:find("a") end
  if not pos then
    local ere = base:find("ere")
    if ere then
      pos = ere + 2  -- mark the second e in ere
    else
      pos = base:find("e")
    end
  end
  if not pos then pos = base:find("o") end
  if not pos then
    local pi = base:find("i")
    local pu = base:find("u")
    if pi and pu then
      pos = math.max(pi, pu)  -- mark the second vowel (main vowel)
    else
      pos = pi or pu
    end
  end
  if not pos then
    -- Syllabic nasals: mark the n of the final "ng" (mn̂g, nn̄g, n̂g),
    -- never the onset m; a bare syllabic m marks itself (m̄)
    local ng = base:find("ng")
    pos = ng or base:find("[mn]")
  end
  if pos then return base:sub(1, pos) .. mark .. base:sub(pos + 1) end
  return base
end

-- Convert space-separated syllables with tone numbers to
-- hyphen-joined syllables with Unicode diacritics
-- e.g. "gua2 ai3 li2" → "guá-ài-lí"
-- Light-tone marker "--" in input is preserved in output:
-- e.g. "tng2--lai5" → "tǹg--lâi"
local function format_romanization_uncached(roman)
  -- Split on "--" first to preserve light-tone boundaries
  local groups = {}
  local start = 1
  while true do
    local ds = roman:find("--", start, true)
    if ds then
      table.insert(groups, roman:sub(start, ds - 1))
      start = ds + 2
    else
      table.insert(groups, roman:sub(start))
      break
    end
  end
  -- Process each group: single-space-separated syllables joined with "-"
  local formatted = {}
  for _, group in ipairs(groups) do
    local parts = {}
    for syl in group:gmatch("[^%s]+") do
      table.insert(parts, add_tone_to_syllable(syl))
    end
    table.insert(formatted, table.concat(parts, "-"))
  end
  return table.concat(formatted, "--")
end

local _format_cache = new_cache()

function M.format_romanization(roman)
  if not roman or roman == "" then return roman end
  local cached = _format_cache.map[roman]
  if cached then return cached[1] end
  return remember(_format_cache, roman, format_romanization_uncached(roman))
end

local function add_implicit_tone(syl)
  if not syl or syl == "" or syl:match("[1-9]$") or not syl:match("^[A-Za-z]+$") then
    return syl
  end
  syl = syl:lower()
  if syl:match("[ptkh]$") then
    return syl .. "4"
  end
  return syl .. "1"
end

local function normalize_input_group(group)
  group = (group or ""):gsub("%-", " "):gsub("%s+", " "):gsub("^%s+", ""):gsub("%s+$", "")
  local syllables = {}
  for syl in group:gmatch("%S+") do
    table.insert(syllables, add_implicit_tone(syl))
  end
  return table.concat(syllables, " ")
end

-- Format the user's composing input as romanization for direct commit.
-- Unlike dictionary comments, composing input may use "-" as a syllable
-- separator and "--" as a light-tone marker.
function M.format_input_romanization(input, poj)
  if not input or input == "" then return nil end
  local trimmed = input:gsub("^%s+", ""):gsub("%s+$", "")
  if trimmed == "" then return nil end

  local groups = {}
  local start = 1
  while true do
    local marker = trimmed:find("--", start, true)
    if marker then
      table.insert(groups, normalize_input_group(trimmed:sub(start, marker - 1)))
      start = marker + 2
    else
      table.insert(groups, normalize_input_group(trimmed:sub(start)))
      break
    end
  end

  local normalized = table.concat(groups, "--")
  if normalized == "" then return nil end
  local formatted = M.format_romanization(normalized)
  if poj then
    formatted = M.poj_fix_diacritics(formatted)
  end
  return formatted
end


-- Fix POJ diphthong tone mark position after format_romanization
-- POJ rules differ from TL for certain diphthongs:
--   oa at end of syllable: mark o (goā → gōa), but oan keeps mark on a (koán)
--   oe at end of syllable: mark o (hoé → hōe)
--   ui: mark first vowel u (uī → ūi)
--   iu: no change (both TL and POJ mark u: iū → iū)
function M.poj_fix_diacritics(text)
  if not text then return text end
  -- oa + diacritic at end of syllable: before -, ⁿ (U+207F), or end of string
  -- NOT when followed by consonant coda (n, t, k, h)
  -- ⁿ is nasalization (not a coda), so oa+ⁿ is still open syllable
  text = text:gsub("([oO])a(\204[\128-\191])%-", "%1%2a-")
  text = text:gsub("([oO])a(\204[\128-\191])(\226\129\191)", "%1%2a%3")  -- before ⁿ
  text = text:gsub("([oO])a(\204[\128-\191])$", "%1%2a")
  -- oe + diacritic at end of syllable
  text = text:gsub("([oO])e(\204[\128-\191])%-", "%1%2e-")
  text = text:gsub("([oO])e(\204[\128-\191])(\226\129\191)", "%1%2e%3")  -- before ⁿ
  text = text:gsub("([oO])e(\204[\128-\191])$", "%1%2e")
  -- ui: move diacritic from i (second) to u (first)
  text = text:gsub("([uU])i(\204[\128-\191])", "%1%2i")
  -- iu: both TL and POJ mark u (second vowel), no conversion needed
  return text
end

-- ============================================================
-- Mandarin→Taiwanese mapping (hoabun_map.txt)
-- ============================================================
local _hoabun_map = nil

local function find_hoabun_map_path()
  local dirs = {}
  if rime_api then
    local user_dir = rime_api.get_user_data_dir()
    if user_dir then table.insert(dirs, user_dir) end
    local shared_dir = rime_api.get_shared_data_dir()
    if shared_dir then table.insert(dirs, shared_dir) end
  end
  for _, dir in ipairs(dirs) do
    local path = dir .. "/hoabun_map.txt"
    local f = io.open(path, "r")
    if f then
      f:close()
      return path
    end
  end
  return nil
end

-- Load and cache hoabun_map (華→台 mapping)
function M.get_hoabun_map()
  if _hoabun_map then
    return _hoabun_map
  end

  local path = find_hoabun_map_path()
  if not path then
    _hoabun_map = {}
    return _hoabun_map
  end

  local f = io.open(path, "r")
  if not f then
    _hoabun_map = {}
    return _hoabun_map
  end

  _hoabun_map = {}
  for line in f:lines() do
    local mandarin, kip = line:match("^(.+)\t(.+)$")
    if mandarin and kip then
      _hoabun_map[mandarin] = kip
    end
  end
  f:close()
  return _hoabun_map
end

-- Look up a Mandarin word → Taiwanese TL code
function M.hoabun_to_tl(word)
  local map = M.get_hoabun_map()
  return map[word]
end

-- ============================================================
-- Homograph hints (homograph_hints.txt: hanzi<TAB>numeric TL<TAB>文白<TAB>例詞)
-- ============================================================
local _homograph_hints = nil

-- Returns { ["作"] = { {code="tsoh4", tag="白", ex="種作、作田"}, {code="tsok4", ...} } },
-- readings in file order (strongest first); empty table when the data file
-- is missing (the homograph filter then passes through).
function M.get_homograph_hints()
  if _homograph_hints then
    return _homograph_hints
  end
  _homograph_hints = {}
  local dirs = {}
  if rime_api then
    local user_dir = rime_api.get_user_data_dir()
    if user_dir then table.insert(dirs, user_dir) end
    local shared_dir = rime_api.get_shared_data_dir()
    if shared_dir then table.insert(dirs, shared_dir) end
  end
  for _, dir in ipairs(dirs) do
    local f = io.open(dir .. "/homograph_hints.txt", "r")
    if f then
      for line in f:lines() do
        local han, code, tag, ex = line:match("^([^\t]+)\t([^\t]+)\t([^\t]*)\t([^\t]*)$")
        if han then
          local list = _homograph_hints[han] or {}
          list[#list + 1] = { code = code, tag = tag, ex = ex }
          _homograph_hints[han] = list
        end
      end
      f:close()
      break
    end
  end
  return _homograph_hints
end

-- ============================================================
-- Shared commit utilities
-- ============================================================

-- Tone-marked i before ng/k (í→é …): hanlo candidate text arrives with
-- precomposed (NFC) diacritics, so ing/ik must also match marked i.
local MARKED_I_TO_E = {
  { "\195\173", "\195\169" }, { "\195\172", "\195\168" }, { "\195\174", "\195\170" },  -- í ì î
  { "\196\171", "\196\147" }, { "\196\173", "\196\149" },                            -- ī ĭ
  { "\195\141", "\195\137" }, { "\195\140", "\195\136" }, { "\195\142", "\195\138" },  -- Í Ì Î
  { "\196\170", "\196\146" }, { "\196\172", "\196\148" },                            -- Ī Ĭ
  { "i", "e" }, { "I", "E" },
}

-- 每个候選每鍵都會轉 POJ（filter／roman_mode／lighttone），12 對 × 8 gsub 佔去
-- 每鍵大半 Lua 時間。pattern 先組好；文字內底無這个字，就免掃（結果仝款）。
local I_TO_E_RULES = {}
for _, pair in ipairs(MARKED_I_TO_E) do
  local from, to = pair[1], pair[2]
  I_TO_E_RULES[#I_TO_E_RULES + 1] = {
    from = from,
    { from .. "(\204[\128-\191])ng([^a-z])", to .. "%1ng%2" },
    { from .. "(\204[\128-\191])ng$", to .. "%1ng" },
    { from .. "(\204[\128-\191])k([^a-z])", to .. "%1k%2" },
    { from .. "(\204[\128-\191])k$", to .. "%1k" },
    -- bare or precomposed i
    { from .. "ng([^a-z])", to .. "ng%1" },
    { from .. "ng$", to .. "ng" },
    { from .. "k([^a-z])", to .. "k%1" },
    { from .. "k$", to .. "k" },
  }
end

local function i_to_e_before_ng_k(text)
  if not (text:find("k", 1, true) or text:find("ng", 1, true)) then
    return text
  end
  for _, rule in ipairs(I_TO_E_RULES) do
    if text:find(rule.from, 1, true) then
      for _, step in ipairs(rule) do
        text = text:gsub(step[1], step[2])
      end
    end
  end
  return text
end

-- TL → POJ conversion (case-preserving for a capitalized first letter)
local function tl_to_poj_uncached(tl_text)
  if not tl_text or tl_text == "" then
    return tl_text
  end
  local result = tl_text
  result = result:gsub("Tsh", "Chh")
  result = result:gsub("tsh", "chh")
  result = result:gsub("Ts", "Ch")
  result = result:gsub("ts", "ch")
  result = i_to_e_before_ng_k(result)
  -- POJ special characters
  -- nn → ⁿ only when NOT followed by g or combining diacritics
  -- (nng is syllabic nasal; combining marks \xCC/\xCD mean the n carries a tone)
  result = result:gsub("nn([^g\204\205])", "\226\129\191%1")    -- nn → ⁿ (U+207F) before non-g
  result = result:gsub("nn$", "\226\129\191")                    -- nn → ⁿ at end of string
  result = result:gsub("([oO])(\204[\128-\191])o", "%1%2\205\152")  -- ó+o → ó͘ (with tone diacritic)
  result = result:gsub("([oO])o", "%1\205\152")                 -- oo → o͘ (U+0358)
  result = result:gsub("Ua", "Oa")
  result = result:gsub("ua", "oa")
  result = result:gsub("Ue", "Oe")
  result = result:gsub("ue", "oe")
  return result
end

local _poj_cache = {}
local _poj_cache_n = 0

function M.tl_to_poj(tl_text)
  if not tl_text or tl_text == "" then
    return tl_text
  end
  local cached = _poj_cache[tl_text]
  if cached then return cached end
  local result = tl_to_poj_uncached(tl_text)
  if _poj_cache_n >= CACHE_LIMIT then
    _poj_cache = {}
    _poj_cache_n = 0
  end
  _poj_cache[tl_text] = result
  _poj_cache_n = _poj_cache_n + 1
  return result
end

-- Capitalize the first letter of romanization text
function M.capitalize_first(text)
  if not text or text == "" then return text end
  local first = text:sub(1, 1)
  if first:match("[a-z]") then
    return first:upper() .. text:sub(2)
  end
  return text
end

-- 手動漢羅 assembly: append one confirmed segment to the mixed output.
-- `hanzi_bytes` tracks the segment's length in the composition's commit
-- text (hanzi form) so the final Space can strip the confirmed prefix;
-- `text` is what actually gets output (hanzi, or romanization when the
-- segment was marked with backslash). Hanzi+hanzi join without a space;
-- any roman segment joins with a space (LKK 漢羅 convention).
function M.mix_append(state, hanzi_bytes, text, is_roman)
  if state.mix_output then
    local sep = (state.mix_last_han and not is_roman) and "" or " "
    state.mix_output = state.mix_output .. sep .. text
  else
    state.mix_output = text
  end
  state.mix_last_han = not is_roman
  state.mix_bytes = (state.mix_bytes or 0) + hanzi_bytes
end

-- Count UTF-8 characters (not bytes)
function M.utf8_len(s)
  if not s or s == "" then return 0 end
  local count = 0
  for _ in s:gmatch("[%z\1-\127\194-\244][\128-\191]*") do
    count = count + 1
  end
  return count
end


-- Wordlist for whole-sentence romanization word boundaries (generated by
-- the build pipeline as phah_taibun.wordlist: "word\tcode|code...").
-- Loaded lazily as one large string; lookups use anchored substring find.
local _wordlist_data = nil

function M.wordlist_codes(word)
  if _wordlist_data == false then return nil end
  if _wordlist_data == nil then
    local dirs = {}
    if rime_api then
      local user_dir = rime_api.get_user_data_dir()
      if user_dir then table.insert(dirs, user_dir) end
      local shared_dir = rime_api.get_shared_data_dir()
      if shared_dir then table.insert(dirs, shared_dir) end
    end
    for _, dir in ipairs(dirs) do
      local f = io.open(dir .. "/phah_taibun.wordlist", "r")
      if f then
        _wordlist_data = "\n" .. f:read("*a")
        f:close()
        break
      end
    end
    if _wordlist_data == nil then
      _wordlist_data = false
      return nil
    end
  end
  local i = _wordlist_data:find("\n" .. word .. "\t", 1, true)
  if not i then return nil end
  local j = _wordlist_data:find("\n", i + 1, true)
  local line = _wordlist_data:sub(i + 1, j and j - 1 or -2)
  return line:match("\t(.+)$")
end

-- Typed key → TL spelling: mirrors the speller algebra's spelling
-- systems (POJ ch/chh, eng/ek, oa/oe, ou; Telex z/zh).
local function tl_spelling(letters)
  local s = letters:lower()
  s = s:gsub("^chh", "tsh"):gsub("^ch", "ts"):gsub("^zh", "tsh"):gsub("^z", "ts")
  s = s:gsub("eng$", "ing"):gsub("ek$", "ik")
  s = s:gsub("oa", "ua"):gsub("oe", "ue"):gsub("ou", "oo")
  return s
end

-- The speller's fuzzy folds (j/l, nng/ng, dropped final h).
local function fuzzy_shape(s)
  return (s:gsub("^j", "l"):gsub("nng", "ng"):gsub("h$", ""))
end

-- How well a typed token (TL/POJ/Telex, tone digit optional) spells a
-- dictionary syllable ("tsiah8"): 2 = same spelling, 1 = only through a
-- fuzzy fold, 0 = no. A typed tone must match.
local function typed_match_level(token, syl)
  if token == syl then return 2 end
  local t_base, t_tone = token:match("^([A-Za-z]+)([1-9]?)$")
  local d_base, d_tone = syl:match("^([a-z]+)([1-9])$")
  if not t_base or not d_base then return 0 end
  if t_tone ~= "" and t_tone ~= d_tone then return 0 end
  local typed = tl_spelling(t_base)
  if typed == d_base then return 2 end
  if fuzzy_shape(typed) == fuzzy_shape(d_base) then return 1 end
  return 0
end

-- Whole-sentence romanization segmented into dictionary words via the
-- generated wordlist (rev/memory multi-syllable lookups are not
-- functional on current librime-lua). Greedy longest Hanzi span whose
-- reading the typed syllables spell wins. Within a span a reading spelled
-- exactly as typed beats one reached only through a fuzzy fold (li → lī,
-- not a heavier jī); among equals the heaviest (listed first) wins, so
-- toneless keys get the dictionary's leading tone. A character with no
-- matching reading keeps the typed key.
function M.format_sentence_romanization(text, preedit_raw, poj)
  if not text or text == "" or not preedit_raw or preedit_raw == "" then
    return nil
  end
  -- syllables: the preedit keeps the typed separators (space, ' and -)
  local tokens = {}
  for t in preedit_raw:gmatch("[^%s'%-]+") do
    table.insert(tokens, t)
  end
  if #tokens < 2 then return nil end

  local runes = {}
  for r in text:gmatch("[%z\1-\127\194-\244][\128-\191]*") do
    table.insert(runes, r)
  end
  if #runes == 0 then return nil end

  local words = {}
  local i, j = 1, 1
  while i <= #tokens do
    local matched_code = nil
    local matched_runes = 0
    local matched_syls = 0
    local max_span = math.min(8, #runes - j + 1)
    for k = max_span, 1, -1 do
      local sub = table.concat(runes, "", j, j + k - 1)
      local code = M.wordlist_codes(sub)
      if code and code ~= "" then
        local best = nil
        local best_n = 0
        local best_level = 0
        -- readings are "|"-separated, heaviest first; the first exact
        -- spelling wins, else the first fuzzy one
        for reading in code:gmatch("[^|]+") do
          local csyl = {}
          for syl in reading:gmatch("%S+") do
            table.insert(csyl, syl)
          end
          local n = #csyl
          if n == k and i + n - 1 <= #tokens then
            local level = 2
            for x = 1, n do
              level = math.min(level, typed_match_level(tokens[i + x - 1], csyl[x]))
              if level == 0 then break end
            end
            if level > best_level then
              best = table.concat(csyl, " ")
              best_n = n
              best_level = level
              if level == 2 then break end
            end
          end
        end
        if best then
          matched_code = best
          matched_runes = k
          matched_syls = best_n
          break
        end
      end
    end
    if matched_code then
      table.insert(words, matched_code)
      i = i + matched_syls
      j = j + matched_runes
    else
      table.insert(words, tokens[i])
      i = i + 1
      if j <= #runes then
        j = j + 1
      end
    end
  end

  local formatted = {}
  for _, word in ipairs(words) do
    local w = word
    if poj then
      w = M.tl_to_poj(w)
    end
    local f = M.format_romanization(w)
    if poj then
      f = M.poj_fix_diacritics(f)
    end
    table.insert(formatted, f)
  end
  return table.concat(formatted, " ")
end

-- Extract romanization from candidate's comment
-- Handles both simple [roman] and lookup-modified [TL:roman POJ:roman] formats
-- context: Rime context object (for reading poj_mode option)
function M.extract_roman(cand, context)
  if not cand then return nil end
  local comment = cand.comment or ""
  local content = comment:match("%[(.-)%]")
  if not content or content == "" then return nil end

  local poj = context and context:get_option("poj_mode")

  -- Handle dual annotation format from phah_taibun_lookup:
  -- [TL:gua2 ai li POJ:goa2 ai li]
  local tl_part = content:match("TL:(.-)%s+POJ:")
  local poj_part = content:match("POJ:(.+)")
  if tl_part and poj_part then
    local raw = poj and poj_part or tl_part
    return M.format_romanization(raw)
  end

  -- Simple format: [gua2 ai li]
  -- Comments rewritten by the filter already carry formatted diacritic
  -- romanization; pass those through untouched.
  local raw = content
  if raw:match("[\128-\255]") then
    return raw
  end
  if poj then
    raw = M.tl_to_poj(raw)
  end
  local result = M.format_romanization(raw)
  if poj then
    result = M.poj_fix_diacritics(result)
  end
  return result
end

-- ============================================================
-- Formatted (diacritic) romanization → numbered TL, used to recover
-- input codes from comments the display filter already rewrote
-- (" [tang7]" -> " [tāng]").
-- ============================================================
local TONE_MARK_NUMBERS = {
  ["\204\129"] = "2",  -- U+0301 combining acute
  ["\204\128"] = "3",  -- U+0300 combining grave
  ["\204\130"] = "5",  -- U+0302 combining circumflex
  ["\204\132"] = "7",  -- U+0304 combining macron
  ["\204\141"] = "8",  -- U+030D combining vertical line above
  ["\204\134"] = "9",  -- U+0306 combining breve
}
local POJ_HORN = "\205\152"      -- U+0358 (o͘)
local POJ_NASAL = "\226\129\191" -- U+207F (ⁿ)

-- Precomposed (NFC) vowels with tone marks → { base, tone }. The
-- display pipeline emits decomposed base + combining mark, but text
-- from other sources may arrive NFC; normalize both byte forms so the
-- recovered reading never splits on it.
local PRECOMPOSED_MARKS = {
  ["\195\161"] = { "a", "2" }, -- á
  ["\195\160"] = { "a", "3" }, -- à
  ["\195\162"] = { "a", "5" }, -- â
  ["\196\129"] = { "a", "7" }, -- ā
  ["\196\131"] = { "a", "9" }, -- ă
  ["\195\169"] = { "e", "2" }, -- é
  ["\195\168"] = { "e", "3" }, -- è
  ["\195\170"] = { "e", "5" }, -- ê
  ["\196\147"] = { "e", "7" }, -- ē
  ["\196\149"] = { "e", "9" }, -- ĕ
  ["\195\173"] = { "i", "2" }, -- í
  ["\195\172"] = { "i", "3" }, -- ì
  ["\195\174"] = { "i", "5" }, -- î
  ["\196\171"] = { "i", "7" }, -- ī
  ["\196\173"] = { "i", "9" }, -- ĭ
  ["\195\179"] = { "o", "2" }, -- ó
  ["\195\178"] = { "o", "3" }, -- ò
  ["\195\180"] = { "o", "5" }, -- ô
  ["\197\141"] = { "o", "7" }, -- ō
  ["\197\143"] = { "o", "9" }, -- ŏ
  ["\195\186"] = { "u", "2" }, -- ú
  ["\195\185"] = { "u", "3" }, -- ù
  ["\195\187"] = { "u", "5" }, -- û
  ["\197\171"] = { "u", "7" }, -- ū
  ["\197\173"] = { "u", "9" }, -- ŭ
}

-- One display syllable → one numbered TL syllable. The tone comes from
-- the trailing digit if present, else from whichever tone mark the
-- syllable carries (mark placement is irrelevant for recovery);
-- unmarked syllables end in p/t/k/h (tone 4) or are tone 1. POJ
-- letterforms map back to TL. Returns nil for non-romanization content.
local function display_syllable_to_numbered(syl)
  local tone = syl:match("([1-9])$")
  if tone then
    syl = syl:sub(1, -2)
  end
  -- NFC precomposed vowels → base letter + tone
  for chars, info in pairs(PRECOMPOSED_MARKS) do
    if syl:find(chars, 1, true) then
      if not tone then
        tone = info[2]
      end
      syl = syl:gsub(chars, info[1])
    end
  end
  -- POJ o͘ (horn after an optional tone mark) is TL "oo"; ⁿ is "nn".
  syl = syl:gsub(POJ_HORN, "o")
  syl = syl:gsub(POJ_NASAL, "nn")
  if not tone then
    for mark, num in pairs(TONE_MARK_NUMBERS) do
      if syl:find(mark, 1, true) then
        tone = num
        break
      end
    end
  end
  syl = syl:gsub("\204[\128-\143]", "") -- combining diacritics U+0300–U+030F
  syl = syl:lower()
  -- POJ → TL letterforms (order matters: chh before ch)
  syl = syl:gsub("chh", "tsh")
  syl = syl:gsub("ch", "ts")
  syl = syl:gsub("eng", "ing")
  syl = syl:gsub("ek", "ik")
  syl = syl:gsub("oa", "ua")
  syl = syl:gsub("oe", "ue")
  if not syl:match("^[a-z]+$") then return nil end
  if tone then return syl .. tone end
  if syl:match("[ptkh]$") then return syl .. "4" end
  return syl .. "1"
end

local function numbered_from_display(text)
  local out = {}
  for syl in text:gmatch("[^%s%-]+") do
    local numbered = display_syllable_to_numbered(syl)
    if not numbered then return nil end
    table.insert(out, numbered)
  end
  if #out == 0 then return nil end
  return table.concat(out, "-")
end

-- Raw numbered code from a candidate comment, for speller feed-back
-- (push_input) and learning. Unlike extract_roman this never returns
-- diacritics: [tang7] -> "tang7"; [TL:tang7 POJ:...] -> "tang7";
-- comments rewritten to formatted form are recovered back to numbered
-- TL (" [tāng]" -> "tang7", POJ display included) so downstream code
-- sees one canonical reading; comments with no recoverable reading
-- (sentence compositions, symbols, help text) yield nil.
function M.extract_raw_code(cand)
  if not cand then return nil end
  local content = (cand.comment or ""):match("%[(.-)%]")
  if not content or content == "" then return nil end
  local tl = content:match("^TL:(%S+)")
  if tl then
    if tl:match("^[a-z0-9%-']+$") then return tl end
    return numbered_from_display(tl)
  end
  if content:match("^[a-z0-9%-']+$") then return content end
  return numbered_from_display(content)
end

-- Commit candidate as romanization with auto-capitalization
-- engine: Rime engine object
-- context: Rime context object
-- cand: candidate object
-- state: shared state table (from get_shared_state())
-- Returns: committed text (for homophone tracking)
function M.commit_with_roman(engine, context, cand, state)
  local roman = M.extract_roman(cand, context, engine)
  if not roman and context then
    -- Sentence-composed candidates carry no comment romanization; the
    -- reading is the segmented preedit (same fallback as phah_taibun_commit).
    local preedit = context:get_script_text()
    if preedit ~= "" then
      roman = M.format_sentence_romanization(
        cand.text, preedit, context:get_option("poj_mode"))
    end
  end
  if not roman then return nil end
  if state.capitalize_next then
    roman = M.capitalize_first(roman)
  end
  engine:commit_text(roman)
  state.capitalize_next = false
  return roman
end

-- ============================================================
-- Shared state for cross-processor communication
-- ============================================================
local _shared_state = {
  capitalize_next = true,
  last_text = nil,
  last_code = nil,
}

function M.get_shared_state()
  return _shared_state
end

return M
