"""PhahTaiBun-Trime.zip: Trime overlay 打包測試.

build_trime_package.py 產出兩種可下載的 overlay, 讓使用者選擇:
  PhahTaiBun-Trime.zip      = 寫台文核心 + 注音 bopomofo_tw (兼 `~` 反查)
  PhahTaiBun-Trime-liur.zip = 再加嘸蝦米 (rime-liur-arch, 附 LIUR-PROVENANCE.txt)
授權對照: 寫台文 MIT; terra_pinyin / bopomofo / zhuyin LGPL (rime/rime-terra-pinyin, rime/rime-bopomofo);
嘸蝦米上游無具名授權檔, 依其 README「基於開源授權發佈」宣告隨包散布並標示來源.
"""

from __future__ import annotations

import hashlib
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parent.parent
SCRIPTS = REPO / "scripts"
LIUR_DIR = Path.home() / "projects" / "rime-liur-arch"
RIME_DATA = Path("/usr/share/rime-data")

REQUIRED_PHAH = [
    "phah_taibun.schema.yaml",
    "phah_taibun_telex.schema.yaml",
    "phah_taibun.dict.yaml",
    "hanlo_rules.yaml",
    "hoabun_map.txt",
    "homograph_hints.txt",
    "lighttone_rules.json",
    "moe700.yaml",
    "phah_taibun.wordlist",
    "phah_taibun.gram",
    "phah_taibun_predict.db",
]

# `~` 注音反查閉包: phah_taibun.dependencies 有 bopomofo_tw,
# bopomofo_tw __include bopomofo.schema, 其 speller 引 zhuyin:/,
# dictionary 就是 terra_pinyin (bopomofo 沒有自己的 dict).
REQUIRED_REVERSE = [
    "terra_pinyin.dict.yaml",
    "bopomofo.schema.yaml",
    "bopomofo_tw.schema.yaml",
    "zhuyin.yaml",
]

REQUIRED_LIUR = [
    "liur.schema.yaml",
    "liur.custom.yaml",
    "liur.extended.dict.yaml",
    "phrases.chtp.dict.yaml",
    "openxiami_TCJP.dict.yaml",
    "openxiami_TradExt.dict.yaml",
    "easy_en.schema.yaml",
    "easy_en.dict.yaml",
    "allbpm.schema.yaml",
    "allbpm.dict.yaml",
    "Mount_bopomo.schema.yaml",
    "Mount_bopomo.extended.dict.yaml",
    "liur_symbols.schema.yaml",
    "liur_symbols.dict.yaml",
    "terra_pinyin_onion.schema.yaml",
    "terra_pinyin_onion.dict.yaml",
    "essay-zh-hant-onion.txt",
]

# 桌面專屬或使用者狀態檔不得進 zip (Android 端無用, 或會破壞 Trime 狀態).
FORBIDDEN_NAMES = {
    "installation.yaml",
    "user.yaml",
    "weasel.custom.yaml",
    "squirrel.custom.yaml",
    "rime_liur_installer.sh",
    "rime_liur_installer.ps1",
    "rime_liur_installer_linux.sh",
    "README.md",
    "default.yaml",
    "configs",
    "fonts",
    "docs",
}

INSTALL_NAME = "INSTALL-Trime.md"


def _build_tree(tmp_path: Path, *, liur: bool) -> Path:
    sys.path.insert(0, str(SCRIPTS))
    from build_trime_package import build_tree

    dest = tmp_path / "tree"
    build_tree(
        dest,
        liur_dir=LIUR_DIR if liur else None,
        rime_data_dir=RIME_DATA,
    )
    return dest


def _rel_names(tree: Path) -> set[str]:
    return {str(p.relative_to(tree)) for p in tree.rglob("*") if p.is_file()}


@pytest.mark.skipif(not RIME_DATA.exists(), reason="需要系統 rime-data (terra_pinyin/bopomofo 反查依賴)")
def test_phah_only_overlay_carries_core_and_reverse_deps(tmp_path: Path) -> None:
    """--no-liur 仍是自足的寫台文 overlay: 核心檔 + 反查閉包 + @next 註冊."""
    tree = _build_tree(tmp_path, liur=False)

    names = _rel_names(tree)
    for name in [*REQUIRED_PHAH, *REQUIRED_REVERSE, INSTALL_NAME, "rime.lua", "default.custom.yaml"]:
        assert name in names, f"缺少 {name}"

    assert len(list((tree / "lua").glob("phah_taibun_*.lua"))) == 25
    assert not list((tree / "lua").glob("liu_*.lua"))

    rime_lua = (tree / "rime.lua").read_text(encoding="utf-8")
    assert 'require("phah_taibun_data")' in rime_lua
    assert "liu_w2c_sorter" not in rime_lua

    patch = yaml.safe_load((tree / "default.custom.yaml").read_text(encoding="utf-8"))["patch"]
    assert patch["schema_list/@next"] == {"schema": "phah_taibun"}
    assert patch["schema_list/@next 1"] == {"schema": "phah_taibun_telex"}
    assert patch["switcher/save_options/@before 0"] == "poj_mode"
    assert patch["switcher/save_options/@next"] == "full_romanization"
    # 與 schema/default.custom.yaml 同一組 (手動漢羅也要記住); emoji 開關每個 session 重設, 不存
    assert patch["switcher/save_options/@next 1"] == "hanlo_manual"
    saved = {v for k, v in patch.items() if k.startswith("switcher/save_options/@")}
    assert "emoji_conversion" not in saved


