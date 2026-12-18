"""Tests for Rime schema settings that affect candidate generation."""

from pathlib import Path

import yaml


def test_main_translator_learns_and_composes_without_inventing_user_words():
    """The IME must personalise, compose unknown phrases, but never memorise junk.

    Users type out-of-dictionary phrases (e.g. kio-tiann) and short sentences
    and select each syllable's word one by one. Notes on the three flags:

    - enable_user_dict True  -> picked words rise in ranking over time (learning)
    - enable_encoder  False  -> commits are NOT encoded into new user phrases
    - enable_sentence True   -> intent flag: keep composition enabled. librime's
      script_translator composes unknown phrases unconditionally since 1.6
      (verified in 1.6.0/1.7.3/1.8.5/1.9.0/1.11.2/1.13.1 sources; the flag is
      only consulted by table_translator), so the behavioural contract is
      pinned by the real-engine tests, not this YAML value.
    """
    schema = yaml.safe_load(Path("schema/phah_taibun.schema.yaml").read_text(encoding="utf-8"))

    translator = schema["translator"]

    assert translator["enable_user_dict"] is True
    assert translator["enable_encoder"] is False
    assert translator["enable_sentence"] is True


def test_origin_filter_runs_last_before_uniquifier():
    """The raw-romanization fallback candidate must land at the very end of the list.

    It is appended by phah_taibun_origin, which therefore has to sit after the
    candidate-transforming filters and immediately before the uniquifier (so a
    duplicate of an existing candidate is still de-duped).
    """
    schema = yaml.safe_load(Path("schema/phah_taibun.schema.yaml").read_text(encoding="utf-8"))

    filters = schema["engine"]["filters"]
    origin = "lua_filter@*phah_taibun_origin"

    assert origin in filters
    assert filters.index(origin) == filters.index("uniquifier") - 1


def test_speller_accepts_hyphen_for_romanization_input():
    """Hyphen must be accepted for multi-syllable and light-tone input."""
    schema = yaml.safe_load(Path("schema/phah_taibun.schema.yaml").read_text(encoding="utf-8"))

    speller = schema["speller"]

    assert "-" in speller["alphabet"]
    assert "-" in speller["delimiter"]


def test_schema_does_not_enable_unbundled_english_or_emoji_assets():
    """Every enabled schema component must be installable from the release payload."""
    schema = yaml.safe_load(Path("schema/phah_taibun.schema.yaml").read_text(encoding="utf-8"))

    assert "melt_eng" not in schema["schema"].get("dependencies", [])
    assert "table_translator@melt_eng" not in schema["engine"]["translators"]
    assert "simplifier@emoji" not in schema["engine"]["filters"]
    assert all(switch["name"] != "emoji" for switch in schema["switches"])
    assert "emoji" not in schema


def test_shortcut_docs_only_advertise_switches_enabled_by_the_schema():
    """F4/Ctrl+` documentation must not expose removed optional switches."""
    docs = [
        Path("README.md").read_text(encoding="utf-8"),
        Path("docs/quickstart-card.md").read_text(encoding="utf-8"),
        Path("docs/user-guide.md").read_text(encoding="utf-8"),
    ]
    shortcut_lines = [
        line
        for document in docs
        for line in document.splitlines()
        if line.startswith("|") and ("F4" in line or "Ctrl+`" in line)
    ]

    assert shortcut_lines
    assert all("emoji" not in line.lower() for line in shortcut_lines)
    assert "| ㄐ | j | l |" not in docs[2]
    assert "POJ 的點右音 `o͘` 請打 `oo`" in docs[1]
    assert "POJ 的點右音 `o͘` 請打 `oo`" in docs[2]
    assert "| 元音 | `oo` | `oo` | `oo` / `o͘` |" in docs[1]
    assert "| 元音 | `oo` | `oo` | `oo` / `o͘` |" in docs[2]


def test_documented_lua_module_count_matches_release_payload():
    """The public module count must track every Lua file shipped by installers."""
    module_count = len(list(Path("lua").glob("phah_taibun_*.lua")))
    readme = Path("README.md").read_text(encoding="utf-8")
    guide = Path("docs/user-guide.md").read_text(encoding="utf-8")

    assert f"lua-{module_count}%20modules" in readme
    assert any("Lua 擴充模組" in line and f"{module_count} 個" in line for line in readme.splitlines())
    assert any("Lua 模組" in line and f"{module_count} 個" in line for line in guide.splitlines())


