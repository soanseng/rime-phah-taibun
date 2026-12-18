-- phah_taibun_commit.lua
-- 多功能選字處理器：
--   1. 全羅模式輸出（候選顯示漢羅，確定後輸出全羅拼音）
--   2. 反斜線 \ 強制輸出羅馬字
--   3. 萬用查字 ? 送回（選音節 → 送回主輸入查字）
--   4. 注音反查 ~ 送回（選字 → 查TL → 送回主輸入）
--   5. 同音選字 '（輸入後按 ' → 查同音字）

local M = {}

-- Load shared data module
local data_mod = nil
local ok, mod = pcall(require, "phah_taibun_data")
if ok and mod then
  data_mod = mod
end

-- Learning observer (phah_taibun_learn): records user selections so the
-- learn filter can boost frequent words. Optional: without the module
-- committing works exactly as before.
local learn_mod = nil
local lok, lmod = pcall(require, "phah_taibun_learn")
if lok and lmod then
  learn_mod = lmod
end

-- Candidate commit logic shared with the Tab selection mode (phah_taibun_input).
local input_mod = nil
local iok, imod = pcall(require, "phah_taibun_input")
if iok and imod and imod.commit_candidate then
  input_mod = imod
end

local function observe(cand)
  if learn_mod and learn_mod.observe then
    learn_mod.observe(cand)
  end
end

-- ============================================================
-- Half-width punctuation for 全羅 mode
-- ============================================================
local PUNCT_MAP = {
  [0x2c] = ",",   -- comma (instead of ，)
  [0x2e] = ".",   -- period (instead of 。)
  [0x21] = "!",   -- exclamation (instead of ！)
  [0x3f] = "?",   -- question mark (instead of ？)
  [0x3a] = ":",   -- colon (instead of ：)
  [0x3b] = ";",   -- semicolon (instead of ；)
  [0x22] = '"',   -- double quote (instead of 「」)
  [0x27] = "'",   -- apostrophe (instead of 『』)
  [0x28] = "(",   -- left paren (instead of （)
  [0x29] = ")",   -- right paren (instead of ）)
  [0x2f] = "/",   -- slash (instead of 、)
  [0x5f] = "_",   -- underscore (instead of ——)
  [0x5b] = "[",   -- left bracket (instead of 「)
  [0x5d] = "]",   -- right bracket (instead of 」)
  [0x7b] = "{",   -- left brace (instead of 『)
  [0x7d] = "}",   -- right brace (instead of 』)
  [0x3c] = "<",   -- less-than (instead of 《)
  [0x3e] = ">",   -- greater-than (instead of 》)
}

-- Punctuation keys that auto-commit while composing. With a partial
-- candidate highlighted (arrow keys / Tab selection), Rime's punctuator
-- would commit only that candidate and drop the rest of the input.
local PARTIAL_PUNCT = {
  [0x2c] = true, [0x2e] = true, [0x21] = true, [0x3a] = true, [0x3b] = true,
  [0x28] = true, [0x29] = true, [0x2f] = true, [0x5f] = true, [0x3c] = true,
  [0x3e] = true, [0x22] = true,
}

local SENTENCE_ENDERS = { ["."] = true, ["!"] = true, ["?"] = true }

-- Ctrl+標點＝臨時翻寬：全羅模式改出全角（漢羅模式的臨時半角走 PUNCT_MAP）
local FULL_PUNCT_MAP = {
  [0x2c] = "，",
  [0x2e] = "。",
  [0x21] = "！",
  [0x3f] = "？",
  [0x3a] = "：",
  [0x3b] = "；",
  [0x28] = "（",
  [0x29] = "）",
}

-- ============================================================
-- Utilities (forwarding to shared data module)
-- ============================================================

local function capitalize_first(text)
  if data_mod then return data_mod.capitalize_first(text) end
  return text
end

local function utf8_len(s)
  if data_mod then return data_mod.utf8_len(s) end
  return 0
end

local function extract_roman(cand, env)
  if data_mod then return data_mod.extract_roman(cand, env.engine.context, env.engine) end
  return nil
end

local function extract_raw_code(cand)
  if data_mod then return data_mod.extract_raw_code(cand) end
  return nil