@pytest.mark.skipif(not RIME_DATA.exists(), reason="需要系統 rime-data (terra_pinyin/bopomofo 反查依賴)")
def test_zip_is_deterministic_and_sorted(tmp_path: Path) -> None:
    """同一份輸入兩次建包必須位元組一致 (PLAN 9-3J), 條目依路徑排序."""
    sys.path.insert(0, str(SCRIPTS))
    from build_trime_package import build_zip

    payloads = []
    for run in range(2):
        tree = _build_tree(tmp_path / f"src{run}", liur=False)
        out = tmp_path / f"PhahTaiBun-Trime-{run}.zip"
        build_zip(tree, out)
        payloads.append(out.read_bytes())
        with zipfile.ZipFile(out) as archive:
            names = archive.namelist()
        assert names == sorted(names)

    assert payloads[0] == payloads[1]


@pytest.mark.skipif(not LIUR_DIR.exists(), reason="需要本地 rime-liur-arch checkout")
def test_liur_closure_is_complete_and_filtered(tmp_path: Path) -> None:
    """嘸蝦米閉包比照 install_windows.ps1 Step 3.5: root + lua + opencc, 桌面檔與字體排除."""
    tree = _build_tree(tmp_path, liur=True)

    names = _rel_names(tree)
    for name in REQUIRED_LIUR:
        assert name in names, f"缺少 {name}"

    # mixed 版 (含英文詞庫) = configs/liur.schema.yaml
    expected = LIUR_DIR / "configs" / "liur.schema.yaml"
    assert (tree / "liur.schema.yaml").read_bytes() == expected.read_bytes()

    # lua 閉包: 根層攤平, lunar_calendar 保子目錄 (同 Windows 安裝器)
    liur_lua_root = {p.name for p in (LIUR_DIR / "lua").glob("*.lua")}
    tree_lua_root = {p.name for p in (tree / "lua").glob("*.lua")}
    assert liur_lua_root <= tree_lua_root
    lunar_src = {p.name for p in (LIUR_DIR / "lua" / "lunar_calendar").iterdir() if p.is_file()}
    lunar_tree = {p.name for p in (tree / "lua" / "lunar_calendar").iterdir() if p.is_file()}
    assert lunar_src == lunar_tree

    # opencc 閉包: liur 整目錄 + 寫台文自帶 emoji 資產
    opencc_src = {p.name for p in (LIUR_DIR / "opencc").iterdir() if p.is_file()}
    opencc_tree = {p.name for p in (tree / "opencc").iterdir() if p.is_file()}
    assert opencc_src <= opencc_tree
    assert {"emoji.json", "emoji_word.txt", "emoji_category.txt"} <= opencc_tree
    assert "liu_w2c.txt" in opencc_tree

    # liu_emoji_filter.lua 讀 lua/data/emoji.txt
    assert "lua/data/emoji.txt" in names

    for forbidden in FORBIDDEN_NAMES:
        assert forbidden not in names, f"不應打包 {forbidden}"
        assert not any(n.startswith(f"{forbidden}/") for n in names), f"不應打包 {forbidden}/"


@pytest.mark.skipif(not LIUR_DIR.exists(), reason="需要本地 rime-liur-arch checkout")
def test_merged_rime_lua_registers_both_suites_once(tmp_path: Path) -> None:
    """rime.lua = 寫台文註冊 + liur 全檔附加; liur 區塊只出現一次 (marker 防重複)."""
    tree = _build_tree(tmp_path, liur=True)
    rime_lua = (tree / "rime.lua").read_text(encoding="utf-8")

    assert 'require("phah_taibun_data")' in rime_lua
    assert rime_lua.count('liu_w2c_sorter = require("liu_w2c_sorter")') == 1
    assert rime_lua.count("registrations appended") == 1
    assert "liu_schema_switch_processor" in rime_lua


@pytest.mark.skipif(not LIUR_DIR.exists(), reason="需要本地 rime-liur-arch checkout")
def test_default_custom_registers_liur_easy_en_and_bopomofo(tmp_path: Path) -> None:
    """Trime 包的 default.custom.yaml 以 @next 追加五個方案, 不覆蓋 Trime 內建清單."""
    tree = _build_tree(tmp_path, liur=True)
    patch = yaml.safe_load((tree / "default.custom.yaml").read_text(encoding="utf-8"))["patch"]

    assert patch["schema_list/@next 2"] == {"schema": "liur"}
    assert patch["schema_list/@next 3"] == {"schema": "easy_en"}
    assert patch["schema_list/@next 4"] == {"schema": "bopomofo_tw"}


@pytest.mark.skipif(not RIME_DATA.exists(), reason="需要系統 rime-data (terra_pinyin/bopomofo 反查依賴)")
def test_install_doc_ships_verbatim_from_packaging_dir(tmp_path: Path) -> None:
    """zip 內 INSTALL-Trime.md 必須逐字來自 packaging/android/ (單一事實來源)."""
    tree = _build_tree(tmp_path, liur=False)

    source = REPO / "packaging" / "android" / INSTALL_NAME
    assert source.exists(), "packaging/android/INSTALL-Trime.md 不存在"
    assert (tree / INSTALL_NAME).read_bytes() == source.read_bytes()