def test_docs_describe_unbundled_optional_assets_as_not_enabled():
    """Release docs must not present rime-ice assets as built-in features."""
    readme = Path("README.md").read_text(encoding="utf-8")
    quickstart = Path("docs/quickstart-card.md").read_text(encoding="utf-8")
    guide = Path("docs/user-guide.md").read_text(encoding="utf-8")
    docs = "\n".join((readme, quickstart, guide))

    assert "| **英文混打** | 內建" not in docs
    assert "直接打英文單字" not in docs
    assert "正式安裝包沒有綁定 rime-ice" in guide
    assert any("未內建" in line and "Ctrl+Space" in line for line in readme.splitlines())
    # Emoji stance (0.10): bundled from rime-emoji (LGPL-3.0) with an F4
    # toggle; docs must present it as bundled, not as an unbundled asset.
    assert any(line.startswith("| **Emoji** | 內建") for line in readme.splitlines())
    assert any(line.startswith("| **Emoji** | 內建") for line in guide.splitlines())


def test_output_mode_choices_persist_across_sessions_and_restarts():
    """F4-selected output modes (TL/POJ, Han/Lo, auto/manual mix) persist.

    The schema must not set reset on these switches (that would force the
    default every time the schema is activated), and default.custom.yaml must
    list them under switcher/save_options so librime stores the state in
    user.yaml and restores it on new sessions.
    """
    schema = yaml.safe_load(Path("schema/phah_taibun.schema.yaml").read_text(encoding="utf-8"))
    switches = {s["name"]: s for s in schema["switches"]}

    for option in ("poj_mode", "full_romanization", "hanlo_manual"):
        assert option in switches
        assert "reset" not in switches[option]

    custom = yaml.safe_load(Path("schema/default.custom.yaml").read_text(encoding="utf-8"))
    saved = {value for key, value in custom["patch"].items() if key.startswith("switcher/save_options/")}
    assert saved == {"poj_mode", "full_romanization", "hanlo_manual"}  # emoji: reset 1 wins over a saved value


def test_telex_schema_shares_main_dictionary_and_normalizes_input():
    """寫台文(Telex) is an input-layer variant: same dict, Telex spellings in.

    The Telex schema must reuse the main dictionary (one canonical numeric-TL
    source of truth, one user dict) and must normalize input through the
    phah_taibun_telex Lua processor before the speller sees it. The ph→f
    fuzzy derive is forbidden here: f is the Telex syllable-hyphen key.
    """
    schema = yaml.safe_load(Path("schema/phah_taibun_telex.schema.yaml").read_text(encoding="utf-8"))

    assert schema["schema"]["schema_id"] == "phah_taibun_telex"
    assert schema["translator"]["dictionary"] == "phah_taibun"
    assert schema["translator"]["prism"] == "phah_taibun_telex"

    algebra = "\n".join(schema["speller"]["algebra"])
    assert "derive/ph/f/" not in algebra
    assert "derive/^tsh/zh/" in algebra
    assert "derive/^ts/z/" in algebra
    assert algebra.index("derive/^tsh/zh/") < algebra.index("derive/^ts/z/")

    processors = schema["engine"]["processors"]
    assert processors[0] == "lua_processor@*phah_taibun_telex"


def test_f_means_hyphen_never_ph_fuzzy():
    """f 的唯一意義是音節連字符, 不再是 ph 的模糊拼寫.

    台語 ph = 送氣 [pʰ] (等同英文 p), 沒有 [f] 音, ph/f 模糊在語音上就是
    錯的; 且 Telex 已把 f 當連字符, 文檔若再說主方案 f=ph 會自相矛盾
    (v0.9.4 使用者回報). 兩個方案的 algebra 都不得有 ph/f, 文檔也不得再
    宣稱主方案提供 f 模糊.
    """
    for schema_path in ("schema/phah_taibun.schema.yaml", "schema/phah_taibun_telex.schema.yaml"):
        schema = yaml.safe_load(Path(schema_path).read_text(encoding="utf-8"))
        algebra = "\n".join(schema["speller"]["algebra"])
        assert "derive/ph/f/" not in algebra, schema_path

    guide = Path("docs/user-guide.md").read_text(encoding="utf-8")
    assert "`ph`/`f` 模糊" not in guide
    assert "`f` 仍是 `ph` 模糊" not in guide
    assert "`f` 模糊拼寫只在" not in guide


def test_hyphen_is_composable_for_manual_light_tone():
    """-- 可直接鍵入手動輕聲連字: 兩個方案的 speller 都收 -.

    主方案沒有 Telex processor 代打連字符, 使用者要打「Súi--ah!」的
    手動輕聲就得連按兩個 -; alphabet 不含 - 的話 -- 根本進不了組字列.
    Telex 方案另由 f/-- 正規化覆蓋 (tests/test_telex_parser.py 的 ff 案例).
    """
    for schema_path in ("schema/phah_taibun.schema.yaml", "schema/phah_taibun_telex.schema.yaml"):
        speller = yaml.safe_load(Path(schema_path).read_text(encoding="utf-8"))["speller"]
        assert "-" in speller["alphabet"], schema_path
        assert "-" in speller["delimiter"], schema_path


