-- phah_taibun_menus.lua
-- 六个「特殊輸入才有候選」的 translator 合做一个：按鍵說明 (vvh)、台語日期 (vvjit)、
-- 符號選單 (`)、Emoji 分類 (`e)、萬用查字 (?)、造詞 (;)。
--
-- 為啥物合：librime-lua 每个 lua_translator 每鍵佇 Lua filter 鍊頭前攏有固定成本
-- （實測每个約 2.5 毫秒，空函式嘛仝款；六个就是 15 毫秒，佔每鍵一半）。合做一个
-- 干焦付一擺。逐个子模組猶是原本的檔案，各自判斷輸入，無符合就直接 return。
-- 順序 = 原本 schema 內 translator 的順序。
-- 網頁版無出貨 emoji_menu（資料太大），該模組就略過。

local M = {}

local NAMES = {
  "phah_taibun_help",
  "phah_taibun_date",
  "phah_taibun_symbols",
  "phah_taibun_emoji_menu",
  "phah_taibun_wildcard",
  "phah_taibun_phrase",
}

-- 只略過「檔案無出貨」（require 講 module not found）；檔案佇咧但載入出錯愛直接
-- 報錯，毋才袂規个功能靜靜仔消失。
local subs = {}
for _, name in ipairs(NAMES) do
  local ok, mod = pcall(require, name)
  if ok then
    subs[#subs + 1] = mod
  elseif not tostring(mod):find("module '" .. name .. "' not found", 1, true) then
    error(mod, 0)
  end
end

function M.init(env)
  for _, mod in ipairs(subs) do
    if mod.init then mod.init(env) end
  end
end

function M.func(input, seg, env)
  for _, mod in ipairs(subs) do
    mod.func(input, seg, env)
  end
end

function M.fini(env)
  for _, mod in ipairs(subs) do
    if mod.fini then mod.fini(env) end
  end
end

return M
