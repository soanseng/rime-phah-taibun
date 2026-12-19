-- phah_taibun_input.lua
-- Pre-processor for:
--   1. Uppercase letter interception (Shift+letter → lowercase + capitalize flag)
--   2. Candidate selection without a mode (menu/alternative_select_keys):
--        - 標準：q w d f z x v y 隨時選字（TL/POJ 拼袂出來的字母）；數字是聲調，
--          聲調拍好後隨閣按數字（"tsiah8" 後按 2）＝選字
--        - Telex：聲調佇字母，數字 1-8 隨時選字
--      手動漢羅：↑↓ 反白後按 \ 標記該詞為羅馬字
--   3. Lone Shift tap toggles 台文/ABC (ascii_composer's Shift switch is off
--      because it cannot see Shift+letter that this module swallows)
--   4. Ctrl+Shift+P/L/M toggle TL/POJ、漢羅/全羅、自動/手動漢羅 while composing
--
-- Must be first in the processor chain (before ascii_composer)

local M = {}

-- Load shared data module
local data_mod = nil
local ok, mod = pcall(require, "phah_taibun_data")
if ok and mod then
  data_mod = mod
end

-- Learning observer (phah_taibun_learn): records picked words. Optional.
local learn_mod = nil
local lok, lmod = pcall(require, "phah_taibun_learn")
if lok and lmod then
  learn_mod = lmod
end

local function observe(cand)
  if learn_mod and learn_mod.observe then
    learn_mod.observe(cand)
  end
end

-- Bare digit 1-9 → 0-8 (the after-tone shortcut of the standard schema).
local function digit_index(repr)
  local d = repr:match("^([1-9])$")
  return d and tonumber(d) - 1 or nil
end

-- Inputs whose digits are part of a special-mode query, never tone/select keys:
-- ` symbol menu (`25), ; phrase, ~ reverse lookup, ? wildcard, vv* help.
local function is_special_input(input)
  return input:match("^[`;~]") ~= nil
    or input:find("?", 1, true) ~= nil
    or input:match("^vv") ~= nil
end