def test_brackets_page_everywhere_select_char_removed():
    """`[`/`]` 在所有選單一律翻頁; 以詞定字 (select_char) 已整體移除.

    select_char 曾攔在 key_binder 之前, 把字典候選第 1 頁的 [ ] 拿去
    以詞定字, 造成翻頁只在 ` 選單與第 2 頁生效 (使用者觀察: 只有 Emoji
    能翻). 移除模組後 [ ] 由 key_binder 的 has_menu 綁定統一翻頁.
    """
    for schema_path in ("schema/phah_taibun.schema.yaml", "schema/phah_taibun_telex.schema.yaml"):
        schema = yaml.safe_load(Path(schema_path).read_text(encoding="utf-8"))
        assert "lua_processor@*phah_taibun_select_char" not in schema["engine"]["processors"], schema_path
        assert "phah_taibun_select_char" not in schema, schema_path  # config block too
        bindings = "\n".join(str(b) for b in schema["key_binder"]["bindings"])
        assert "'accept': 'bracketleft', 'send': 'Page_Up'" in bindings, schema_path
        assert "'accept': 'bracketright', 'send': 'Page_Down'" in bindings, schema_path


def test_telex_schema_is_registered_alongside_the_main_schema():
    """Fresh installs get both schemas from default.custom.yaml and rime.lua."""
    custom = yaml.safe_load(Path("schema/default.custom.yaml").read_text(encoding="utf-8"))
    patch = custom["patch"]
    schemas = [entry["schema"] for key, entry in patch.items() if key.startswith("schema_list/")]

    assert "phah_taibun" in schemas
    assert "phah_taibun_telex" in schemas

    rime_lua = Path("rime.lua").read_text(encoding="utf-8")
    assert 'phah_taibun_telex = require("phah_taibun_telex")' in rime_lua


def test_main_schema_does_not_load_the_telex_processor():
    """The 寫台文(台) schema keeps its exact current input behavior."""
    schema = yaml.safe_load(Path("schema/phah_taibun.schema.yaml").read_text(encoding="utf-8"))

    assert all("telex" not in p for p in schema["engine"]["processors"])


def test_emoji_conversion_is_wired_and_default_on():
    """Emoji (rime-emoji, LGPL-3.0): 兩方案都掛 simplifier@emoji_conversion,
    開關預設開, 資產在 opencc/ 且附授權標示."""
    for schema_name in ("phah_taibun", "phah_taibun_telex"):
        schema = yaml.safe_load(Path(f"schema/{schema_name}.schema.yaml").read_text(encoding="utf-8"))
        filters = schema["engine"]["filters"]
        assert "simplifier@emoji_conversion" in filters, schema_name
        assert filters.index("simplifier@emoji_conversion") < filters.index("lua_filter@*phah_taibun_origin"), (
            schema_name
        )
        emoji_switch = next((s for s in schema["switches"] if s["name"] == "emoji_conversion"), None)
        assert emoji_switch is not None and emoji_switch.get("reset") == 1, schema_name

    custom = yaml.safe_load(Path("schema/default.custom.yaml").read_text(encoding="utf-8"))
    saved = [value for key, value in custom["patch"].items() if key.startswith("switcher/save_options")]
    # reset: 1 re-applies on every session, so a saved value could never survive;
    # the switch is documented as not remembered (like prediction).
    assert saved and "emoji_conversion" not in saved


def test_prediction_is_wired_in_both_schemas_with_the_shipped_db():
    """librime-predict: processor 佇 key_binder 頭前, translator 佇輸入翻譯頭前 (上游講法),
    開關預設開 (reset 1: 每擺啟用方案就開, 所以毋入 save_options), predictor 指著出貨的 db 檔, 選預測了後袂連續預測。"""
    for schema_name in ("phah_taibun", "phah_taibun_telex"):
        schema = yaml.safe_load(Path(f"schema/{schema_name}.schema.yaml").read_text(encoding="utf-8"))
        processors = schema["engine"]["processors"]
        assert processors.index("predictor") < processors.index("key_binder"), schema_name
        assert schema["engine"]["translators"][0] == "predict_translator", schema_name
        switch = next(s for s in schema["switches"] if s["name"] == "prediction")
        assert switch["reset"] == 1, schema_name
        assert schema["predictor"]["db"] == "phah_taibun_predict.db", schema_name
        assert schema["predictor"]["max_iterations"] == 1, schema_name
    assert Path("schema/phah_taibun_predict.db").is_file()
    custom = yaml.safe_load(Path("schema/default.custom.yaml").read_text(encoding="utf-8"))
    assert "prediction" not in custom["patch"].values()  # reset 1 would override a saved choice anyway


