-- phah_taibun_input.lua
-- Pre-processor for:
--   1. Uppercase letter interception (Shift+letter → lowercase + capitalize flag)
--   2. Candidate selection by number:
--        - Tab → selection mode (freeze speller; 1-9/0 or a s d f … pick a candidate)
--        - 打好聲調後再按數字（"tsiah8" 後按 2）直接選字（Telex 的 taid 也算）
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

-- Home-row aliases for Tab selection mode (candidate indices 0-9).
-- Number keys are the primary selection keys (they are the menu labels).
local SELECTION_KEYS = {}
for i, byte in ipairs({
  0x61, 0x73, 0x64, 0x66, 0x67, 0x68, 0x6a, 0x6b, 0x6c, 0x3b, -- a s d f g h j k l ;
}) do
  SELECTION_KEYS[byte] = i - 1  -- 0-based index
end

-- 1-9 → 0-8, 0 → 9 (matches menu/alternative_select_keys "1234567890")
local function digit_index(repr)
  local d = repr:match("^(%d)$")
  if not d then return nil end
  d = tonumber(d)
  return d == 0 and 9 or d - 1
end

local PROMPT = "〔選字：數字或 asdf 選字／Esc 取消〕"

-- Helper: set or clear the selection mode prompt on the current segment
local function update_prompt(context, entering)
  local comp = context.composition
  if comp and not comp:empty() then
    local seg = comp:back()
    seg.prompt = entering and PROMPT or ""
  end
end

-- Inputs whose digits are part of a special-mode query, never tone/select keys:
-- ` symbol menu (`25), ; phrase, ~ reverse lookup, ? wildcard, vv* help.
local function is_special_input(input)
  return input:match("^[`;~]") ~= nil
    or input:find("?", 1, true) ~= nil
    or input:match("^vv") ~= nil
end