@pytest.mark.skipif(not RIME_DATA.exists(), reason="需要系統 rime-data (terra_pinyin/bopomofo 反查依賴)")
def test_trime_patch_ships_verbatim_and_enables_comment_annotation(tmp_path: Path) -> None:
    """trime.custom.yaml 逐字進包, 且候選註解 (拼音) 預設生效 (A-a).

    桌面版候選一律「漢字+拼音註解」; Trime 內建註解 10sp 太小, 0.9.0 起
    預設放大, 不再是空 patch — 註解與功能列都是寫台文手機輸入的必要操作.
    """
    tree = _build_tree(tmp_path, liur=False)
    patch_file = tree / "trime.custom.yaml"
    assert patch_file.exists(), "trime.custom.yaml 未進包"

    source = REPO / "packaging" / "android" / "trime.custom.yaml"
    assert patch_file.read_bytes() == source.read_bytes()

    patch = yaml.safe_load(patch_file.read_text(encoding="utf-8"))["patch"]
    assert patch["style/comment_position"] == "right"
    assert patch["style/comment_text_size"] >= 12, "註解至少 12sp 才看得清拼音"
    assert patch["style/candidate_view_height"] >= 30, "列高須容納候選字+註解"

    # top 模式範例保留在註解, 供窄螢幕使用者改版; 鍵名須存在於 Trime v3.3.12
    text = patch_file.read_text(encoding="utf-8")
    for key in [
        "style/comment_position",
        "style/comment_height",
        "style/candidate_view_height",
        "style/candidate_padding",
    ]:
        assert f"#   {key}:" in text, f"top 模式範例缺少 {key}"
    assert "48" in text, "top 模式的候選列高度必須給足, 否則註解被裁切"


@pytest.mark.skipif(not RIME_DATA.exists(), reason="需要系統 rime-data (terra_pinyin/bopomofo 反查依賴)")
def test_trime_patch_defines_taigi_function_keys(tmp_path: Path) -> None:
    """preset_keys 定義羅馬字標記與 TL/POJ、漢羅/全羅切換鍵 (A-b/c/e); 無選字模式鍵.

    toggle 的選項名必須是 schema switches 的實際名稱, 且已列入
    default.custom.yaml 的 save_options — Trime 按鍵切換的模式才會跨 session 記憶.
    """
    tree = _build_tree(tmp_path, liur=False)
    patch = yaml.safe_load((tree / "trime.custom.yaml").read_text(encoding="utf-8"))["patch"]
    pk = {k.split("/", 1)[1]: v for k, v in patch.items() if k.startswith("preset_keys/")}
    # 選字無模式(桌面選字鍵隨時有效、手機直接點候選): 毋通閣有送 Tab 的「選字」鍵
    assert "Taigi_Tab" not in pk, "選字模式已取消, 面板毋通留 Tab 選字鍵"
    assert pk["Taigi_Roman"]["send"] == "backslash", "手動漢羅的 \\ 標記鍵"
    # send: SWITCH_CHARSET 是必要條件: Trime 的 CommonKeyboardActionListener
    # 只在 KEYCODE_SWITCH_CHARSET 路徑呼叫 handleSwitchCharset (set_option);
    # 對照內建 Mode_switch preset 的寫法, 少了它 toggle 不會觸發.
    assert pk["Taigi_Poj"]["send"] == "SWITCH_CHARSET"
    assert pk["Taigi_Hanlo"]["send"] == "SWITCH_CHARSET"
    assert pk["Taigi_Poj"]["toggle"] == "poj_mode"
    assert pk["Taigi_Poj"]["states"] == ["TL", "POJ"]
    assert pk["Taigi_Hanlo"]["toggle"] == "full_romanization"
    assert pk["Taigi_Hanlo"]["states"] == ["漢羅", "全羅"]

    switches = yaml.safe_load((REPO / "schema" / "phah_taibun.schema.yaml").read_text(encoding="utf-8"))["switches"]
    names = {s["name"] for s in switches}
    assert {"poj_mode", "full_romanization"} <= names, "toggle 名稱必須對應 schema switch"
    dc = yaml.safe_load((REPO / "schema" / "default.custom.yaml").read_text(encoding="utf-8"))["patch"]
    saved = {v for k, v in dc.items() if k.startswith("switcher/save_options")}
    assert {"poj_mode", "full_romanization"} <= saved, "切換鍵的模式必須會被 save_options 保存"