def test_emoji_opencc_assets_are_vendored_with_attribution():
    """opencc/ 內含 rime-emoji 三檔 + LGPL 授權與作者標示."""
    opencc = Path("opencc")
    for name in ("emoji.json", "emoji_word.txt", "emoji_category.txt"):
        assert (opencc / name).is_file(), name
    # 台語詞 -> Emoji 是本專案資料; schema 用 phah_emoji.json 同時載入兩份, rime-emoji 原檔維持原樣
    for name in ("phah_emoji.json", "emoji_taigi.txt"):
        assert (opencc / name).is_file(), name
    for schema in ("phah_taibun", "phah_taibun_telex"):
        text = Path(f"schema/{schema}.schema.yaml").read_text(encoding="utf-8")
        assert "opencc_config: phah_emoji.json" in text, schema
    attribution = "\n".join(p.read_text(encoding="utf-8") for p in (opencc.glob("*LICENSE*") or []) if p.is_file())
    assert "LESSER GENERAL PUBLIC LICENSE" in attribution
    assert "雪齋" in attribution or "rime-emoji" in attribution


def test_rime_lua_registers_every_schema_lua_component():
    """舊版 librime-lua 無 @* 語法: schema 用著的 Lua 模組攏愛佇 rime.lua 註冊做全域。"""
    import re

    rime_lua = Path("rime.lua").read_text(encoding="utf-8")
    registered = set(re.findall(r'^(\w+)\s*=\s*require\("\1"\)', rime_lua, re.M))
    used = set()
    for schema in Path("schema").glob("phah_taibun*.schema.yaml"):
        used |= set(re.findall(r"lua_\w+@\*(\w+)", schema.read_text(encoding="utf-8")))
    assert used - registered == set()


def test_sentence_composition_uses_the_shipped_octagram_grammar():
    """組句看前後文: grammar/language 指向出貨的 phah_taibun.gram, 同音詞攏愛予搭配表比。

    max_homophones 預設 1: 仝一个無調拼音干焦用權重上懸的詞組句, 搭配表
    (今仔日 + 暗時) 根本無機會比 — 真引擎實測 暗示 贏 暗時 (國教院開發集
    第一候選漢字 17% → 33% 是兩个設定做伙才有)。
    """
    gram = Path("schema/phah_taibun.gram").read_bytes()
    assert gram.startswith(b"Rime::Grammar/1.0")
    for name in ("phah_taibun", "phah_taibun_telex"):
        schema = yaml.safe_load(Path(f"schema/{name}.schema.yaml").read_text(encoding="utf-8"))
        assert schema["grammar"]["language"] == "phah_taibun", name
        assert schema["translator"]["max_homophones"] > 1, name


def _schema(name: str) -> dict:
    return yaml.safe_load(Path(f"schema/{name}.schema.yaml").read_text(encoding="utf-8"))


def test_prediction_menu_keeps_brackets_as_text_keys():
    """librime-predict keeps a menu open on empty input: [ ] must type 「」 then, not page."""
    for name in ("phah_taibun", "phah_taibun_telex"):
        bindings = _schema(name)["key_binder"]["bindings"]
        for key in ("bracketleft", "bracketright"):
            predicting = next(
                i for i, b in enumerate(bindings) if b["when"] == "predicting" and b["accept"] == key
            )
            paging = next(i for i, b in enumerate(bindings) if b["when"] == "has_menu" and b["accept"] == key)
            assert bindings[predicting]["send"] == key, name
            assert predicting < paging, name


def test_fluency_variant_predicts_and_returns_the_composed_sentence():
    """連打: has the prediction switch, so it needs the predictor; Return commits the sentence."""
    fluency = _schema("phah_taibun_fluency")
    processors = fluency["engine"]["processors"]
    assert processors.index("predictor") < processors.index("key_binder")
    assert fluency["phah_taibun_commit"]["return_roman"] is False
    # the version comes from the included main schema, never a second literal
    assert "version" not in fluency["schema"]
    assert _schema("phah_taibun")["schema"]["version"] == _schema("phah_taibun_telex")["schema"]["version"]


def test_dead_scaffolding_is_out_of_the_schemas():
    """The pass-through synonym filter and the dictionary-less melt_eng block do nothing."""
    for name in ("phah_taibun", "phah_taibun_telex"):
        schema = _schema(name)
        assert "lua_filter@*phah_taibun_synonym" not in schema["engine"]["filters"], name
        assert "melt_eng" not in schema, name