-- ============================================================
-- Picks: the words already confirmed into the composition (連打 / 手動漢羅
-- assembly). Each pick is { s, e, text, out, roman }: input span, the hanzi
-- the composition now holds, what is output for it, and whether `out` is
-- romanization. BackSpace reverts a pick without telling Lua, so the list is
-- pruned whenever a later candidate starts before a pick's end.
-- ============================================================
local function picks_prune(state, start)
  local picks = state.picks
  while picks and #picks > 0 and picks[#picks].e > start do
    picks[#picks] = nil
  end
end

local function picks_add(state, cand, out, is_roman)
  state.picks = state.picks or {}
  picks_prune(state, cand.start or 0)
  table.insert(state.picks, {
    s = cand.start or 0, e = cand._end or 0, text = cand.text, out = out, roman = is_roman,
  })
end

local function picks_reset(state)
  state.picks = nil
  state.mark_roman = nil
end

local function picks_count(state)
  return state.picks and #state.picks or 0
end

local function picks_marked(state)
  for _, p in ipairs(state.picks or {}) do
    if p.roman then return true end
  end
  return false
end

-- 全羅: the buffered readings, space-joined.
local function picks_join(state)
  local parts = {}
  for _, p in ipairs(state.picks or {}) do
    if p.out then parts[#parts + 1] = p.out end
  end
  return table.concat(parts, " ")
end

-- 手動漢羅: the assembled mix (hanzi + marked romanization) and the hanzi
-- bytes it covers; `rest` (the unconfirmed tail's hanzi) is appended last.
local function picks_mix(state, rest)
  local scratch = {}
  for _, p in ipairs(state.picks or {}) do
    data_mod.mix_append(scratch, #p.text, p.out, p.roman)
  end
  local bytes = scratch.mix_bytes or 0
  if rest and rest ~= "" then
    data_mod.mix_append(scratch, #rest, rest, false)
  end
  return scratch.mix_output, bytes
end

-- Reading of a multi-syllable candidate that carries no comment (sentence
-- composition): the script text after the confirmed hanzi, segmented into
-- words by the wordlist. A candidate that stops short of the input end takes
-- one token per character; `to_end` takes every remaining token.
local function sentence_roman(state, context, cand, to_end)
  if not (data_mod and data_mod.format_sentence_romanization) then return nil end
  local script = context:get_script_text() or ""
  local prefix = ""
  for _, p in ipairs(state.picks or {}) do prefix = prefix .. p.text end
  if script:sub(1, #prefix) ~= prefix then return nil end
  local want = data_mod.utf8_len(cand.text)
  -- the typed separators stay: a "-" the user typed becomes a hyphen
  local rest = script:sub(#prefix + 1)
  local count, stop = 0, #rest
  for _, e in rest:gmatch("()[^%s'%-]+()") do
    count = count + 1
    if not to_end and count == want then stop = e - 1 break end
  end
  if count < 2 then return nil end
  return data_mod.format_sentence_romanization(
    cand.text, rest:sub(1, stop), context:get_option("poj_mode"))
end

-- Directory lines of the ` menus are not text to commit: they open their menu.
-- A ? wildcard syllable line opens that syllable's characters (as Space does).
local function directory_code(cand)
  if cand.type == "wildcard" then
    return cand.text:match("^[a-z]+%d?$")
  elseif cand.type == "symbol_hint" then
    local n = cand.text:match("%[(%d%d)%]")
    return n and ("`" .. n) or nil
  elseif cand.type == "emoji_hint" then
    local k = cand.text:match("^e([1-9]) ")
    return k and ("`e" .. k) or nil
  end
  return nil
end

-- Commit/confirm one candidate according to the active output mode, and track
-- it for homophone lookup. Shared with phah_taibun_commit (partial selection
-- followed by punctuation). The callers observe (learn) the pick.
local function commit_candidate(engine, state, cand)
  local context = engine.context
  local dir = directory_code(cand)
  if dir then
    context:clear()
    context:push_input(dir)
    return
  end
  local manual_mix = context:get_option("hanlo_manual")
  local full_roman = context:get_option("full_romanization")
  local input_len = #(context.input or "")
  picks_prune(state, cand.start or 0)
  -- 全羅 mode: direct romanization commit only when the candidate covers
  -- the whole input from its start. Mid-sentence selection (more input
  -- precedes or follows) must confirm the hanzi into the composition so
  -- the rest keeps composing (連打), same as 漢羅 mode.
  if full_roman and data_mod and input_len > 0
     and cand.start == 0 and cand._end and cand._end >= input_len then
    if data_mod.commit_with_roman(engine, context, cand, state) then
      context:clear()
    else
      -- No romanization extractable: keep the composition instead of
      -- silently dropping the input.
      context:confirm_current_selection()
    end
  elseif full_roman and data_mod then
    -- 連打 (全羅): remember the picked word's romanization, then confirm
    -- so the remaining input keeps composing. The buffer is prepended at
    -- the final Space (phah_taibun_commit) or committed here when this
    -- selection completes the whole input.
    local picked = data_mod.extract_roman(cand, context, engine)
      or sentence_roman(state, context, cand)
    if picked then
      picks_add(state, cand, picked, true)
    end
    if picked and cand._end and cand._end >= input_len then
      local roman = picks_join(state)
      picks_reset(state)
      if state.capitalize_next then
        roman = data_mod.capitalize_first(roman)
      end
      engine:commit_text(roman)
      state.capitalize_next = false
      context:clear()
    else
      context:confirm_current_selection()
    end
  elseif (manual_mix or state.mark_roman or picks_marked(state)) and data_mod then
    -- 手動漢羅 (or a \-marked word in 自動漢羅): confirmed words keep hanzi; a
    -- marked word contributes its romanization (follows poj_mode via
    -- extract_roman). Segments assemble left to right; Space outputs the mix
    -- plus the hanzi rest.
    local marked = state.mark_roman
    state.mark_roman = nil
    if marked then
      picks_add(state, cand, marked, true)
    else
      picks_add(state, cand, cand.text, false)
    end
    if cand._end and cand._end >= input_len then
      -- selection completes the sentence: commit the assembled mix now
      local text = picks_mix(state)
      picks_reset(state)
      engine:commit_text(text)
      context:clear()
    else
      context:confirm_current_selection()
    end
  else
    if data_mod then picks_add(state, cand, cand.text, false) end
    context:confirm_current_selection()
  end
  -- Track for homophone
  if data_mod and data_mod.utf8_len(cand.text) == 1 then
    state.last_text = cand.text
    state.last_code = data_mod.extract_raw_code(cand)
  else
    state.last_text = nil
    state.last_code = nil
  end
end

-- Select the idx-th (0-based) candidate of the current page. Returns false
-- (selection untouched) when the page has no such candidate.
local function select_nth(env, idx)
  local context = env.engine.context
  local comp = context.composition
  if comp:empty() then return false end
  local seg = comp:back()
  local old_idx = seg.selected_index
  local page = math.floor(old_idx / env.page_size)
  seg.selected_index = page * env.page_size + idx
  local cand = context:get_selected_candidate()
  if not cand then
    seg.selected_index = old_idx
    return false
  end
  observe(cand)
  commit_candidate(env.engine, env.state, cand)
  return true
end

-- Confirm every remaining segment (each at its first candidate) until the
-- composition ends, so a following key starts from an empty composition.
-- Returns true when the composition is gone.
local function commit_all(engine, state)
  local context = engine.context
  local guard = 0
  while context:is_composing() and guard < 32 do
    guard = guard + 1
    local c = context:get_selected_candidate()
    if not c then break end
    observe(c)
    commit_candidate(engine, state, c)
  end
  return not context:is_composing()
end

-- Select keys of the menus whose query is complete (date vvjit, help vvh,
-- a leaf ` symbol menu `NN, a leaf emoji menu `eN): nothing more can be typed
-- there, so every select key (letters or Telex digits) picks.
local function is_complete_menu_query(input)
  return input == "vvjit" or input == "vvh"
    or input:match("^`%d%d$") ~= nil or input:match("^`e[1-9]$") ~= nil
end

-- Index the select key `ch` picks on this keypress, or nil when the key types.
-- Select keys (menu/alternative_select_keys) are live whenever a menu is open:
-- they are keys the speller never needs there (standard: letters no TL/POJ
-- syllable spells; Telex: digits, the tones being letters). `vv…` help keeps
-- its v's; ? and ; queries spell TL/POJ syllables, so the select keys pick
-- there too; ~ (zhuyin keyboard) types every letter and digit; the ` symbol
-- menus take letters only (their query is digits).
local function select_index(env, context, ch)
  if not context:has_menu() then return nil end
  local input = context.input or ""
  if input == "" then return nil end
  local idx = env.select_map[ch]
  if idx then
    if is_complete_menu_query(input) then return idx end
    if (input .. ch):match("^vv") then return nil end
    if input:match("^~") then return nil end
    if input:match("^`") and not ch:match("%a") then return nil end
    if input:match("^vv") then return nil end
    return idx
  end
  -- Standard schema: a digit right after a finished tone digit ("tsiah8" + 2)
  -- cannot be another tone, so it picks.
  if env.digit_after_tone and not is_special_input(input) and input:match("%d%-*$") then
    return digit_index(ch)
  end
  return nil
end

function M.init(env)
  local config = env.engine.schema.config
  env.page_size = config:get_int("menu/page_size") or 8
  local keys = config:get_string("menu/alternative_select_keys") or "qwdfzxvy"
  env.select_map = {}
  for i = 1, #keys do
    env.select_map[keys:sub(i, i)] = i - 1
  end
  -- Digits are tones only when they are not the select keys themselves.
  env.digit_after_tone = env.select_map["1"] == nil
  local shift = config:get_bool("phah_taibun_input/shift_toggle")
  env.shift_toggle = (shift ~= false)
  env.state = data_mod and data_mod.get_shared_state() or {
    capitalize_next = true,
    last_text = nil,
    last_code = nil,
  }
end

local SHIFT_KEYCODES = { [0xFFE1] = true, [0xFFE2] = true }  -- Shift_L / Shift_R
local TOGGLE_OPTIONS = { p = "poj_mode", l = "full_romanization", m = "hanlo_manual" }

function M.func(key, env)
  local context = env.engine.context
  local state = env.state

  -- Reset the 全羅 romanization buffer and the 手動漢羅 mix state if the
  -- composition was cleared externally
  if not context:is_composing() or (context.input or "") == "" then
    picks_reset(state)
  end

  -- Lone Shift tap → toggle 台文/ABC. Any other key pressed while Shift is
  -- held (Shift+letter capitals) cancels the tap.
  if SHIFT_KEYCODES[key.keycode] then
    if env.shift_toggle then
      if not key:release() then
        env.shift_pending = true
      elseif env.shift_pending then
        env.shift_pending = false
        if context:is_composing() then
          env.engine:commit_text(context.input or "")
          context:clear()
        end
        context:set_option("ascii_mode", not context:get_option("ascii_mode"))
      end
    end
    return 2
  end

  -- Ignore key releases
  if key:release() then return 2 end
  env.shift_pending = false

  local repr = key:repr()

  -- 預測選單 (librime-predict) 開著: Return 是「這句拍好，換行」，毋是「接受預測的頭一个」
  -- (librime-predict 預設 Return 會送出頭一个預測，拍完詞閣 Enter 就插一个袂記得的字)。
  -- 共預測選單收起來，Return 交予應用程式。空白鍵猶原是接受頭一个預測。
  -- 用 Escape 收：predictor 家己的 Escape 處理會記「剛才是刪除」，袂隨閣預測一擺
  -- （直接 context:clear() 會觸發重新預測，Return 就又送出頭一个）。
  if repr == "Return" and (context.input or "") == "" and context:is_composing() then
    local segment = context.composition:back()
    if segment and segment:has_tag("prediction") then
      env.engine:process_key(KeyEvent("Escape"))
      return 2  -- kNoop
    end
  end

  -- ============================================================
  -- Ctrl+Shift+P/L/M: toggle output switches while composing
  -- (when idle the keys stay with the application; use F4 then)
  -- ============================================================
  if context:is_composing() then
    -- librime prints modifiers as Shift+Control+<key>
    local letter = repr:match("^Shift%+Control%+(%a)$")
      or repr:match("^Control%+Shift%+(%a)$")
    local option = letter and TOGGLE_OPTIONS[letter:lower()]
    if option then
      context:set_option(option, not context:get_option(option))
      return 1
    end
  end

  -- ============================================================
  -- Ctrl+BackSpace: delete the whole last syllable. librime's back_syllable
  -- only drops one letter when the composition is a single segment.
  -- ============================================================
  if repr == "Control+BackSpace" and context:is_composing() then
    local input = context.input or ""
    if input ~= "" and not is_special_input(input) then
      -- The script text has the syllable breaks; spaces in it are not input
      -- characters, hyphens are.
      local script = context:get_script_text() or ""
      local last, seps = script:match("([^%s%-]+)([%s%-]*)$")
      local n = last and (#last + #(seps:gsub("%s", ""))) or 0
      if n > 0 and n <= #input then
        context:pop_input(n)
        return 1  -- kAccepted
      end
    end
  end

  -- ============================================================
  -- UPPERCASE INTERCEPTION: Shift+letter → lowercase + capitalize
  -- Only when in 台文 mode (not ascii_mode)
  -- key:repr() returns "Shift+a" or "Shift+A" for Shift+letter,
  -- or just "A" on some platforms
  -- ============================================================
  if not context:get_option("ascii_mode") then
    local letter = repr:match("^Shift%+([a-zA-Z])$") or repr:match("^([A-Z])$")
    if letter then
      local lower = letter:lower()
      -- Set capitalize flag if this is the first letter of a new composition
      local is_new_composition = not context:is_composing() or (context.input or "") == ""
      context:push_input(lower)
      if is_new_composition then
        state.capitalize_next = true
      end
      return 1  -- kAccepted: prevent ascii_composer from seeing Shift+letter
    end
  end

  if context:get_option("ascii_mode") then return 2 end

  -- ============================================================
  -- Select keys: pick the labelled candidate of the current page
  -- ============================================================
  -- `?` after a finished multi-syllable word is punctuation, not a wildcard
  -- (the wildcard query holds one syllable: `si?`, `s?ah`): confirm the
  -- word, then let the idle key reach the punctuator.
  if key.keycode == 0x3f and not repr:find("Control+", 1, true) and context:is_composing() and data_mod then
    local input = context.input or ""
    if input ~= "" and not is_special_input(input) then
      local script = context:get_script_text() or ""
      if script:find("[%s'%-]") and context:has_menu() then
        if commit_all(env.engine, state) then
          env.engine:process_key(key)
          return 1  -- kAccepted
        end
      end
    end
  end

  local sel_idx = #repr == 1 and select_index(env, context, repr)
  if sel_idx then
    select_nth(env, sel_idx)
    return 1  -- kAccepted (also when the page lacks that candidate)
  end

  -- ============================================================
  -- 手動漢羅: ↑↓ highlight a word, \ marks it as romanization
  -- ============================================================
  if repr == "backslash" and context:get_option("hanlo_manual") and data_mod
     and context:has_menu() and not is_special_input(context.input or "") then
    local cand = context:get_selected_candidate()
    local roman = cand and data_mod.extract_roman(cand, context, env.engine)
    if roman then
      state.mark_roman = roman
      observe(cand)
      commit_candidate(env.engine, state, cand)
    end
    return 1  -- kAccepted (no romanization for this candidate: ignore)
  end

  return 2  -- kNoop
end

M.commit_candidate = commit_candidate
M.commit_all = commit_all
M.sentence_roman = sentence_roman
M.directory_code = directory_code
M.picks_prune = picks_prune
M.picks_add = picks_add
M.picks_reset = picks_reset
M.picks_count = picks_count
M.picks_marked = picks_marked
M.picks_join = picks_join
M.picks_mix = picks_mix

return M