@pytest.mark.skipif(not RIME_DATA.exists(), reason="需要系統 rime-data (terra_pinyin/bopomofo 反查依賴)")
def test_trime_patch_defines_schema_keyboards_and_panel(tmp_path: Path) -> None:
    """寫台文鍵盤=上游 26 鍵版面+中文鍵長按面板; 其他方案鍵盤零改動 (2026-09-30 定案).

    - 無矮功能列: patch 不得用清單運算 (@next) 修改上游 qwerty/default 鍵盤
    - phah_taibun / phah_taibun_telex 專屬鍵盤 (Trime 依方案 id 配對同名鍵盤),
      版面=上游 26 鍵 (37 keys), 僅中文鍵長按從 Menu 改 Taigi_Panel
    - 面板 taigi_panel 一列六鍵, 寬度和恰為 100 才會自成一列
    - config_version 必須 bump (≠上游 "3.0"), 升級安裝才會重新部署主題
    """
    tree = _build_tree(tmp_path, liur=False)
    patch = yaml.safe_load((tree / "trime.custom.yaml").read_text(encoding="utf-8"))["patch"]

    assert not [k for k in patch if k.startswith(("preset_keyboards/qwerty", "preset_keyboards/default"))], (
        "上游 qwerty/default 鍵盤必須零改動 (其他方案共用)"
    )
    assert patch["config_version"] != "3.0", "主題 config_version 須 bump 才會觸發重部署"
    tong = yaml.safe_load(
        (REPO / "packaging" / "android" / "tongwenfeng.trime.custom.yaml").read_text(encoding="utf-8")
    )
    assert tong["patch"]["config_version"] == patch["config_version"], "兩個主題同步 bump"
    # 版面改了才 bump: 上一版 (面板猶有「選字」Tab 鍵) 是 ptaibun9, 已安裝的主題靠版本號判斷要不要重部署
    assert patch["config_version"] not in ("3.0-ptaibun8", "3.0-ptaibun9"), (
        "鍵盤版面已改, config_version 須高於上一版 ptaibun9"
    )

    for kb in ("phah_taibun", "phah_taibun_telex"):
        keys = patch[f"preset_keyboards/{kb}"]["keys"]
        assert len(keys) == 47, f"{kb} 應為上游 40 鍵版面含數字列 (47 keys)"
        assert any(k.get("click") == "1" for k in keys), f"{kb} 需數字列"
        mode = [k for k in keys if k.get("click") == "Taigi_Mode"]
        assert mode and mode[0]["long_click"] == "Taigi_Panel", f"{kb} 中文鍵長按應開寫台文面板"

    panel = patch["preset_keyboards/taigi_panel"]["keys"]
    assert [k["click"] for k in panel] == [
        "Taigi_Roman",
        "Page_Up",
        "Page_Down",
        "BackToPreviousSyllable",
        "Taigi_Poj",
        "Taigi_Hanlo",
        "Taigi_Manual",
        "Taigi_Menu",
        "Taigi_Back",
    ], "面板=羅/上頁/下頁/刪音節 + TL-POJ/漢全羅/手動漢羅/方案選單/返回"
    assert [sum(k["width"] for k in panel[:4]), sum(k["width"] for k in panel[4:])] == [100, 100], (
        "面板兩列 (4+5 鍵)、每列寬度和 100 才會自成一列"
    )
    assert patch["preset_keys/BackSpace/label"] == "←", "退格鍵面=倒退箭頭"


@pytest.mark.skipif(not RIME_DATA.exists(), reason="需要系統 rime-data (terra_pinyin/bopomofo 反查依賴)")
@pytest.mark.skipif(not LIUR_DIR.exists(), reason="需要本地 rime-liur-arch checkout")
def test_apk_assets_tree_is_full_f2_closure_without_overlay_extras(tmp_path: Path) -> None:
    """--apk-assets 產 Trime 客製 APK 的 assets/shared 內容樹 (F2: 台語+注音+嘸蝦米全包).

    主題=基座+patch 的確定性烘焙成品 (runtime 部署競態不可靠, 見
    _bake_trime_theme); trime.custom.yaml 本身不進 assets; 方案註冊由
    fork 的 DataManager (SCHEMA_LIST_CUSTOM_PATCH) 提供; 授權標示
    (THIRD-PARTY-NOTICES / licenses / LIUR-PROVENANCE) 仍須隨包.
    """
    sys.path.insert(0, str(SCRIPTS))
    import build_trime_package as btp

    dest = btp.build_apk_assets(tmp_path / "shared", liur_dir=LIUR_DIR, rime_data_dir=RIME_DATA)
    names = _rel_names(dest)

    for required in REQUIRED_PHAH + REQUIRED_REVERSE + REQUIRED_LIUR:
        assert required in names, f"APK 閉包缺 {required}"
    assert "lua/phah_taibun_filter.lua" in names
    assert "lua/liu_w2c_sorter.lua" in names, "F2 全包必須含嘸蝦米 lua"
    rime_lua = (dest / "rime.lua").read_text(encoding="utf-8")
    assert rime_lua.count("rime-liur) registrations appended") == 1, "liur 註冊只附加一次"

    for overlay_only in ("INSTALL-Trime.md", "trime.custom.yaml", "default.custom.yaml"):
        assert overlay_only not in names, f"{overlay_only} 不進 APK assets"
    theme = yaml.safe_load((dest / "trime.yaml").read_text(encoding="utf-8"))
    assert theme["config_version"] != "3.0", "烘焙主題需帶 bump 過的 config_version"
    assert theme["preset_keyboards"]["phah_taibun"]["keys"], "烘焙主題需含寫台文鍵盤"
    assert theme["preset_keys"]["BackSpace"]["label"] == "←"
    assert theme["preset_keys"]["Menu"]["send"] == "MENU", "上游 Menu preset 不動"
    assert (dest / "build" / "trime.yaml").read_text(encoding="utf-8") == (dest / "trime.yaml").read_text(
        encoding="utf-8"
    ), "prebuilt fallback (shared/build) 須與主題同步"
    twf = yaml.safe_load((dest / "tongwenfeng.trime.yaml").read_text(encoding="utf-8"))
    assert twf["name"] == "寫台文·精簡", "標準主題名=寫台文·精簡(26鍵)"
    trime_patch = yaml.safe_load((REPO / "packaging" / "android" / "trime.custom.yaml").read_text(encoding="utf-8"))[
        "patch"
    ]
    assert trime_patch["name"] == "寫台文·數字列", "預設主題名=寫台文·數字列(40鍵含數字列)"
    kb40 = trime_patch["preset_keyboards/phah_taibun"]["keys"]
    assert any(k.get("click") == "1" for k in kb40), "預設主題鍵盤含數字列"
    twf_text = (dest / "tongwenfeng.trime.yaml").read_text(encoding="utf-8")
    assert "标准" not in twf_text.split("patch")[0], "不得殘留簡體主題名"
    assert twf["preset_keyboards"]["phah_taibun"]["keys"], "標準主題也需寫台文鍵盤 (schema-id 配對)"
    assert twf["preset_keys"]["BackSpace"]["label"] == "←"
    assert (dest / "build" / "tongwenfeng.trime.yaml").read_text(encoding="utf-8") == (
        dest / "tongwenfeng.trime.yaml"
    ).read_text(encoding="utf-8"), "標準主題 prebuilt fallback 同步"
    assert "THIRD-PARTY-NOTICES.txt" in names
    assert "licenses/LGPL-3.0.txt" in names
    assert "LIUR-PROVENANCE.txt" in names


