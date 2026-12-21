# ruff: noqa: RUF001, RUF002, RUF003
"""phah_taibun_menus：六个特殊輸入 translator 合一个（每个 lua_translator 每鍵固定約 2.5 毫秒）。

合併袂使改變行為：逐个子模組照原順序初始化佮呼叫；無出貨的模組（網頁版無 emoji_menu）略過。
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]

SCRIPT = r"""
local log = {}
local function stub(name, with_init)
  return function()
    local m = { func = function(input, seg, env)
      log[#log + 1] = name .. ":" .. input .. ":" .. tostring(env.shared)
    end }
    if with_init then m.init = function(env) log[#log + 1] = name .. ":init"; env.shared = (env.shared or 0) + 1 end end
    return m
  end
end
package.preload["phah_taibun_help"] = stub("help", true)
package.preload["phah_taibun_date"] = stub("date", true)
package.preload["phah_taibun_symbols"] = stub("symbols", true)
-- emoji_menu 刁意無提供：require 失敗愛略過，毋是整个 translator 死去
package.preload["phah_taibun_wildcard"] = stub("wildcard", true)
package.preload["phah_taibun_phrase"] = stub("phrase", false)

local menus = dofile("lua/phah_taibun_menus.lua")
local env = {}
menus.init(env)
menus.func("vvh", {}, env)
print(table.concat(log, " "))
log = {}
menus.func("`", {}, env)
menus.func("`", {}, env)
print(table.concat(log, " "))
"""


def test_menus_initialises_and_calls_each_present_module_in_order():
    result = subprocess.run(["lua", "-"], input=SCRIPT, capture_output=True, text=True, cwd=ROOT, check=False)
    assert result.returncode == 0, result.stderr
    typed_text, typed_backtick = result.stdout.strip().splitlines()
    # 符號選單資料大（常駐會拖慢每鍵），等頭擺按 ` 才載入、才 init；一般輸入毋載入伊。
    assert typed_text == "help:init date:init wildcard:init help:vvh:3 date:vvh:3 wildcard:vvh:3 phrase:vvh:3"
    assert typed_backtick == (
        "help:`:3 date:`:3 symbols:init symbols:`:4 wildcard:`:4 phrase:`:4 "
        "help:`:4 date:`:4 symbols:`:4 wildcard:`:4 phrase:`:4"
    )


def test_menus_propagates_a_load_error_of_a_present_module():
    script = r"""
package.preload["phah_taibun_help"] = function() error("boom in help") end
local ok, err = pcall(dofile, "lua/phah_taibun_menus.lua")
print(ok, tostring(err))
"""
    result = subprocess.run(["lua", "-"], input=script, capture_output=True, text=True, cwd=ROOT, check=False)
    assert result.returncode == 0, result.stderr
    assert result.stdout.startswith("false"), result.stdout
    assert "boom in help" in result.stdout


def test_both_schemas_use_the_merged_translator_instead_of_six():
    for name in ("phah_taibun", "phah_taibun_telex"):
        translators = yaml.safe_load((ROOT / "schema" / f"{name}.schema.yaml").read_text(encoding="utf-8"))["engine"][
            "translators"
        ]
        lua = [t for t in translators if t.startswith("lua_translator")]
        assert lua == ["lua_translator@*phah_taibun_menus"], (name, lua)