-- Commit/confirm one candidate according to the active output mode, and track
-- it for homophone lookup. Shared with phah_taibun_commit (partial selection
-- followed by punctuation).
local function commit_candidate(engine, state, cand)
  local context = engine.context
  local manual_mix = context:get_option("hanlo_manual")
  local full_roman = context:get_option("full_romanization")
  local input_len = #(context.input or "")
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
    if picked then
      state.roman_buffer = state.roman_buffer
        and (state.roman_buffer .. " " .. picked) or picked
    end
    if picked and cand._end and cand._end >= input_len then
      local roman = state.roman_buffer
      state.roman_buffer = nil
      if state.capitalize_next then
        roman = data_mod.capitalize_first(roman)
      end
      engine:commit_text(roman)
      state.capitalize_next = false
      context:clear()
    else
      context:confirm_current_selection()
    end
  elseif manual_mix and data_mod then
    -- 手動漢羅: confirmed words keep hanzi; a backslash-marked word
    -- contributes its romanization (follows poj_mode via extract_roman).
    -- Segments assemble left to right; Space outputs mix + hanzi rest.
    local marked = state.mark_roman
    state.mark_roman = nil
    if marked then
      data_mod.mix_append(state, #cand.text, marked, true)
    else
      data_mod.mix_append(state, #cand.text, cand.text, false)
    end
    if cand._end and cand._end >= input_len then
      -- selection completes the sentence: commit the assembled mix now
      local text = state.mix_output
      state.mix_output, state.mix_bytes, state.mix_last_han = nil, 0, nil
      if state.capitalize_next then
        text = data_mod.capitalize_first(text)
      end
      engine:commit_text(text)
      state.capitalize_next = false
      context:clear()
    else
      context:confirm_current_selection()
    end
  else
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
  state.selection_mode = false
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
  commit_candidate(env.engine, env.state, cand)
  return true
end

-- Does a bare digit pick a candidate (instead of typing a tone)?
-- Only right after a finished tone digit ("tsiah8" + 2), where another tone is
-- invalid. Telex tone letters are rewritten to digits at once (taid → tai5), so
-- the same rule applies there; explicit digit tones (chhia1) still work.
local function digit_selects(context)
  if not context:has_menu() then return false end
  local input = context.input or ""
  if input == "" or is_special_input(input) then return false end
  return input:match("%d$") ~= nil
end

function M.init(env)
  local config = env.engine.schema.config
  env.page_size = config:get_int("menu/page_size") or 10
  local shift = config:get_bool("phah_taibun_input/shift_toggle")
  env.shift_toggle = (shift ~= false)
  env.state = data_mod and data_mod.get_shared_state() or {
    selection_mode = false,
    capitalize_next = true,
    last_text = nil,
    last_code = nil,
    roman_buffer = nil,
  }
end

local SHIFT_KEYCODES = { [0xFFE1] = true, [0xFFE2] = true }  -- Shift_L / Shift_R
local TOGGLE_OPTIONS = { p = "poj_mode", l = "full_romanization", m = "hanlo_manual" }

function M.func(key, env)
  local context = env.engine.context
  local state = env.state

  -- Reset selection mode, the 全羅 romanization buffer, and the 手動漢羅
  -- mix state if composition was cleared externally
  if not context:is_composing() then
    state.selection_mode = false
    state.roman_buffer = nil
    state.mix_output, state.mix_bytes, state.mix_last_han = nil, 0, nil
    state.mark_roman = nil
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
      local script = context:get_script_text() or ""
      local last = script:match("([^%s]+)%s*$")
      local n = last and #(last:gsub("%-", "")) or 0
      if n > 0 and n <= #input then
        context:pop_input(n)
        return 1  -- kAccepted
      end
    end
  end

  -- ============================================================
  -- UPPERCASE INTERCEPTION: Shift+letter → lowercase + capitalize
  -- Only when in 台文 mode (not ascii_mode) and not in selection mode
  -- key:repr() returns "Shift+a" or "Shift+A" for Shift+letter,
  -- or just "A" on some platforms
  -- ============================================================
  if not state.selection_mode
     and not context:get_option("ascii_mode")
  then
    local letter = repr:match("^Shift%+([a-zA-Z])$") or repr:match("^([A-Z])$")
    if letter then
      local lower = letter:lower()
      -- Set capitalize flag if this is the first letter of a new composition
      local is_new_composition = not context:is_composing()
      context:push_input(lower)
      if is_new_composition then
        state.capitalize_next = true
      end
      return 1  -- kAccepted: prevent ascii_composer from seeing Shift+letter
    end
  end

  -- ============================================================
  -- Smart digit: right after a finished tone (or in Telex), a digit picks
  -- the candidate carrying that label instead of typing another tone.
  -- ============================================================
  local didx = digit_index(repr)
  if didx and not state.selection_mode
     and not context:get_option("ascii_mode")
     and digit_selects(context) then
    select_nth(env, didx)
    return 1  -- kAccepted (also when the page lacks that candidate)
  end

  -- ============================================================
  -- TAB: enter selection mode (when menu visible)
  -- When no menu: falls through to key_binder YAML binding
  -- which sends Shift+Right for next syllable
  -- ============================================================
  if repr == "Tab" then
    if context:has_menu() then
      state.selection_mode = true
      update_prompt(context, true)
      return 1  -- kAccepted
    end
    return 2  -- kNoop: let key_binder handle (next syllable or pass through)
  end

  -- ============================================================
  -- SELECTION MODE key handling
  -- ============================================================
  if not state.selection_mode then
    return 2  -- kNoop: not in selection mode, pass through
  end

  local kc = key.keycode
  local manual_mix = context:get_option("hanlo_manual")

  -- Space: confirm highlighted candidate
  if kc == 0x20 then
    local cand = context:get_selected_candidate()
    if cand then
      commit_candidate(env.engine, state, cand)
    end
    state.selection_mode = false
    return 1  -- kAccepted
  end

  -- Selection keys: 1-9/0 (menu labels) or the home-row aliases a s d f …
  local sel_idx = digit_index(repr) or SELECTION_KEYS[kc]
  if sel_idx then
    if select_nth(env, sel_idx) then
      state.selection_mode = false
    end
    return 1  -- kAccepted (stay in selection mode when the slot is empty)
  end

  -- Escape: exit selection mode, keep composition
  if repr == "Escape" then
    state.selection_mode = false
    update_prompt(context, false)
    return 1  -- kAccepted
  end

  -- Enter: exit selection mode, pass on for commit
  if repr == "Return" then
    state.selection_mode = false
    update_prompt(context, false)
    return 2  -- kNoop
  end

  -- 手動漢羅: mark the highlighted candidate's span as romanization
  if repr == "backslash" and manual_mix and data_mod then
    local cand = context:get_selected_candidate()
    local roman = cand and data_mod.extract_roman(cand, context, env.engine)
    if roman then
      state.mark_roman = roman
      commit_candidate(env.engine, state, cand)
      update_prompt(context, false)
      return 1  -- kAccepted
    end
    return 1  -- kAccepted: no romanization for this candidate; ignore
  end

  -- Brackets [ ] and backslash \: exit selection mode, pass to downstream
  if repr == "bracketleft" or repr == "bracketright" or repr == "backslash" then
    state.selection_mode = false
    update_prompt(context, false)
    return 2  -- kNoop
  end

  -- Navigation keys: pass through (don't exit selection mode)
  if repr == "Up" or repr == "Down" or repr == "Page_Up" or repr == "Page_Down" then
    return 2  -- kNoop: let selector/navigator handle
  end

  -- Any other key (letters, punctuation, …): exit selection mode and let the
  -- speller / punctuator handle it
  state.selection_mode = false
  update_prompt(context, false)
  return 2  -- kNoop
end

M.commit_candidate = commit_candidate

return M