@pytest.mark.skipif(not RIME_DATA.exists(), reason="需要系統 rime-data (terra_pinyin/bopomofo 反查依賴)")
@pytest.mark.skipif(not LIUR_DIR.exists(), reason="需要本地 rime-liur-arch checkout")
def test_baked_themes_render_candidates_and_comments_in_iansui(tmp_path: Path) -> None:
    """候選+註解用芫荽: 系統字型無 𪜶 (U+2A736) 等台文用字, 候選顯示 X (2026-10-16 回報).
    字型名必須是 YAML 序列 — Trime 3.3.12 GeneralStyle 只讀 `.sequence`, 純量
    `candidate_font: han.ttf` 會變空清單、整個退回系統字型. 鍵盤字型不換 (按鍵字細).
    芫荽缺的字由 Trime 字型鏈尾的系統 sans-serif 補.
    """
    sys.path.insert(0, str(SCRIPTS))
    import build_trime_package as btp

    dest = btp.build_apk_assets(tmp_path / "shared", liur_dir=LIUR_DIR, rime_data_dir=RIME_DATA)
    for name in ("trime.yaml", "tongwenfeng.trime.yaml"):
        style = yaml.safe_load((dest / name).read_text(encoding="utf-8"))["style"]
        assert style["candidate_font"] == ["Iansui-Regular.ttf"], f"{name} 候選字型"
        assert style["comment_font"] == ["Iansui-Regular.ttf"], f"{name} 註解字型"
        assert style["key_font"] == "symbol.ttf", f"{name} 鍵盤字型維持上游"


_DISPLAY_KEYS = {"label", "name", "label_symbol", "preview"}


def _display_strings(node: object, path: str = "") -> list[tuple[str, str]]:
    """主題內使用者看會著的文字: label/name/label_symbol/preview、Enter 鍵文字、符號表分類名."""
    out: list[tuple[str, str]] = []
    if isinstance(node, dict):
        is_symbol = node.get("type") == "SYMBOL"
        for key, value in node.items():
            here = f"{path}/{key}"
            if isinstance(value, str) and (key in _DISPLAY_KEYS or path.endswith("/enter_labels")):
                out.append((here, value))
            elif is_symbol and key == "keys" and isinstance(value, list):
                out += [(f"{here}[]", name) for item in value if isinstance(item, dict) for name in item]
            else:
                out += _display_strings(value, here)
    elif isinstance(node, list):
        for index, item in enumerate(node):
            out += _display_strings(item, f"{path}[{index}]")
    return out


@pytest.mark.skipif(not LIUR_DIR.is_dir() or not RIME_DATA.is_dir(), reason="需要 liur checkout 佮系統 rime-data")
def test_apk_schemas_wire_the_reranker_with_its_model(tmp_path: Path) -> None:
    """重排外掛靠 schema 內底的 filter、max_sentences 佮模型檔; 欠一項就恬恬仔退做無重排。"""
    sys.path.insert(0, str(SCRIPTS))
    import build_trime_package as btp

    dest = btp.build_apk_assets(tmp_path / "shared", liur_dir=LIUR_DIR, rime_data_dir=RIME_DATA)
    for name in btp.RANK_SCHEMAS:
        config = yaml.safe_load((dest / name).read_text(encoding="utf-8"))
        assert config["engine"]["filters"][0] == "phah_rank_filter", name  # 改字的 filter 頭前
        assert config["translator"]["max_sentences"] > 1, name
        assert config["phah_rank"]["top"] >= 2, name
    assert (dest / "phah_taibun.rank").read_bytes() == btp.RANK_MODEL.read_bytes()


