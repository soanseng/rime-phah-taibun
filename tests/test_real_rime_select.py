"""真引擎測試揀選: 改啥物就跑相對應的, 毋過袂使漏掉會影響結果的改動。"""

from scripts.real_rime_select import ALL, ARTICLES, CORE, NAER, PREDICT, select


def test_engine_inputs_run_every_real_engine_test():
    """字典、搭配表、方案、harness、排序相關的 Lua 改著, 語料棘輪攏可能變: 全套。"""
    for path in (
        "schema/phah_taibun.dict.yaml",
        "schema/phah_taibun.gram",
        "schema/phah_taibun.schema.yaml",
        "lua/phah_taibun_data.lua",
        "lua/phah_taibun_filter.lua",
        "tests/rime_smoke.cpp",
    ):
        assert select([path]) == list(ALL), path


def test_menu_lua_and_emoji_only_run_the_behavior_suite():
    assert select(["lua/phah_taibun_date.lua"]) == [CORE]
    assert select(["opencc/emoji_taigi.txt", "rime.lua"]) == [CORE]


def test_baselines_and_own_files_run_their_test_only():
    assert select(["tests/fixtures/article_baseline.json"]) == [ARTICLES]
    assert select(["tests/fixtures/naer_typing_baseline.json"]) == [NAER]
    assert select(["schema/phah_taibun_predict.db"]) == [PREDICT]
    assert select(["tests/fixtures/sentence_baseline.json", PREDICT]) == [CORE, PREDICT]


def test_changes_outside_the_engine_run_nothing():
    assert select(["docs/index.html", "README.md", "scripts/install_linux.sh", "extension/content.js"]) == []
