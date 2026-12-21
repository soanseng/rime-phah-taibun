-- phah_taibun_data.lua
-- Centralized data loader for hanlo_rules
-- Caches loaded data globally to avoid repeated I/O

local M = {}

-- Global cache
local _hanlo_types = nil   -- word -> "han"|"lo"; the parsed entries are not kept (heap)
local ensure_hanlo        -- forward declaration, defined after the LKK locals
local _moe700_single = nil   -- set of single-char MOE 700 words
local _moe700_multi = nil    -- list of multi-char MOE 700 words
local _moe700_multi_set = nil -- set of multi-char MOE 700 words
local _lkk_lo_kips = nil     -- set of normalized numeric kip of lo rules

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

-- Lookup a word in hanlo_rules
-- Returns "han", "lo", or nil (default to han)
function M.get_hanlo_type(word)
  ensure_hanlo()
  return _hanlo_types[word]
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

local CACHE_LIMIT = 20000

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

-- Is the whole text one MOE 700 word? Word identity, not containment:
-- 氣油 is not 氣, 汽油費 is not 汽油.
function M.check_moe700(text)
  if not text or text == "" then return false end
  local single, multi = M.get_moe700()
  if single[text] then return true end
  if not _moe700_multi_set then
    _moe700_multi_set = {}
    for _, word in ipairs(multi) do _moe700_multi_set[word] = true end
  end
  return _moe700_multi_set[text] == true
end

-- ============================================================
-- LKK推薦用字查詢
-- ============================================================

local function has_cjk(text)
  return text:find("[\227-\233][\128-\191][\128-\191]") ~= nil
    or text:find("[\240-\244][\128-\191][\128-\191][\128-\191]") ~= nil
end

local function normalize_kip(s)
  s = s:lower():gsub("%-", " "):gsub("%s+", " "):gsub("^ ", ""):gsub(" $", "")
  return s
end

-- Normalized numeric `kip` of every lo rule ("e5", "gua2"); kips written
-- with diacritics or notes cannot equal a numbered reading and are skipped.
local function get_lkk_lo_kips()
  ensure_hanlo()
  return _lkk_lo_kips
end

-- Is this candidate an LKK recommended word? Word identity: the whole text
-- equals an LKK key (han ◆ / lo ★), or romanized text whose numbered
-- `reading` equals a lo rule's kip (the lo word in either spelling system).
-- Containment never counts: 到受 is not 到, khuánn is not `hu`.
-- Returns: has_han, has_lo
function M.check_lkk_recommend(text, reading)
  if not text or text == "" then return false, false end
  ensure_hanlo()
  local htype = _hanlo_types[text]
  if htype then
    return htype == "han", htype == "lo"
  end
  if reading and reading ~= "" and not has_cjk(text)
    and get_lkk_lo_kips()[normalize_kip(reading)] then
    return false, true
  end
  return false, false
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

-- Typed key → TL spelling: mirrors the speller algebra's spelling
-- systems (POJ ch/chh, eng/ek, oa/oe, ou; Telex z/zh).
local function tl_spelling(letters)
  local s = letters:lower()
  s = s:gsub("^chh", "tsh"):gsub("^ch", "ts"):gsub("^zh", "tsh"):gsub("^z", "ts")
  s = s:gsub("eng$", "ing"):gsub("ek$", "ik")
  s = s:gsub("oa", "ua"):gsub("oe", "ue"):gsub("ou", "oo")
  return s
end

-- A typed syllable (TL, POJ or Telex letters + optional tone digit) in TL
-- spelling, so the Return path writes the orthography of the typed system:
-- POJ goa2 is TL gua2, Telex zit8 is tsit8. A typed capital stays capital.
local function typed_to_tl(syl)
  local letters, tone = syl:match("^([A-Za-z]+)([1-9]?)$")
  if not letters then return syl end
  local tl = tl_spelling(letters)
  if letters:match("^%u") then tl = tl:sub(1, 1):upper() .. tl:sub(2) end
  return tl .. tone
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
    table.insert(syllables, add_implicit_tone(typed_to_tl(syl)))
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
  if poj then normalized = M.tl_to_poj(normalized) end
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
-- Kept as one string and searched with an anchored plain find: parsed into a
-- table the 67k lines cost 9 MB of live Lua heap, and librime-lua walks the
-- whole heap on every key (~1.4 ms per MB, measured).
local _hoabun_data = nil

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