@pytest.mark.skipif(not RIME_DATA.exists(), reason="需要系統 rime-data (terra_pinyin/bopomofo 反查依賴)")
@pytest.mark.skipif(not LIUR_DIR.exists(), reason="需要本地 rime-liur-arch checkout")
def test_apk_display_text_is_traditional_taiwan(tmp_path: Path) -> None:
    """App 看會著的字攏愛台灣繁體 (2026-10-16 使用者要求): 上游主題 tongwenfeng 是簡體.

    干焦換顯示欄位; 鍵 id、click/send/text 指令毋通改, 若無 click: 符号 揣無 preset key.
    方案開關狀態轉換了後兩態愛猶原分會開 (汉字 → 簡化字, 毋是 漢字).
    """
    sys.path.insert(0, str(SCRIPTS))
    import build_trime_package as btp

    tw = btp.to_zh_tw
    assert tw("寫台文") == "寫台文" and tw("发送") == "傳送" and tw("菜单") == "選單"
    assert tw("尸") == "尸", "倉頡字根毋通變 屍"
    assert tw("詞組") == "詞組", "s2twp 詞彙轉換會錯 (詞組→片語), 袂使用"

    dest = btp.build_apk_assets(tmp_path / "shared", liur_dir=LIUR_DIR, rime_data_dir=RIME_DATA)
    for name in ("trime.yaml", "tongwenfeng.trime.yaml"):
        theme = yaml.safe_load((dest / name).read_text(encoding="utf-8"))
        simplified = [(p, s) for p, s in _display_strings(theme) if tw(s) != s]
        assert not simplified, f"{name} 猶有簡體/中國用語: {simplified[:10]}"
    twf = yaml.safe_load((dest / "tongwenfeng.trime.yaml").read_text(encoding="utf-8"))
    assert twf["preset_keys"]["Return2"]["label"] == "回車"
    assert twf["preset_keys"]["paste_clip"]["label"] == "貼上"
    assert twf["style"]["enter_labels"]["send"] == "傳送"
    assert twf["preset_keys"]["符号"] == {"text": "{Escape}/fh", "label": "符號", "functional": False}, (
        "id 佮指令愛原在"
    )
    symbol_tabs = [k for item in twf["liquid_keyboard"]["symbollist"]["keys"] for k in item]
    assert "符號" in symbol_tabs and "電腦" in symbol_tabs

    # liur.schema.yaml 有 tab 註解 (librime 收, PyYAML 袂收) → 逐行看 name:/states: (含區塊清單)
    for schema in ("liur.schema.yaml", "bopomofo.schema.yaml"):
        lines = (dest / schema).read_text(encoding="utf-8").splitlines()
        labels = [lines[i][start:].split("#")[0].strip() for i, start in btp.schema_display_lines(lines)]
        assert labels, schema
        assert all(tw(label) == label for label in labels), f"{schema} {labels}"
        for label in labels:
            if label.startswith("["):
                states = [s.strip() for s in label.strip("[]").split(",")]
                assert len(set(states)) == len(states), f"{schema} 開關兩態袂使仝款: {states}"
    bopomofo = (dest / "bopomofo.schema.yaml").read_text(encoding="utf-8")
    assert "- 簡化字" in bopomofo and "- 傳統漢字" in bopomofo, "區塊清單的開關狀態嘛愛轉"


@pytest.mark.skipif(not RIME_DATA.exists(), reason="需要系統 rime-data (terra_pinyin/bopomofo 反查依賴)")
@pytest.mark.skipif(not LIUR_DIR.exists(), reason="需要本地 rime-liur-arch checkout")
def test_cli_apk_assets_mode_exits_zero(tmp_path: Path) -> None:
    """--apk-assets 走 CLI 也通: 產出目錄存在且無 zip 副產物."""
    sys.path.insert(0, str(SCRIPTS))
    import build_trime_package as btp

    dest = tmp_path / "assets-shared"
    rc = btp.main(
        [
            "--with-liur",
            "--apk-assets",
            str(dest),
            "--liur-dir",
            str(LIUR_DIR),
            "--rime-data-dir",
            str(RIME_DATA),
        ]
    )
    assert rc == 0
    assert (dest / "phah_taibun.schema.yaml").is_file()
    assert (dest / "rime.lua").is_file()


@pytest.mark.skipif(shutil.which("rime_deployer") is None, reason="需要系統 rime_deployer")
def test_deployer_smoke_builds_all_registered_schemas(tmp_path: Path) -> None:
    """真 librime 引擎部署整個 overlay: 寫台文與注音必過; 有 liur checkout 時連嘸蝦米也驗."""
    with_liur = LIUR_DIR.exists()
    tree = _build_tree(tmp_path, liur=with_liur)
    staging = tmp_path / "build"

    # smoke 部署的就是最終含授權載荷的 overlay
    assert (tree / "THIRD-PARTY-NOTICES.txt").exists()
    assert (tree / "licenses" / "LGPL-3.0.txt").exists()

    result = subprocess.run(
        ["rime_deployer", "--build", str(tree), str(RIME_DATA), str(staging)],
        capture_output=True,
        text=True,
        timeout=1800,
    )
    assert result.returncode == 0, result.stdout + result.stderr

    compiled_schemas = [
        "phah_taibun.schema.yaml",
        "phah_taibun_telex.schema.yaml",
        "bopomofo_tw.schema.yaml",
    ]
    if with_liur:
        compiled_schemas += ["liur.schema.yaml", "easy_en.schema.yaml"]
    for compiled in compiled_schemas:
        assert (staging / compiled).exists(), f"部署產物缺少 {compiled}"
    assert (staging / "default.yaml").exists()