end

local function format_input_romanization(input, env)
  if data_mod and data_mod.format_input_romanization then
    return data_mod.format_input_romanization(input, env.engine.context:get_option("poj_mode"))
  end
  return nil
end

-- ============================================================
-- Processor
-- ============================================================
-- Select keys never reach this processor while composing: the speller owns
-- every letter and digit, and phah_taibun_input picks with them first.
function M.init(env)
  local config = env.engine.schema.config
  -- Return commits the typed sound (all modes); the 連打 schema opts out so
  -- Return commits the composed sentence through its editor.
  env.return_roman = config:get_string("phah_taibun_commit/return_roman") ~= "false"

  -- ReverseLookup for homophone and reverse lookup feed-back
  env.rev = nil
  local rok, rev
  rok, rev = pcall(function() return ReverseLookup("phah_taibun") end)
  if rok and rev then
    env.rev = rev
  end

  -- Shared state for cross-processor communication
  env.state = data_mod.get_shared_state()
  env.state.last_text = nil
  env.state.last_code = nil
  env.state.capitalize_next = true
end

function M.func(key, env)
  local context = env.engine.context
  local state = env.state

  -- ============================================================
  -- NOT COMPOSING: homophone trigger with '
  -- An empty input with a prediction menu open (librime-predict keeps the
  -- composition alive) is idle too.
  -- ============================================================
  if (not context:is_composing() and not context:has_menu()) or (context.input or "") == "" then
    if key:release() then return 2 end

    if key:repr() == "apostrophe" and state.last_text then
      -- Prefer the reading the user actually selected (stored at commit
      -- time); re-deriving via reverse lookup may return another sound.
      local tl_code = state.last_code
      -- ReverseLookup only when the commit carried no numbered code
      if not tl_code and env.rev then
        local code = env.rev:lookup(state.last_text)
        if code and code ~= "" then
          tl_code = code:match("^(%S+)")
        end
      end
      -- Fallback: hoabun_map
      if not tl_code and data_mod and data_mod.hoabun_to_tl then
        tl_code = data_mod.hoabun_to_tl(state.last_text)
      end
      if tl_code then
        context:push_input(tl_code)
        state.last_text = nil  -- one-shot
        state.last_code = nil
        return 1  -- kAccepted
      end
    end

    -- 標點寬度：全羅→半角；Ctrl+標點＝臨時翻寬（漢羅→半角、全羅→全角）
    local full_roman = context:get_option("full_romanization")
    local repr = key:repr()
    if repr:find("Control+", 1, true) then
      local out
      if full_roman then
        out = FULL_PUNCT_MAP[key.keycode]
      else
        out = PUNCT_MAP[key.keycode]
      end
      if out then
        env.engine:commit_text(out)
        if SENTENCE_ENDERS[out] then
          state.capitalize_next = true
        end
        return 1  -- kAccepted
      end
      return 2  -- kNoop: let the punctuator see the bare key
    end
    if full_roman then
      local punct = PUNCT_MAP[key.keycode]
      if punct then
        env.engine:commit_text(punct)
        if SENTENCE_ENDERS[punct] then
          state.capitalize_next = true
        end
        return 1  -- kAccepted
      end
    end

    -- 漢羅 mode: double-quote alternates “ / ” (one commit per
    -- press). Pair punctuation cannot auto-commit via the punctuator,
    -- so the alternating state lives here (single source: the punctuator
    -- pair is unreachable because this processor runs first); 全羅
    -- keeps the straight ASCII quote through PUNCT_MAP above.
    if not full_roman and key.keycode == 0x22 then
      local quote = state.quote_open and "”" or "“"
      state.quote_open = not state.quote_open
      env.engine:commit_text(quote)
      state.last_text = nil
      return 1  -- kAccepted
    end

    -- Clear last_text on non-modifier keys (not ', not Shift/Ctrl/etc.)
    if key:repr() ~= "apostrophe" and not key:repr():match("^[A-Z]") then
      state.last_text = nil
      state.last_code = nil
    end
    return 2  -- kNoop
  end

  if key:release() then return 2 end

  local input = context.input or ""
  local kc = key.keycode

  -- ============================================================
  -- WILDCARD FEED-BACK: ?pattern → select romanization → push as input
  -- Supports ? at any position: ?iah, si?, s?ah
  -- ============================================================
  if input:find("?", 1, true) and input ~= "?" then
    if kc == 0x20 then  -- space
      local cand = context:get_selected_candidate()
      if cand and cand.type == "wildcard" and cand.text:match("^[a-z]") then
        context:clear()
        context:push_input(cand.text)
        return 1  -- kAccepted
      end
    end
    -- Fall through for other keys
  end

  -- 全羅: a bare ? or ; (the recognizer owns them) is half-width punctuation.
  if kc == 0x20 and (input == "?" or input == ";") and context:get_option("full_romanization") then
    env.engine:commit_text(input)
    if input == "?" then
      state.capitalize_next = true
    end
    context:clear()
    return 1  -- kAccepted
  end

  -- Directory lines of the ` menus open their menu instead of committing text.
  if kc == 0x20 and input_mod then
    local cand = context:get_selected_candidate()
    local dir = cand and input_mod.directory_code(cand)
    if dir then
      context:clear()
      context:push_input(dir)
      return 1  -- kAccepted
    end
  end

  -- ============================================================
  -- REVERSE LOOKUP FEED-BACK: ~zhuyin → select → look up TL → push as input
  -- Uses ReverseLookup first, then hoabun_map (華→台) as fallback
  -- ============================================================
  if input:match("^~") then
    local full_roman = context:get_option("full_romanization")
    local poj = context:get_option("poj_mode")

    local function lookup_tl(text)
      -- hoabun_map first: the candidates here are Mandarin chars, so the
      -- 華→台 map gives the reading people mean (吃→tsiah8, 好→ho2). The
      -- dictionary's first reading for the same char is often a rare literary
      -- one (吃→gut4, 好→hau5).
      if data_mod and data_mod.hoabun_to_tl then
        local tl = data_mod.hoabun_to_tl(text)
        if tl then return tl end
      end
      -- Fallback: ReverseLookup (chars that are Taiwanese themselves, like 食)
      if env.rev then
        local code = env.rev:lookup(text)
        if code and code ~= "" then
          return code:match("^(%S+)")
        end
      end
      return nil
    end

    -- 全羅 mode: directly commit formatted romanization (no feed-back needed,
    -- since all candidates for the same TL code produce the same romanization)
    local function commit_reverse_roman(tl_code)
      local roman = tl_code
      if poj and data_mod then
        roman = data_mod.tl_to_poj(roman)
      end
      if data_mod then
        roman = data_mod.format_romanization(roman)
      end
      if poj and data_mod and data_mod.poj_fix_diacritics then
        roman = data_mod.poj_fix_diacritics(roman)
      end
      if state.capitalize_next then
        roman = capitalize_first(roman)
      end
      env.engine:commit_text(roman)
      state.capitalize_next = false
      context:clear()
      return 1  -- kAccepted
    end

    if kc == 0x20 then  -- space
      local cand = context:get_selected_candidate()
      if cand then
        local tl_code = lookup_tl(cand.text)
        if tl_code then
          if full_roman then
            return commit_reverse_roman(tl_code)
          end
          context:clear()
          context:push_input(tl_code)
          return 1  -- kAccepted
        end
      end
      -- No TL code found: fall through to normal commit
    end
    -- Fall through for other keys or if no TL code
  end

  -- Reading of what a 全羅 commit outputs for `cand` (the highlighted
  -- candidate, which runs to the end of the input): the words confirmed
  -- earlier (連打), then this one. Earlier picks are pruned first (BackSpace
  -- may have reverted them). A sentence composition has no comment; its
  -- reading is the segmented preedit, with word boundaries from the wordlist.
  -- With earlier picks the remainder is re-segmented so boundaries survive.
  local function full_roman_text(cand)
    input_mod.picks_prune(state, cand.start or 0)
    local buffered = input_mod.picks_join(state)
    local roman
    if buffered ~= "" then
      roman = input_mod.sentence_roman(state, context, cand, true) or extract_roman(cand, env)
    else
      roman = extract_roman(cand, env) or input_mod.sentence_roman(state, context, cand, true)
    end
    if roman and buffered ~= "" then
      roman = buffered .. " " .. roman
    end
    return roman
  end

  -- ============================================================
  -- BACKSLASH \：toggle output mode for current candidate
  --   漢羅 mode + \ → output full romanization (全羅)
  --   全羅 mode + \ → output Han-Lo mixed text (漢羅)
  -- A candidate that covers only part of the input is confirmed into the
  -- composition and the rest keeps composing.
  -- ============================================================
  if key:repr() == "backslash" and input_mod then
    local full_roman = context:get_option("full_romanization")
    local cand = context:get_selected_candidate()
    if cand then
      local partial = cand._end and cand._end < #input
      if full_roman then
        -- 全羅 mode: output the Han-Lo display text (cand.text), keeping
        -- any mid-sentence selections buffered as romanization.
        observe(cand) -- 學習此次確認的候選
        if partial then
          input_mod.picks_add(state, cand, cand.text, false)
          context:confirm_current_selection()
          return 1  -- kAccepted
        end
        input_mod.picks_prune(state, cand.start or 0)
        local text = cand.text
        local buffered = input_mod.picks_join(state)
        if buffered ~= "" then
          text = buffered .. " " .. text
        end
        input_mod.picks_reset(state)
        env.engine:commit_text(text)
        context:clear()
        return 1  -- kAccepted
      else
        -- 漢羅 mode: output full romanization; confirmed and marked words
        -- of this composition (手動漢羅) stay in front.
        local roman = extract_roman(cand, env)
        if roman then
          if partial then
            state.mark_roman = roman
            input_mod.commit_candidate(env.engine, state, cand)
            return 1  -- kAccepted
          end
          input_mod.picks_prune(state, cand.start or 0)
          if input_mod.picks_count(state) > 0 then
            input_mod.picks_add(state, cand, roman, true)
            roman = input_mod.picks_mix(state)
          end
          input_mod.picks_reset(state)
          env.engine:commit_text(roman)
          context:clear()
          return 1  -- kAccepted
        end
      end
    end
    return 2
  end

  -- 原文候選由 Lua 直接確認；句首大寫只在全羅（Unikey 式）。
  local origin_cand = kc == 0x20 and context:get_selected_candidate() or nil
  if origin_cand and origin_cand.type == "origin" then
    local roman = origin_cand.text
    if state.capitalize_next and context:get_option("full_romanization") then
      roman = capitalize_first(roman)
    end
    env.engine:commit_text(roman)
    state.capitalize_next = false
    context:clear()
    return 1  -- kAccepted
  end

  -- ============================================================
  -- 手動漢羅 (or backslash-marked words): the confirmed segments assemble as
  -- hanzi plus the marked romanization; Space and punctuation output them
  -- with the hanzi rest. Punctuation is left to the punctuator afterwards,
  -- so it keeps its full-width form.
  -- ============================================================
  if input_mod and (kc == 0x20 or PUNCT_MAP[kc])
     and not key:repr():find("Control+", 1, true)
     and not context:get_option("full_romanization")
     and (context:get_option("hanlo_manual") or input_mod.picks_marked(state)) then
    local sel = context:get_selected_candidate()
    input_mod.picks_prune(state, sel and sel.start or 0)
    if input_mod.picks_count(state) > 0 then
      local _, bytes = input_mod.picks_mix(state)
      local rest = (context:get_commit_text() or ""):sub(bytes + 1)
      local text = input_mod.picks_mix(state, rest)
      input_mod.picks_reset(state)
      env.engine:commit_text(text)
      context:clear()
      if PUNCT_MAP[kc] then
        env.engine:process_key(key)
      end
      return 1  -- kAccepted
    end
  end

  -- ============================================================
  -- 部分選取後按標點：先逐段確認剩下的輸入（各段取首選），整句上屏後
  -- 再重送標點鍵，避免標點把後面的輸入吃掉。
  -- ============================================================
  if input_mod and PARTIAL_PUNCT[kc] and context:has_menu()
     and not key:repr():find("Control+", 1, true)
     and not input:match("^[~`;]") and not input:find("?", 1, true)
     and not input:match("^vv") then
    local cand = context:get_selected_candidate()
    if cand and cand._end and cand._end < #input then
      if input_mod.commit_all(env.engine, state) then
        env.engine:process_key(key)
        return 1  -- kAccepted
      end
      return 2
    end
  end

  -- ============================================================
  -- TRACK last committed character for homophone (all modes)
  -- Store before full_roman check so it works in 漢羅 mode too
  -- ============================================================
  if kc == 0x20 and context:has_menu() then
    local cand = context:get_selected_candidate()
    if cand then
      -- Learn the selection (both modes; origin/readingless candidates
      -- are skipped inside the observer).
      observe(cand)
      -- Only track single characters (useful for homophone)
      if utf8_len(cand.text) == 1 then
        state.last_text = cand.text
        state.last_code = extract_raw_code(cand)
      else
        state.last_text = nil
        state.last_code = nil
      end
    end
  end

  local full_roman = context:get_option("full_romanization")

  -- Return (all modes) commits the sound the user typed, with tone marks,
  -- instead of forcing a dictionary candidate: a quick way to write one
  -- romanized word in 漢羅 text, and it keeps hyphen and light-tone input
  -- usable. Space still commits the highlighted candidate. The composition
  -- preedit keeps syllable spacing (context.input can arrive concatenated
  -- without separators), and the result is segmented into words.
  -- (寫台文・連打 opts out: its Return commits the composed sentence.)
  if env.return_roman and key:repr() == "Return"
     and input ~= "" and not input:match("^[~`;]") and not input:find("?", 1, true)
     and not input:match("^vv") then
    local preedit = context:get_script_text()
    if preedit == "" then
      preedit = input
    end
    local roman = format_input_romanization(preedit, env)
    if roman then
      if state.capitalize_next and full_roman then
        roman = capitalize_first(roman)
      end
      env.engine:commit_text(roman)
      state.capitalize_next = false
      context:clear()
      return 1  -- kAccepted
    end
  end

  -- 漢羅 mode: double-quote while composing commits the composition
  -- plus the alternating “ / ” quote.
  if not full_roman and kc == 0x22
     and not input:match("^~") and not input:find("?", 1, true)
     and not input:match("^`") and not input:match("^;") then
    local text = context:get_commit_text() or ""
    if text ~= "" then
      local quote = state.quote_open and "”" or "“"
      state.quote_open = not state.quote_open
      env.engine:commit_text(text)
      env.engine:commit_text(quote)
      state.last_text = nil
      context:clear()
      return 1  -- kAccepted
    end
  end

  -- 以下只在全羅模式下攔截
  if not full_roman or not input_mod then
    return 2  -- kNoop, let normal processing handle 漢羅 modes
  end

  -- Helper: commit romanization with auto-capitalization
  local function commit_roman(roman)
    if state.capitalize_next then
      roman = capitalize_first(roman)
    end
    env.engine:commit_text(roman)
    state.capitalize_next = false
  end

  -- Handle space → confirm selected candidate with romanization
  if kc == 0x20 then
    local cand = context:get_selected_candidate()
    -- A candidate covering only part of the input is confirmed into the
    -- composition (連打): its reading is buffered, the rest keeps composing.
    if cand and cand._end and cand._end < #input
       and not input:match("^[~`;]") and not input:find("?", 1, true)
       and not input:match("^vv") then
      input_mod.commit_candidate(env.engine, state, cand)
      return 1  -- kAccepted
    end
    local roman = cand and full_roman_text(cand)
    if roman then
      commit_roman(roman)
      input_mod.picks_reset(state)
      context:clear()
      return 1  -- kAccepted
    end
    return 2
  end

  -- Handle punctuation while composing: commit romanization + half-width punctuation
  local punct = PUNCT_MAP[kc]
  if punct and not input:match("^~") and not input:find("?", 1, true) then
    local cand = context:get_selected_candidate()
    local roman = cand and full_roman_text(cand)
    if roman then
      observe(cand) -- 學習此次確認的候選
      commit_roman(roman)
      env.engine:commit_text(punct)
      input_mod.picks_reset(state)
      context:clear()
      if SENTENCE_ENDERS[punct] then
        state.capitalize_next = true
      end
      return 1  -- kAccepted
    end
  end

  return 2  -- kNoop for all other keys
end

return M