-- Look up a Mandarin word → Taiwanese TL code
function M.hoabun_to_tl(word)
  if _hoabun_data == nil then
    _hoabun_data = false
    local path = find_hoabun_map_path()
    local f = path and io.open(path, "r")
    if f then
      _hoabun_data = "\n" .. f:read("*a") .. "\n"
      f:close()
    end
  end
  if not _hoabun_data or not word or word == "" then return nil end
  local i, j = _hoabun_data:find("\n" .. word .. "\t", 1, true)
  if not i then return nil end
  local k = _hoabun_data:find("\n", j + 1, true)
  local kip = _hoabun_data:sub(j + 1, k - 1)
  return kip ~= "" and kip or nil
end

-- ============================================================
-- Homograph hints (homograph_hints.txt: hanzi<TAB>numeric TL<TAB>文白<TAB>例詞)
-- ============================================================
local _homograph_hints = nil

-- Returns { ["作"] = { {code="tsoh4", tag="白", ex="種作、作田"}, {code="tsok4", ...} } },
-- readings in file order (strongest first); empty table when the data file
-- is missing (the homograph filter then passes through).
--
-- 資料檔 3,600 行，全部拆做表約佔 0.9 MB 活佇 Lua 堆：垃圾回收每回愛走過伊，
-- 每鍵約 +1.7 毫秒，煞連無用著嘛愛付。所以只留原文一个字串，查著才拆該字的
-- 幾行（__index），結果記起來（有上限）。
local HINT_MEMO_LIMIT = 4096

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
      local raw = f:read("a")
      f:close()
      local text = "\n" .. raw:gsub("\r", "")
      local memo, memo_n = {}, 0
      setmetatable(_homograph_hints, {
        __index = function(_, han)
          if type(han) ~= "string" or han == "" or han:find("[\t\n]") then return nil end
          local hit = memo[han]
          if hit ~= nil then return hit or nil end
          local list
          local needle = "\n" .. han .. "\t"
          local pos = 1
          while true do
            local s_, e_ = text:find(needle, pos, true)
            if not s_ then break end
            local eol = text:find("\n", e_, true) or (#text + 1)
            local line = text:sub(s_ + 1, eol - 1)
            local h, code, tag, ex = line:match("^([^\t]+)\t([^\t]+)\t([^\t]*)\t([^\t]*)$")
            if h == han then
              list = list or {}
              list[#list + 1] = { code = code, tag = tag, ex = ex }
            end
            pos = eol
          end
          if memo_n >= HINT_MEMO_LIMIT then memo, memo_n = {}, 0 end
          memo[han] = list or false
          memo_n = memo_n + 1
          return list
        end,
      })
      -- 非空表（next 毋是 nil），予 phah_taibun_homograph 知影有資料。
      rawset(_homograph_hints, "\0lazy", true)
      return _homograph_hints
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

-- Precomposed (NFC) tone-marked a / e and o: the plain ua/ue/oo rules do not
-- see through the single-codepoint form ("tshuā" is u + ā, not u + a).
local PRECOMPOSED_A_E = {
  "\195\161", "\195\160", "\195\162", "\196\129", "\196\131", "\199\142",  -- á à â ā ă ǎ
  "\195\169", "\195\168", "\195\170", "\196\147", "\196\149", "\196\155",  -- é è ê ē ĕ ě
}
local PRECOMPOSED_O = {
  "\195\179", "\195\178", "\195\180", "\197\141", "\197\143", "\199\146",  -- ó ò ô ō ŏ ǒ
  "\195\147", "\195\146", "\195\148", "\197\140", "\197\142",              -- Ó Ò Ô Ō Ŏ
}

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
  for _, vowel in ipairs(PRECOMPOSED_A_E) do
    result = result:gsub("u" .. vowel, "o" .. vowel)
    result = result:gsub("U" .. vowel, "O" .. vowel)
  end
  for _, o in ipairs(PRECOMPOSED_O) do
    result = result:gsub(o .. "o", o .. "\205\152")
  end
  return result
end

-- Latin letters of a romanization: ASCII, Latin-1/Extended, combining marks
-- (tone marks, o͘), ⁿ and Latin Extended Additional.
local function is_latin_cp(cp)
  return (cp >= 65 and cp <= 90) or (cp >= 97 and cp <= 122)
    or (cp >= 0xC0 and cp <= 0x24F) or (cp >= 0x300 and cp <= 0x36F)
    or cp == 0x207F or (cp >= 0x1E00 and cp <= 0x1EFF)
end

-- A mixed Han + Latin dictionary entry (無偌tsē, 四界chhit-thô) written in the
-- other spelling system: respell each Latin run from the entry's own reading
-- (`raw_roman`, numbered TL) in the requested system. Han characters take one
-- syllable each and a Latin run as many as it has hyphen-separated parts;
-- returns nil when the text is not such a mix or does not line up with the
-- reading (nothing is guessed).
function M.respell_mixed(text, raw_roman, poj)
  if not text or text == "" or not raw_roman or raw_roman == "" then return nil end
  local syllables = {}
  for syl in raw_roman:gmatch("[^%s%-]+") do
    if not syl:match("^[A-Za-z]+[1-9]$") then return nil end
    syllables[#syllables + 1] = syl
  end

  local units, run, has_han, has_latin = {}, nil, false, false
  local function close_run()
    if run then
      units[#units + 1] = { run = table.concat(run) }
      run = nil
    end
  end
  local chars = {}
  for ch in text:gmatch("[%z\1-\127\194-\244][\128-\191]*") do chars[#chars + 1] = ch end
  for idx, ch in ipairs(chars) do
    local cp = utf8.codepoint(ch)
    if is_latin_cp(cp) then
      run = run or {}
      run[#run + 1] = ch
      has_latin = true
    elseif ch == "-" and run and chars[idx + 1] and is_latin_cp(utf8.codepoint(chars[idx + 1])) then
      run[#run + 1] = ch
    elseif cp >= 0x3400 then
      close_run()
      units[#units + 1] = { han = ch }
      has_han = true
    else
      return nil
    end
  end
  close_run()
  if not (has_han and has_latin) then return nil end

  local pos, out = 1, {}
  for _, unit in ipairs(units) do
    if unit.han then
      out[#out + 1] = unit.han
      pos = pos + 1
    else
      local parts = 0
      for part in unit.run:gmatch("[^%-]+") do parts = parts + 1 end
      if pos + parts - 1 > #syllables then return nil end
      local slice = table.concat(syllables, " ", pos, pos + parts - 1)
      if poj then slice = M.tl_to_poj(slice) end
      local spelled = M.format_romanization(slice)
      if poj then spelled = M.poj_fix_diacritics(spelled) end
      if unit.run:match("^%u") then spelled = M.capitalize_first(spelled) end
      -- Already in this system: keep the entry's own bytes (NFC stays NFC).
      if M.decompose_tone_marks(unit.run) == spelled then spelled = unit.run end
      out[#out + 1] = spelled
      pos = pos + parts
    end
  end
  if pos - 1 ~= #syllables then return nil end
  return table.concat(out)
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

-- Is a generated wordlist deployed? (Lets callers tell "word absent from
-- the dictionary" from "no list to ask".)
function M.has_wordlist()
  M.wordlist_codes("")
  return _wordlist_data ~= false
end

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

-- ============================================================
-- LKK 漢羅第一 (maintainer, 2026-12-19): a word LKK writes in romanization
-- (beh, m̄-koh, ê) is written so even when the engine composed its hanzi.
-- hanlo_rules.yaml lists, per lo rule, the hanzi spellings of the SAME word
-- (`hanji: beh4=欲/要`); homophones are never listed, so 賣 (be7) stays.
-- Scope `char` rewrites the hanzi inside any word too (新的 → 新ê).
-- `keep: 毋免=m7-bian2/…` lists 教典 words (hanzi + reading) holding an LKK
-- word: they stay whole.
-- ============================================================
local _lkk_words = nil  -- "漢字\tkey" → true (key: space-joined numeric TL)
local _lkk_chars = nil  -- same, for scope: char
local _lkk_any = nil    -- every hanzi char that starts a listed spelling
local _lkk_keep = nil   -- "漢字\tkey" of 教典 words that keep their hanzi
local _lkk_keep_max = 1 -- longest kept word, in chars

-- One pass over hanlo_rules.yaml builds every derived lookup (type map, lo
-- kips, LKK spellings) and drops the entries: 873 entry tables would stay
-- ~0.35 MB of live Lua heap, walked on every key.
function ensure_hanlo()
  if _hanlo_types then return end
  _hanlo_types, _lkk_lo_kips = {}, {}
  _lkk_words, _lkk_chars, _lkk_any, _lkk_keep = {}, {}, {}, {}
  local path = find_rules_path()
  local f = path and io.open(path, "r")
  if not f then return end
  local content = f:read("*all")
  f:close()
  local rules = parse_hanlo_yaml(content)
  for text, rule in pairs(rules) do
    _hanlo_types[text] = rule.type
    local kip = rule.type == "lo" and rule.kip
    if kip and kip:match("^[a-z0-9 %-]+$") and kip:find("%d") then
      _lkk_lo_kips[normalize_kip(kip)] = true
    end
    if rule.type == "lo" and rule.keep then
      for word, key in rule.keep:gmatch("([^/=]+)=([^/]+)") do
        _lkk_keep[word .. "\t" .. key:gsub("%-", " ")] = true
        _lkk_keep_max = math.max(_lkk_keep_max, M.utf8_len(word))
      end
    end
    if rule.type == "lo" and rule.hanji then
      local target = rule.scope == "char" and _lkk_chars or _lkk_words
      -- Lua 5.5 for-loop variables are read-only: assigning `key` fails to
      -- compile and the whole module (every Lua feature) silently drops out.
      for code, spellings in rule.hanji:gmatch("([^;=]+)=([^;]+)") do
        local key = code:gsub("%-", " ")
        for han in spellings:gmatch("[^/]+") do
          target[han .. "\t" .. key] = true
          _lkk_any[han:match("^[%z\1-\127\194-\244][\128-\191]*")] = true
        end
      end
    end
  end
end

local function is_han_cp(cp)
  return (cp >= 0x3400 and cp <= 0x9FFF) or (cp >= 0xF900 and cp <= 0xFAFF)
      or (cp >= 0x20000 and cp <= 0x3FFFF)
end

local function is_roman_cp(cp)
  return (cp >= 0x41 and cp <= 0x5A) or (cp >= 0x61 and cp <= 0x7A)
      or (cp >= 0xC0 and cp <= 0x24F) or (cp >= 0x300 and cp <= 0x36F)
      or (cp >= 0x1E00 and cp <= 0x1EFF) or cp == 0x207F
end

-- Split a candidate into syllable units aligned with its reading: each
-- hanzi and each roman run is one unit; "-" stays as a literal separator.
-- Returns units ({text, han, sep_before}) and syllables, or nil when the
-- text and the reading do not line up one to one.
local function lkk_units(text, raw_roman)
  local syls = {}
  for syl in raw_roman:gmatch("[^%s%-]+") do table.insert(syls, syl) end
  local units = {}
  local sep = ""
  for ch in text:gmatch("[%z\1-\127\194-\244][\128-\191]*") do
    local cp = utf8.codepoint(ch)
    local last = units[#units]
    if ch == "-" then
      sep = sep .. ch
    elseif is_han_cp(cp) then
      table.insert(units, { text = ch, han = true, sep = sep })
      sep = ""
    elseif is_roman_cp(cp) then
      if last and not last.han and sep == "" then
        last.text = last.text .. ch
      else
        table.insert(units, { text = ch, han = false, sep = sep })
        sep = ""
      end
    else
      return nil
    end
  end
  if sep ~= "" or #units ~= #syls then return nil end
  return units, syls
end

-- Roman form of a numeric TL reading, the same string a dictionary roman
-- entry formats to (m7 koh4 → m̄-koh), so the menu's uniquifier merges them.
local function lkk_roman(syls, i, n)
  return M.format_romanization(table.concat(syls, " ", i, i + n - 1))
end

-- The whole candidate is one listed LKK word → its roman form, else nil.
function M.lkk_whole_word(text, raw_roman)
  if not text or text == "" or not raw_roman or raw_roman == "" then return nil end
  ensure_hanlo()
  local units, syls = lkk_units(text, raw_roman)
  if not units then return nil end
  for _, u in ipairs(units) do
    if not u.han or u.sep ~= "" then return nil end
  end
  if _lkk_words[text:gsub("%-", "") .. "\t" .. table.concat(syls, " ")] then
    return lkk_roman(syls, 1, #syls)
  end
  return nil
end

-- Rewrite the LKK roman words of a composed candidate (TL, diacritics);
-- nil when nothing changes. Spans are matched greedily, longest first,
-- against listed LKK spellings (at the aligned reading) and kept 教典 words;
-- a hanzi inside a kept word only changes when its scope is `char`. (The
-- wordlist is no guide here: it also holds corpus bigrams like 我欲.) Two
-- roman words side by side get a space; hanzi and roman join directly.
function M.lkk_romanize(text, raw_roman)
  if not text or text == "" or not raw_roman or raw_roman == "" then return nil end
  ensure_hanlo()
  local hit = false
  for ch in text:gmatch("[\240-\244][\128-\191]*") do
    if _lkk_any[ch] then hit = true break end
  end
  if not hit then
    for ch in text:gmatch("[\227-\233][\128-\191][\128-\191]") do
      if _lkk_any[ch] then hit = true break end
    end
  end
  if not hit then return nil end
  local units, syls = lkk_units(text, raw_roman)
  if not units then return nil end

  local out = {}  -- per unit: replacement text (or false = keep)
  local i = 1
  while i <= #units do
    if not units[i].han then
      i = i + 1
    else
      -- extent of this hanzi run (stops at roman units and "-" separators)
      local last = i
      while last < #units and units[last + 1].han and units[last + 1].sep == "" do
        last = last + 1
      end
      local j = i
      while j <= last do
        local taken = 1
        for k = math.min(math.max(8, _lkk_keep_max), last - j + 1), 1, -1 do
          local parts = {}
          for x = j, j + k - 1 do table.insert(parts, units[x].text) end
          local word = table.concat(parts)
          local key = table.concat(syls, " ", j, j + k - 1)
          if _lkk_words[word .. "\t" .. key] then
            out[j] = lkk_roman(syls, j, k)
            for x = j + 1, j + k - 1 do out[x] = "" end
            taken = k
            break
          end
          if k == 1 or _lkk_keep[word .. "\t" .. key] then
            for x = j, j + k - 1 do
              if _lkk_chars[units[x].text .. "\t" .. syls[x]] then
                out[x] = M.format_romanization(syls[x])
              end
            end
            taken = k
            break
          end
        end
        j = j + taken
      end
      i = last + 1
    end
  end
  if not next(out) then return nil end

  local pieces = {}
  local prev_roman = false
  for x, u in ipairs(units) do
    local piece = out[x]
    if piece == "" then
      -- folded into the roman word that started before it
    else
      local roman = piece ~= nil or not u.han
      local glue = u.sep
      if glue == "" and roman and prev_roman then glue = " " end
      table.insert(pieces, glue .. (piece or u.text))
      prev_roman = roman
    end
  end
  return table.concat(pieces)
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

-- A "-" the user typed between syllables stays a hyphen in the output (the
-- user decides that boundary); "'" and spaces only separate syllables, so
-- word boundaries elsewhere stay with the dictionary. `roman` is the output
-- (words joined by spaces, hyphens inside); `typed` the keys as typed. Only
-- applied when both hold the same number of syllables.
function M.apply_typed_hyphens(roman, typed)
  if not roman or not typed or not typed:find("-", 1, true) then return roman end
  local function split(str, syl_pattern)
    local syls, seps, pos = {}, {}, 1
    while true do
      local s, e = str:find(syl_pattern, pos)
      if not s then break end
      if #syls > 0 then seps[#seps + 1] = str:sub(pos, s - 1) end
      syls[#syls + 1] = str:sub(s, e)
      pos = e + 1
    end
    return syls, seps
  end
  local rsyls, rseps = split(roman, "[^%s%-]+")
  local tsyls, tseps = split(typed, "[^%s'%-]+")
  if #rsyls < 2 or #rsyls ~= #tsyls then return roman end
  local out = { rsyls[1] }
  for i = 2, #rsyls do
    local rsep, tsep = rseps[i - 1], tseps[i - 1]
    local sep = rsep
    if tsep:find("--", 1, true) then
      sep = "--"
    elseif tsep:find("-", 1, true) then
      sep = rsep:find("--", 1, true) and "--" or "-"
    end
    out[#out + 1] = sep
    out[#out + 1] = rsyls[i]
  end
  return table.concat(out)
end

-- Whole-sentence romanization segmented into dictionary words via the
-- generated wordlist (rev/memory multi-syllable lookups are not
-- functional on current librime-lua). Greedy longest Hanzi span whose
-- reading the typed syllables spell wins. Within a span a reading spelled
-- exactly as typed beats one reached only through a fuzzy fold (li → lī,
-- not a heavier jī); among equals the heaviest (listed first) wins, so
-- toneless keys get the dictionary's leading tone. A character with no
-- matching reading keeps the typed key. Wordlist readings marked "~" are
-- corpus phrases (我欲, 真好), not words: they never match, so only real
-- words get a hyphen inside and every other boundary is a space.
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
          if reading:byte(1) ~= 126 and n == k and i + n - 1 <= #tokens then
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
  return M.apply_typed_hyphens(table.concat(formatted, " "), preedit_raw)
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
    return M.segment_roman(cand.text, raw, poj) or M.format_romanization(raw)
  end

  -- Simple format: [gua2 ai li]
  -- Comments rewritten by the filter already carry formatted diacritic
  -- romanization; pass those through untouched.
  local raw = content
  if raw:match("[\128-\255]") then
    return M.segment_roman(cand.text, raw, poj) or raw
  end
  local numbered = raw
  if poj then
    raw = M.tl_to_poj(raw)
  end
  local result = M.format_romanization(raw)
  if poj then
    result = M.poj_fix_diacritics(result)
  end
  return M.segment_roman(cand.text, numbered, poj) or result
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

local TONE_NUMBER_MARKS = {}
for mark, num in pairs(TONE_MARK_NUMBERS) do TONE_NUMBER_MARKS[num] = mark end

-- Precomposed tone-marked vowels → base letter + combining mark (the byte
-- form format_romanization emits), for comparing text across both forms.
function M.decompose_tone_marks(text)
  for chars, info in pairs(PRECOMPOSED_MARKS) do
    text = text:gsub(chars, info[1] .. TONE_NUMBER_MARKS[info[2]])
  end
  return text
end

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

local numbered_from_display

local function numbered_code(code)
  -- Already numbered (a digit somewhere): keep it as typed in the dictionary.
  if code:match("^[a-z0-9%-']+$") and code:find("%d") then return code end
  -- Digit-less ASCII is a tone-1/4 reading ("tsoh" = tsoh4, "sin-senn" =
  -- sin1-senn1) as is a diacritic reading; both go through the display
  -- parser so one canonical numbered reading comes out.
  return numbered_from_display(code) or (code:match("^[a-z0-9%-']+$") and code) or nil
end

function numbered_from_display(text)
  local out = {}
  for syl in text:gmatch("[^%s%-]+") do
    local numbered = display_syllable_to_numbered(syl)
    if not numbered then return nil end
    table.insert(out, numbered)
  end
  if #out == 0 then return nil end
  return table.concat(out, "-")
end

-- A candidate's own reading (comment) written the way the 全羅 commit
-- outputs it: one space between words, "-" only inside a dictionary word.
-- `raw` is its reading (numbered, or already diacritics; hyphens/spaces
-- between syllables); `text` the candidate, which may mix Han with LKK roman
-- words (我beh去, 𨑨迌 as tshit-thô): a Han run is segmented by the wordlist,
-- a roman run is one word of its own. nil when nothing can be said (light
-- tone "--", no wordlist, text that does not line up with the reading, or a
-- re-segmentation that changed the syllables): the caller keeps the plain
-- reading.
local segment_plain

-- Light-tone "--" joins a syllable to the word before it, so it is never a
-- word boundary of its own: segment each side of every "--" and glue the
-- pieces back with "--". A single syllable between two markers is spelled
-- as is.
function M.segment_roman(text, raw, poj)
  if not text or text == "" or not raw or raw == "" then return nil end
  local has_t, has_r = text:find("--", 1, true), raw:find("--", 1, true)
  if not has_t and not has_r then return segment_plain(text, raw, poj) end
  if not (has_t and has_r) or not M.has_wordlist() then return nil end
  local function split(str)
    local parts, start = {}, 1
    while true do
      local i = str:find("--", start, true)
      if not i then parts[#parts + 1] = str:sub(start); return parts end
      parts[#parts + 1] = str:sub(start, i - 1)
      start = i + 2
    end
  end
  local tp, rp = split(text), split(raw)
  if #tp ~= #rp then return nil end
  local out = {}
  for i = 1, #tp do
    if tp[i] == "" or rp[i] == "" then return nil end
    local piece = segment_plain(tp[i], rp[i], poj)
    if not piece then
      local t = rp[i]:match("^[A-Za-z]+[1-9]$") and rp[i]:lower() or display_syllable_to_numbered(rp[i])
      if not t or rp[i]:find("[%s%-]") then return nil end
      local sp = poj and M.tl_to_poj(t) or t
      piece = M.format_romanization(sp)
      if poj then piece = M.poj_fix_diacritics(piece) end
    end
    out[#out + 1] = piece
  end
  return table.concat(out, "--")
end

segment_plain = function(text, raw, poj)
  if not text or text == "" or not raw or raw == "" then return nil end
  if not M.has_wordlist() then return nil end
  local toks = {}
  for t in raw:gmatch("[^%s%-]+") do
    local numbered = t:match("^[A-Za-z]+[1-9]$") and t:lower() or display_syllable_to_numbered(t)
    if not numbered then return nil end
    toks[#toks + 1] = numbered
  end
  if #toks < 2 then return nil end

  local function spell(slice)
    local s = table.concat(slice, " ")
    if poj then s = M.tl_to_poj(s) end
    local f = M.format_romanization(s)
    if poj then f = M.poj_fix_diacritics(f) end
    return f
  end

  local out, pos = {}, 1
  local han, latin = {}, {}
  local function flush_han()
    local n = #han
    if n == 0 then return true end
    if pos + n - 1 > #toks then return false end
    local slice = table.move(toks, pos, pos + n - 1, 1, {})
    local piece
    if n == 1 then
      piece = spell(slice)
    else
      piece = M.format_sentence_romanization(table.concat(han), table.concat(slice, " "), poj)
      if not piece then return false end
      local x = 0
      for syl in piece:gmatch("[^%s%-]+") do
        x = x + 1
        if display_syllable_to_numbered(syl) ~= slice[x] then return false end
      end
      if x ~= n then return false end
    end
    out[#out + 1] = piece
    pos = pos + n
    han = {}
    return true
  end
  local function flush_latin()
    if #latin == 0 then return true end
    local parts = 0
    for _ in table.concat(latin):gmatch("[^%-]+") do parts = parts + 1 end
    if pos + parts - 1 > #toks then return false end
    out[#out + 1] = spell(table.move(toks, pos, pos + parts - 1, 1, {}))
    pos = pos + parts
    latin = {}
    return true
  end

  local chars = {}
  for ch in text:gmatch("[%z\1-\127\194-\244][\128-\191]*") do chars[#chars + 1] = ch end
  for idx, ch in ipairs(chars) do
    local cp = utf8.codepoint(ch)
    if is_latin_cp(cp) or (ch == "-" and #latin > 0 and chars[idx + 1] and is_latin_cp(utf8.codepoint(chars[idx + 1]))) then
      if not flush_han() then return nil end
      latin[#latin + 1] = ch
    elseif cp >= 0x3400 then
      if not flush_latin() then return nil end
      han[#han + 1] = ch
    else
      return nil
    end
  end
  if not (flush_han() and flush_latin()) or pos - 1 ~= #toks then return nil end
  return table.concat(out, " ")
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
  if tl then return numbered_code(tl) end
  return numbered_code(content)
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
  elseif context then
    roman = M.apply_typed_hyphens(roman, context:get_script_text())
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