@pytest.mark.skipif(not RIME_DATA.exists(), reason="需要系統 rime-data (terra_pinyin/bopomofo 反查依賴)")
def test_cli_default_bundle_is_the_liur_free_variant(tmp_path: Path) -> None:
    """預設產物 = 不含嘸蝦米的輕量包; 要嘸蝦米必須明確 --with-liur (使用者自選)."""
    output = tmp_path / "release.zip"
    result = subprocess.run(
        [sys.executable, str(SCRIPTS / "build_trime_package.py"), "--output", str(output)],
        capture_output=True,
        text=True,
        timeout=600,
    )
    assert result.returncode == 0, result.stdout + result.stderr

    with zipfile.ZipFile(output) as archive:
        names = archive.namelist()

    assert "phah_taibun.schema.yaml" in names
    assert "bopomofo_tw.schema.yaml" in names
    assert "THIRD-PARTY-NOTICES.txt" in names
    assert "licenses/LGPL-3.0.txt" in names
    assert "licenses/GPL-3.0.txt" in names
    assert "LICENSE-PhahTaiBun.txt" in names
    assert "trime.custom.yaml" in names
    assert "liur.schema.yaml" not in names
    assert "LIUR-PROVENANCE.txt" not in names
    assert not any(name.startswith("lua/liu_") for name in names)
    # opencc/ 現在是寫台文自帶的 Emoji 資產 (rime-emoji, LGPL-3.0),
    # 預設包就要有; 嘸蝦米的 liur 變體檔案仍不在.
    assert "opencc/emoji.json" in names
    assert "opencc/emoji_word.txt" in names
    assert "opencc/emoji_category.txt" in names


def test_cli_with_liur_naming_does_not_clobber_the_light_bundle() -> None:
    """--with-liur 未指定 --output 時輸出加 -liur 後綴 (release 靠此分流), 指定則尊重使用者."""
    sys.path.insert(0, str(SCRIPTS))
    import build_trime_package as btp

    default = Path("/repo/dist/PhahTaiBun-Trime.zip")
    assert btp._resolve_output(default, with_liur=True, is_default=True) == Path("/repo/dist/PhahTaiBun-Trime-liur.zip")
    assert btp._resolve_output(default, with_liur=False, is_default=True) == default
    explicit = Path("/tmp/my.zip")
    assert btp._resolve_output(explicit, with_liur=True, is_default=False) == explicit


@pytest.mark.skipif(not LIUR_DIR.exists(), reason="需要本地 rime-liur-arch checkout")
def test_liur_bundle_records_provenance(tmp_path: Path) -> None:
    """--with-liur 的包必須附 provenance: remote, commit, 上游譜系與授權宣告; 不含機器路徑."""
    tree = _build_tree(tmp_path, liur=True)
    notice = (tree / "LIUR-PROVENANCE.txt").read_text(encoding="utf-8")

    assert "source remote: https://github.com/soanseng/rime-liur-arch" in notice
    assert "commit:" in notice
    assert "upstream: ryanwuson/rime-liur" in notice
    assert "license:" in notice
    assert "基於開源授權發佈" in notice
    assert "source path:" not in notice


@pytest.mark.skipif(not RIME_DATA.exists(), reason="需要系統 rime-data (terra_pinyin/bopomofo 反查依賴)")
def test_third_party_notices_and_license_texts_are_bundled(tmp_path: Path) -> None:
    sys.path.insert(0, str(SCRIPTS))
    from build_trime_package import build_zip

    tree = _build_tree(tmp_path, liur=False)
    archive_path = build_zip(tree, tmp_path / "release.zip")

    with zipfile.ZipFile(archive_path) as archive:
        names = set(archive.namelist())
        for required in [
            "THIRD-PARTY-NOTICES.txt",
            "LICENSE-PhahTaiBun.txt",
            "licenses/LGPL-3.0.txt",
            "licenses/GPL-3.0.txt",
        ]:
            assert required in names, f"缺少 {required}"
        notice = archive.read("THIRD-PARTY-NOTICES.txt").decode("utf-8")
        lgpl = archive.read("licenses/LGPL-3.0.txt").decode("utf-8")
        gpl = archive.read("licenses/GPL-3.0.txt").decode("utf-8")
        project_license = archive.read("LICENSE-PhahTaiBun.txt").decode("utf-8")

        # notice 標示的雜湊必須等於封裝內實際位元組, 否則標示形同虛設
        for name in REQUIRED_REVERSE:
            digest = hashlib.sha256(archive.read(name)).hexdigest()
            assert digest in notice, f"{name} 的 sha256 未標示或與封裝內容不符"

    assert "LGPL-3.0" in notice
    assert "https://github.com/rime/rime-bopomofo" in notice
    assert "https://github.com/rime/rime-terra-pinyin" in notice
    assert "GONG Chen <chen.sst@gmail.com>" in notice
    assert "Kunki Chiu <cokunhui@gmail.com>" in notice
    assert "未做任何修改" in notice

    assert "GNU LESSER GENERAL PUBLIC LICENSE" in lgpl
    assert "Version 3, 29 June 2007" in lgpl
    assert "GNU GENERAL PUBLIC LICENSE" in gpl
    assert "MIT License" in project_license


def test_schemas_use_express_editor_for_direct_commit() -> None:
    """A-d 釘住: 選字(含點擊候選)涵蓋全部輸入必須直接上屏.

    librime ConcreteEngine::OnSelect (engine.cc) 只在 _auto_commit 開啟時 commit,
    而 _auto_commit 由 Editor 建構子設定: fluency_editor=false(點候選只進組字,
    需再按空白)、express_editor=true。上游 luna_pinyin(逐詞)= express_editor。
    真機重現與修復見 rime-trime-taigi fix(schema) commit(Solana Seeker 驗證)。
    """
    for name in ("phah_taibun.schema.yaml", "phah_taibun_telex.schema.yaml"):
        processors = yaml.safe_load((REPO / "schema" / name).read_text(encoding="utf-8"))["engine"]["processors"]
        assert "express_editor" in processors, f"{name} 缺 express_editor — 點候選不會直接上屏(A-d)"
        assert "fluency_editor" not in processors, f"{name} 殘留 fluency_editor — 點候選只進組字(A-d)"


def test_fluency_variant_keeps_continuous_composition() -> None:
    """桌面連打保留: phah_taibun_fluency 變體必須用 fluency_editor.

    整句連打逐詞選字(選字確認進組字累積、Enter/空白整句上屏)= fluency_editor
    語意; 主案兩個 schema 用 express_editor(A-d 直接上屏), 連打工作流由本
    變體延續(上游 luna_pinyin vs luna_pinyin_fluency 同款分工)。
    """
    processors = yaml.safe_load((REPO / "schema" / "phah_taibun_fluency.schema.yaml").read_text(encoding="utf-8"))[
        "engine"
    ]["processors"]
    assert "fluency_editor" in processors, "phah_taibun_fluency 缺 fluency_editor — 連打選字語意消失"
    assert "express_editor" not in processors, "phah_taibun_fluency 不應是 express_editor — 那就與主案重複"
    fluency = yaml.safe_load((REPO / "schema" / "phah_taibun_fluency.schema.yaml").read_text(encoding="utf-8"))
    assert fluency["__include"].startswith("phah_taibun.schema.yaml"), "變體必須繼承主案(其餘設定不重複)"


def _taigi_keyboards(theme: dict) -> dict[str, dict]:
    boards = theme["preset_keyboards"]
    return {name: boards[name] for name in ("phah_taibun", "phah_taibun_telex", "taigi_panel")}


def test_baked_themes_share_taigi_touch_ux(tmp_path: Path) -> None:
    """兩個主題 (預設數字列 / 標準 26 鍵) 的手機 UX 一致: 退格左滑刪音節、組字中 Enter 標明送羅馬字、
    中文鍵面是「台文」、面板含手動漢羅切換; 引用到的鍵名都真的有定義 (拼錯的鍵名 Trime 會靜靜當成普通字元)."""
    sys.path.insert(0, str(SCRIPTS))
    import build_trime_package as btp

    btp._bake_trime_themes(tmp_path)
    for name in ("trime.yaml", "tongwenfeng.trime.yaml"):
        theme = yaml.safe_load((tmp_path / name).read_text(encoding="utf-8"))
        keys_defined = theme["preset_keys"]
        boards = _taigi_keyboards(theme)

        assert keys_defined["Taigi_Mode"]["states"] == ["台文", "西文"], name
        assert (keys_defined["Taigi_Mode"]["toggle"], keys_defined["Taigi_Mode"]["send"]) == (
            "ascii_mode",
            "SWITCH_CHARSET",
        ), name
        # 共用的 Mode_switch 不得改鍵面: 嘸蝦米/注音方案在同一主題也用它
        assert keys_defined["Mode_switch"]["states"] == ["中文", "西文"], f"{name} Mode_switch 必須維持上游"
        assert keys_defined["BackToPreviousSyllable"]["send"] == "Control+BackSpace", "桌面 Ctrl+Backspace 對應鍵"
        assert keys_defined["BackToPreviousSyllable"]["label"] == "刪音節", name
        assert keys_defined["Taigi_Return"]["send"] == "Return" and keys_defined["Taigi_Return"]["label"] == "羅馬字"
        manual = keys_defined["Taigi_Manual"]
        assert (manual["toggle"], manual["send"]) == ("hanlo_manual", "SWITCH_CHARSET"), name
        assert manual["states"] == ["自動漢羅", "手動漢羅"], name

        for kb in ("phah_taibun", "phah_taibun_telex"):
            keys = boards[kb]["keys"]
            backspace = next(k for k in keys if k.get("click") == "BackSpace")
            assert backspace["swipe_left"] == "BackToPreviousSyllable", f"{name}/{kb} 退格左滑=刪音節"
            enter = next(k for k in keys if k.get("click") == "Return")
            assert enter["composing"] == "Taigi_Return", f"{name}/{kb} 組字中 Enter 鍵面=羅馬字"
        # 其他方案共用的 Return1 不得被改 (嘸蝦米/注音的 Enter 語意不同)
        assert keys_defined["Return1"]["send"] == "Return"
        assert keys_defined["Return1"]["label"] != "羅馬字"

        referenced = set()
        for board in boards.values():
            for key in board["keys"]:
                referenced |= {
                    v for k, v in key.items() if k in ("click", "long_click", "composing") and isinstance(v, str)
                }
                referenced |= {v for k, v in key.items() if k.startswith("swipe_") and isinstance(v, str)}
        custom = {v for v in referenced if v.startswith("Taigi_") or v == "BackToPreviousSyllable"}
        assert custom, name
        assert custom <= set(keys_defined), f"{name} 引用了未定義的鍵: {custom - set(keys_defined)}"
