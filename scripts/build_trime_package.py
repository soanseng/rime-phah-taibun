#!/usr/bin/env python3
"""Build PhahTaiBun-Trime.zip - a ready-to-extract Rime user-data overlay for Android frontends.

Default bundle (redistributable):
- phah_taibun core (schema/, lua/, rime.lua)
- `~` reverse-lookup closure from rime shared data: terra_pinyin dictionary plus
  bopomofo/bopomofo_tw/zhuyin, since bopomofo.schema uses terra_pinyin as its
  dictionary (there is no separate bopomofo dict upstream)

Variant bundle (--with-liur -> PhahTaiBun-Trime-liur.zip, shipped in parallel):
- adds the boshiamy (liur) closure from a rime-liur-arch checkout: same file set
  as install_windows.ps1 Step 3.5 (root files, lua/ flattened, lunar_calendar/
  subdir kept, opencc/ copied, configs/liur.schema.yaml -> liur.schema.yaml mixed)
- upstream carries no named license file; its README declares
  "本專案基於開源授權發佈". The project owner opted to redistribute it with
  LIUR-PROVENANCE.txt recording source repo, commit and that declaration;
  if the upstream ever attaches formal license terms, those take precedence.

The output zip mirrors a Rime user directory root. Entries are sorted and
timestamps fixed, so repeated builds are byte-identical (PLAN 9-3J).

Usage:
    uv run python scripts/build_trime_package.py                     # PhahTaiBun-Trime.zip
    uv run python scripts/build_trime_package.py --with-liur         # PhahTaiBun-Trime-liur.zip
    uv run python scripts/build_trime_package.py --output dist/x.zip --tree-only dist/tree
"""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

import yaml
from ruamel.yaml import YAML as _RuamelYAML
from ruamel.yaml.comments import CommentedMap
from ruamel.yaml.scalarstring import ScalarString

import opencc

_yaml_rt = _RuamelYAML(typ="rt")
_yaml_rt.preserve_quotes = True
_yaml_rt.width = 4096
# s2tw 干焦換字形 (s2twp 的詞彙轉換會錯: 詞組→片語、項目→專案); 中國用語用下面詞表
_s2tw = opencc.OpenCC("s2tw")
_ZH_TW_PHRASES = {
    "搜索": "搜尋",
    "粘贴": "貼上",
    "菜单": "選單",
    "默认": "預設",
    "设置": "設定",
    "发送": "傳送",
    "半角": "半形",
    "全角": "全形",
    "字符": "字元",
    "界面": "介面",
    "组件": "元件",
    "組件": "元件",
    "程序": "程式",
    "文档": "文件",
    "信息": "資訊",
    "网络": "網路",
    "视频": "影片",
    "屏幕": "螢幕",
}
# OpenCC 會改、毋過台灣本底按呢寫的字: 台 (寫台文品牌), 尸 (倉頡字根 S 鍵)
_ZH_TW_KEEP = re.compile("([台尸])")

# APK 看會著的主題欄位 (鍵 id、click/send/text 指令毋改, 若無 preset key 揣無)
DISPLAY_KEYS = {"label", "name", "label_symbol", "preview"}
_SCHEMA_LABEL_KEY = re.compile(r"^(\s*(?:name|states):)(.*)$")
_SCHEMA_LIST_ITEM = re.compile(r"^(\s*-\s+)(.*)$")


def to_zh_tw(text: str) -> str:
    """簡體/中國用語 → 台灣繁體: 詞表換中國用語, OpenCC s2tw 換字形, 台/尸 保留."""
    for source, target in _ZH_TW_PHRASES.items():
        text = text.replace(source, target)
    return "".join(part if _ZH_TW_KEEP.fullmatch(part) else _s2tw.convert(part) for part in _ZH_TW_KEEP.split(text))


def _traditionalize_display(node: object, parent_key: object = None) -> None:
    """烘焙主題的顯示文字轉台灣繁體 (上游 tongwenfeng 主題是簡體; 2026-10-16 使用者要求)."""
    if isinstance(node, dict):
        is_symbol = node.get("type") == "SYMBOL"
        for key in list(node):
            value = node[key]
            if isinstance(value, str) and (key in DISPLAY_KEYS or parent_key == "enter_labels"):
                converted = to_zh_tw(value)
                if converted != value:
                    node[key] = type(value)(converted) if isinstance(value, ScalarString) else converted
            elif is_symbol and key == "keys" and isinstance(value, list):
                # 符號表 keys: [{分類名: '/代碼'}] — 分類名是顯示文字
                for index, item in enumerate(value):
                    if isinstance(item, dict):
                        renamed = CommentedMap((to_zh_tw(k), v) for k, v in item.items())
                        if isinstance(item, CommentedMap) and item.fa.flow_style():
                            renamed.fa.set_flow_style()
                        value[index] = renamed
            else:
                _traditionalize_display(value, key)
    elif isinstance(node, list):
        for item in node:
            _traditionalize_display(item)


def schema_display_lines(lines: list[str]) -> list[tuple[int, int]]:
    """方案檔顯示文字: name:/states: 行佮 states: 下底的區塊清單項 → [(行號, 文字起點)]."""
    found = []
    in_states_block = False
    for index, line in enumerate(lines):
        if in_states_block:
            item = _SCHEMA_LIST_ITEM.match(line)
            if item:
                found.append((index, len(item.group(1))))
                continue
            in_states_block = False
        key = _SCHEMA_LABEL_KEY.match(line)
        if key:
            if key.group(2).strip():
                found.append((index, len(key.group(1))))
            else:
                in_states_block = key.group(1).strip() == "states:"
    return found


def _traditionalize_schema_labels(dest: Path) -> list[str]:
    """方案名佮開關狀態轉台灣繁體 (逐行, 其他內容原封); 回傳有改的檔名 (授權標示用)."""
    changed = []
    for path in sorted(dest.glob("*.schema.yaml")):
        lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
        out = list(lines)
        for index, start in schema_display_lines(lines):
            out[index] = lines[index][:start] + to_zh_tw(lines[index][start:])
        if out != lines:
            path.write_text("".join(out), encoding="utf-8")
            changed.append(path.name)
    return changed


REPO_ROOT = Path(__file__).resolve().parent.parent

# phah_taibun_fluency(連打變體)為桌面限定 — 由各平台安裝器出貨並註冊,
# 不進 Trime 打包(_default_custom_yaml/DataManager 未註冊=打包了也選不到)。
PHAH_SCHEMA_FILES = [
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

PHAH_OPENCC_FILES = [
    "emoji.json",
    "emoji_word.txt",
    "emoji_category.txt",
]

# 本專案自己的 opencc 資料 (非 rime-emoji): 台語詞 -> Emoji, 來源見 scripts/taigi_emoji.tsv
PHAH_OWN_OPENCC_FILES = ["emoji_taigi.txt", "phah_emoji.json"]

# LGPL-3.0 來源: rime-emoji (opencc 資料檔)
PHAH_OPENCC_SOURCES = {
    "emoji.json": (
        "rime-emoji",
        "https://github.com/rime/rime-emoji",
        "雪齋 <leoyoontsaw@gmail.com>",
        "Emoji 候選資料 (OpenCC 設定)",
    ),
    "emoji_word.txt": (
        "rime-emoji",
        "https://github.com/rime/rime-emoji",
        "雪齋 <leoyoontsaw@gmail.com>",
        "Emoji 候選資料 (詞彙映射)",
    ),
    "emoji_category.txt": (
        "rime-emoji",
        "https://github.com/rime/rime-emoji",
        "雪齋 <leoyoontsaw@gmail.com>",
        "Emoji 候選資料 (分類映射)",
    ),
}

REVERSE_LOOKUP_FILES = [
    "terra_pinyin.dict.yaml",
    "bopomofo.schema.yaml",
    "bopomofo_tw.schema.yaml",
    "zhuyin.yaml",
]

# LGPL-3.0 來源: 檔案 -> (專案, repo, Debian/Ubuntu 套件, 著作權人, 併入本包的說明)
REVERSE_SOURCES = {
    "bopomofo.schema.yaml": (
        "rime-bopomofo",
        "https://github.com/rime/rime-bopomofo",
        "rime-data-bopomofo",
        "GONG Chen <chen.sst@gmail.com>",
        "",
    ),
    "bopomofo_tw.schema.yaml": (
        "rime-bopomofo",
        "https://github.com/rime/rime-bopomofo",
        "rime-data-bopomofo",
        "GONG Chen <chen.sst@gmail.com>",
        "",
    ),
    "zhuyin.yaml": (
        "rime-bopomofo",
        "https://github.com/rime/rime-bopomofo",
        "rime-data-bopomofo",
        "GONG Chen <chen.sst@gmail.com>",
        "",
    ),
    "terra_pinyin.dict.yaml": (
        "rime-terra-pinyin",
        "https://github.com/rime/rime-terra-pinyin",
        "rime-data-terra-pinyin",
        "GONG Chen <chen.sst@gmail.com>, Kunki Chiu <cokunhui@gmail.com>",
        "schema data refined from Chewing (LGPL), OpenCC (Apache-2.0),"
        " Android Pinyin IME (Apache-2.0) and moedict.tw (CC0-1.0)",
    ),
}

THIRD_PARTY_NOTICE = "THIRD-PARTY-NOTICES.txt"
LICENSE_DIR = "licenses"
PROJECT_LICENSE = "LICENSE-PhahTaiBun.txt"
LICENSE_TEXTS = {
    "LGPL-3.0.txt": "LGPL-3",
    "GPL-3.0.txt": "GPL-3",
}

# 桌面前端專屬或使用者狀態檔, 不進 Android zip.
LIUR_ROOT_EXCLUDE = {
    ".gitignore",
    "README.md",
    "default.custom.yaml",
    "installation.yaml",
    "rime.lua",
    "rime_liur_installer.sh",
    "rime_liur_installer.ps1",
    "rime_liur_installer_linux.sh",
    "squirrel.custom.yaml",
    "user.yaml",
    "weasel.custom.yaml",
}

LIUR_SCHEMA_SOURCE = "configs/liur.schema.yaml"
LIUR_PROVENANCE = "LIUR-PROVENANCE.txt"
RIME_LUA_MARKER = "liu_w2c_sorter"
INSTALL_DOC = "INSTALL-Trime.md"
TRIME_PATCH = "trime.custom.yaml"
TRIME_UPSTREAM = "trime.upstream.yaml"  # 上游基座 (osfans/trime v3.3.13, 釘住)
TONGWENFENG_UPSTREAM = "tongwenfeng.upstream.yaml"  # 標準主題基座 (上游 v3.3.13, 釘住)
TONGWENFENG_PATCH = "tongwenfeng.trime.custom.yaml"  # 標準主題特化 patch (theme id=tongwenfeng.trime)
APK_ASSET_EXCLUDED = (INSTALL_DOC, TRIME_PATCH, "default.custom.yaml")
ZIP_TIMESTAMP = (1980, 1, 1, 0, 0, 0)


def _copy_file(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dst)


def _default_custom_yaml(include_liur: bool) -> str:
    schemas = ["phah_taibun", "phah_taibun_telex"]
    if include_liur:
        schemas += ["liur", "easy_en"]
    schemas.append("bopomofo_tw")

    lines = [
        "# default.custom.yaml - 寫台文 Trime 包 (scripts/build_trime_package.py 產生)",
        "# @next 附加: 保留前端內建 default.yaml 的方案清單, 不整檔覆蓋",
        "patch:",
    ]
    for index, schema in enumerate(schemas):
        key = "schema_list/@next" if index == 0 else f"schema_list/@next {index}"
        lines += [f"  {key}:", f"    schema: {schema}"]
    # 與 schema/default.custom.yaml 同一組; emoji_conversion 每個 session 都重設 (reset: 1), 不放進來.
    lines += [
        "  switcher/save_options/@before 0: poj_mode",
        "  switcher/save_options/@next: full_romanization",
        "  switcher/save_options/@next 1: hanlo_manual",
    ]
    return "\n".join(lines) + "\n"


def _merge_rime_lua(phah_lua: str, liur_lua: str) -> str:
    """寫台文註冊在前, liur 全檔附加在後; marker 已存在則不重複附加."""
    merged = phah_lua.rstrip("\n")
    if RIME_LUA_MARKER in merged:
        return merged + "\n"
    block = liur_lua.strip("\n")
    return f"{merged}\n\n-- liu (rime-liur) registrations appended - same strategy as install_windows.ps1\n\n{block}\n"


def _git_value(liur_dir: Path, *args: str) -> str:
    try:
        result = subprocess.run(
            ["git", "-C", str(liur_dir), *args],
            capture_output=True,
            text=True,
            check=False,
            timeout=15,
        )
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    value = result.stdout.strip()
    return value if result.returncode == 0 and value else "unknown"


def _package_version(package: str) -> str:
    try:
        result = subprocess.run(
            ["dpkg-query", "-W", "-f=${Version}", package],
            capture_output=True,
            text=True,
            check=False,
            timeout=15,
        )
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    version = result.stdout.strip()
    return version if result.returncode == 0 and version else "unknown"


def _write_third_party_notices(dest: Path, *, rime_data_dir: Path, common_licenses_dir: Path) -> None:
    """LGPL-3.0 標示義務: 完整授權全文 + 逐檔來源/著作權/雜湊.

    LGPL-3.0 以引用方式納入 GPL-3.0, 因此兩份全文都要附.
    """
    license_dir = dest / LICENSE_DIR
    license_dir.mkdir(parents=True, exist_ok=True)
    for target, source in LICENSE_TEXTS.items():
        source_path = common_licenses_dir / source
        if not source_path.is_file():
            raise SystemExit(f"錯誤, 找不到 {source_path}: LGPL-3.0 需要附上授權全文 (用 --common-licenses-dir 指定)")
        _copy_file(source_path, license_dir / target)

    _copy_file(REPO_ROOT / "LICENSE", dest / PROJECT_LICENSE)

    lines = [
        "PhahTaiBun-Trime.zip 第三方授權標示 / third-party notices",
        "=" * 60,
        "",
        "本包含有下列專案的未修改檔案, 皆為 GNU Lesser General Public License v3.0",
        "(LGPL-3.0); 授權全文見 licenses/LGPL-3.0.txt 與 licenses/GPL-3.0.txt",
        "(LGPL-3.0 以引用方式納入 GPL-3.0, 故兩份一併附上).",
        "",
        f"檔案取自系統 rime 共享資料夾: {rime_data_dir}",
        "未做任何修改; 原始碼見下列 repository.",
        "",
    ]
    for name in PHAH_OPENCC_FILES:
        project, repository, holders, note = PHAH_OPENCC_SOURCES[name]
        digest = hashlib.sha256((dest / "opencc" / name).read_bytes()).hexdigest()
        lines += [
            f"檔案 file      : opencc/{name}",
            f"  專案 project : {project}",
            f"  repository   : {repository}",
            f"  著作權 owners: {holders}",
            "  授權 license : LGPL-3.0",
            f"  sha256       : {digest}",
            f"  說明 note    : {note} (未修改, 原樣重散布)",
        ]
    for name in REVERSE_LOOKUP_FILES:
        project, repository, package, holders, note = REVERSE_SOURCES[name]
        digest = hashlib.sha256((dest / name).read_bytes()).hexdigest()
        lines += [
            f"檔案 file      : {name}",
            f"  專案 project : {project}",
            f"  repository   : {repository}",
            f"  著作權 owners: {holders}",
            "  授權 license : LGPL-3.0",
            f"  來源 package : {package} {_package_version(package)}",
            f"  sha256       : {digest}",
        ]
        if note:
            lines.append(f"  備註 note    : {note}")
        lines.append("")

    lines += [
        "寫台文自己的程式與設定 (lua/, rime.lua, schema/*.schema.yaml, default.custom.yaml,",
        f"INSTALL-Trime.md) 為 MIT 授權, 見 {PROJECT_LICENSE}.",
        "字典與統計資料 (schema/phah_taibun.dict.yaml, phah_taibun.gram, phah_taibun_predict.db,",
        "hanlo_rules.yaml, moe700.yaml, opencc/ 等) 混合多種授權, 逐來源條款見",
        f"{PROJECT_LICENSE} 的資料來源對照表.",
    ]
    (dest / THIRD_PARTY_NOTICE).write_text("\n".join(lines) + "\n", encoding="utf-8")


def _write_liur_provenance(dest: Path, liur_dir: Path) -> None:
    """記錄 liur 來源, commit 與上游宣告, 作為隨包散布的來源標示."""
    lines = [
        "rime-liur-arch provenance / 嘸蝦米檔案集來源標示",
        "source remote: https://github.com/soanseng/rime-liur-arch",
        f"commit: {_git_value(liur_dir, 'rev-parse', 'HEAD')}",
        "",
        "upstream: ryanwuson/rime-liur (via soanseng/rime-liur-arch)",
        "license: 上游未附具名授權檔 (GitHub license API 為 null), README 僅宣告",
        "         「本專案基於開源授權發佈，歡迎使用和改進」。",  # noqa: RUF001 - 上游 README 逐字引用
        "         本專案依該宣告隨包散布並標示來源; 若上游日後補上正式授權條款,",
        "         以其條款為準。",
    ]
    (dest / LIUR_PROVENANCE).write_text("\n".join(lines) + "\n", encoding="utf-8")


def _copy_liur(dest: Path, liur_dir: Path) -> None:
    if not liur_dir.is_dir():
        raise SystemExit(f"錯誤, 找不到 rime-liur-arch: {liur_dir} (用 --liur-dir 指定)")

    for src in sorted(liur_dir.iterdir()):
        if src.is_file() and src.name not in LIUR_ROOT_EXCLUDE:
            _copy_file(src, dest / src.name)

    lua_dir = liur_dir / "lua"
    for src in sorted(lua_dir.glob("*.lua")):
        _copy_file(src, dest / "lua" / src.name)
    lunar_dir = lua_dir / "lunar_calendar"
    if lunar_dir.is_dir():
        for src in sorted(lunar_dir.iterdir()):
            if src.is_file():
                _copy_file(src, dest / "lua" / "lunar_calendar" / src.name)
    # liu_emoji_filter.lua 讀 lua/data/emoji.txt
    data_dir = lua_dir / "data"
    if data_dir.is_dir():
        for src in sorted(data_dir.iterdir()):
            if src.is_file():
                _copy_file(src, dest / "lua" / "data" / src.name)

    opencc_dir = liur_dir / "opencc"
    if opencc_dir.is_dir():
        for src in sorted(opencc_dir.iterdir()):
            if src.is_file():
                _copy_file(src, dest / "opencc" / src.name)

    schema_src = liur_dir / LIUR_SCHEMA_SOURCE
    if not schema_src.is_file():
        raise SystemExit(f"錯誤, 找不到 {schema_src}")
    _copy_file(schema_src, dest / "liur.schema.yaml")

    _write_liur_provenance(dest, liur_dir)


def build_tree(
    dest: Path,
    *,
    liur_dir: Path | None,
    rime_data_dir: Path,
    common_licenses_dir: Path = Path("/usr/share/common-licenses"),
) -> Path:
    """把 overlay 檔案樹寫到 dest; liur_dir 為 None 時只打包可再散布的內容."""
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)

    for name in PHAH_SCHEMA_FILES:
        _copy_file(REPO_ROOT / "schema" / name, dest / name)

    for src in sorted((REPO_ROOT / "lua").glob("*.lua")):
        _copy_file(src, dest / "lua" / src.name)

    for name in REVERSE_LOOKUP_FILES:
        src = rime_data_dir / name
        if not src.is_file():
            raise SystemExit(f"錯誤, 找不到反查依賴 {src} (用 --rime-data-dir 指向共享資料夾)")
        _copy_file(src, dest / name)

    for name in [*PHAH_OPENCC_FILES, *PHAH_OWN_OPENCC_FILES]:
        src = REPO_ROOT / "opencc" / name
        if not src.is_file():
            raise SystemExit(f"錯誤, 找不到 opencc 資料 {src}")
        _copy_file(src, dest / "opencc" / name)

    _write_third_party_notices(dest, rime_data_dir=rime_data_dir, common_licenses_dir=common_licenses_dir)

    rime_lua = (REPO_ROOT / "rime.lua").read_text(encoding="utf-8")
    if liur_dir is not None:
        rime_lua = _merge_rime_lua(rime_lua, (liur_dir / "rime.lua").read_text(encoding="utf-8"))
    (dest / "rime.lua").write_text(rime_lua, encoding="utf-8")

    (dest / "default.custom.yaml").write_text(_default_custom_yaml(liur_dir is not None), encoding="utf-8")
    _copy_file(REPO_ROOT / "packaging" / "android" / INSTALL_DOC, dest / INSTALL_DOC)
    _copy_file(REPO_ROOT / "packaging" / "android" / TRIME_PATCH, dest / TRIME_PATCH)

    if liur_dir is not None:
        _copy_liur(dest, liur_dir)

    return dest


def _bake_theme(dest: Path, base_file: str, patch_file: str, out_name: str) -> None:
    """上游基座 + patch → 合併版主題, 寫兩處: shared/<out> (部署源頭) 與
    shared/build/<out> (prebuilt fallback).

    確定性烘焙 (不走 Trime runtime patch): 實測首次主題部署有啟動競態
    (librime deployer 模組晚於主題初始化註冊, "unknown deployment task")
    且 ConfigFileUpdate 可能跳過重編; DataManager.resolveDeployedResourcePath
    的 fallback 是 shared/build/<id>.yaml (prebuiltDataDir), 首裝部署失敗時
    讀 prebuilt 成品即為完整主題。patch 僅允許「純量/映射深設定」—
    出現清單運算 (@next/=/ 等) 即報錯, 避免與 librime 語義漂移。

    ruamel round-trip: 保留上游 0xRRGGBB 顏色 scalars 的原始寫法與註解 —
    PyYAML 重射會把 hex int 十進位化, Trime ColorUtils.parseColor 只認
    "0x…"/"#…" 寫法 (真機 crash: IllegalArgumentException Unknown color)。
    """
    base = _yaml_rt.load((REPO_ROOT / "packaging" / "android" / base_file).read_text(encoding="utf-8"))
    patch = yaml.safe_load((REPO_ROOT / "packaging" / "android" / patch_file).read_text(encoding="utf-8"))["patch"]
    for key in patch:
        if any(op in key for op in ("/@", "@next", "@before", "@after", "@last", "/=", "/+")):
            raise SystemExit(f"錯誤: {patch_file} 使用清單運算 {key!r} — 烘焙器不支援, 請改整段定義")

    def deep_set(node: dict, dotted: str, value: object) -> None:
        parts = dotted.split("/")
        for part in parts[:-1]:
            nxt = node.setdefault(part, {})
            if not isinstance(nxt, dict):
                raise SystemExit(f"錯誤: patch 路徑 {dotted!r} 穿過非映射節點 {part!r}")
            node = nxt
        node[parts[-1]] = value

    for dotted, value in patch.items():
        deep_set(base, dotted, value)
    _traditionalize_display(base)
    with (dest / out_name).open("w", encoding="utf-8") as f:
        _yaml_rt.dump(base, f)
    (dest / "build").mkdir(exist_ok=True)
    shutil.copyfile(dest / out_name, dest / "build" / out_name)


def _bake_trime_themes(dest: Path) -> None:
    """烘焙 fork 兩個主題: trime.yaml(預設) 與 tongwenfeng.trime.yaml(標準)。

    標準主題同帶寫台文鍵盤/面板 (schema-id 配對需要 preset 存在於每個主題),
    並把簡體主題名/配色名繁體化 (2026-10-01 使用者回饋)。
    """
    _bake_theme(dest, TRIME_UPSTREAM, TRIME_PATCH, "trime.yaml")
    _bake_theme(dest, TONGWENFENG_UPSTREAM, TONGWENFENG_PATCH, "tongwenfeng.trime.yaml")


def build_apk_assets(
    dest: Path,
    *,
    liur_dir: Path,
    rime_data_dir: Path,
    common_licenses_dir: Path = Path("/usr/share/common-licenses"),
) -> Path:
    """產出 Trime 客製 APK 的 assets/shared 內容樹 (台語+注音+嘸蝦米全包).

    與 zip overlay 的差異: 不含 INSTALL 文件、trime.custom.yaml 與
    default.custom.yaml (方案註冊由 fork 的 DataManager 提供)。
    主題=上游基座 (trime.upstream.yaml, 釘住) 與 trime.custom.yaml 的
    確定性烘焙成品 (_bake_trime_theme)。
    """
    tree = build_tree(
        dest,
        liur_dir=liur_dir,
        rime_data_dir=rime_data_dir,
        common_licenses_dir=common_licenses_dir,
    )
    for name in APK_ASSET_EXCLUDED:
        (tree / name).unlink(missing_ok=True)
    _bake_trime_themes(tree)
    _add_sentence_reranker(tree)
    changed = _traditionalize_schema_labels(tree)
    if changed:
        notice = [
            "",
            "APK 版修改 / modified in the app build",
            "-" * 60,
            "下列方案檔干焦共方案名佮開關狀態 (name:/states:) 轉做台灣繁體 (OpenCC s2twp),",
            "其他內容無改; 上頁的 sha256 是原檔. 原始碼見上頁 repository.",
        ]
        notice += [f"  {name}  sha256 {hashlib.sha256((tree / name).read_bytes()).hexdigest()}" for name in changed]
        with (tree / THIRD_PARTY_NOTICE).open("a", encoding="utf-8") as f:
            f.write("\n".join(notice) + "\n")
    return tree


# APK 內建重排外掛 (packaging/librime-phah-rank, librime 1.17): 模型佮方案設定干焦入 APK,
# 官方 Trime 的 zip 包無外掛, 毋通掛。
RANK_MODEL = REPO_ROOT / "packaging" / "android" / "phah_taibun.rank"
RANK_SCHEMAS = ["phah_taibun.schema.yaml", "phah_taibun_telex.schema.yaml"]
# (原文, 換做): 逐个方案拄好出現一擺, 無就擋
RANK_EDITS = [
    ("  filters:\n", "  filters:\n    - phah_rank_filter\n"),
    ("  max_homophones:", "  max_sentences: 32\n  sentence_cutoff_threshold: 1000.0\n  max_homophones:"),
]
RANK_BLOCK = "\n# 整句重排 (librime-phah-rank): 前 8 句照字元模型揀, 選單留一句\nphah_rank:\n  weight: 1.0\n  top: 8\n"


def _add_sentence_reranker(tree: Path) -> None:
    for name in RANK_SCHEMAS:
        text = (tree / name).read_text(encoding="utf-8")
        for old, new in RANK_EDITS:
            if text.count(old) != 1:
                raise SystemExit(f"錯誤, {name} 揣無獨一个 {old!r}, 重排設定掛袂起來")
            text = text.replace(old, new)
        (tree / name).write_text(text + RANK_BLOCK, encoding="utf-8")
    shutil.copyfile(RANK_MODEL, tree / RANK_MODEL.name)
    with (tree / THIRD_PARTY_NOTICE).open("a", encoding="utf-8") as f:
        f.write(
            f"\nAPK 版整句重排: {', '.join(RANK_SCHEMAS)} 加 phah_rank 設定;\n"
            f"{RANK_MODEL.name} 是字元模型: phah_taibun.gram 仝一批語料 (出處相仝)\n"
            "加 Taigi-Llama-2-7B 的生成句佮分數訓練。\n"
            "Taigi-Llama-2-7B (Bohanlu; 建佇 LLaMA 2): https://huggingface.co/Bohanlu/Taigi-Llama-2-7B\n"
            f"{RANK_MODEL.name} 授權 CC BY-NC-SA 4.0 (非商用)。\n"
        )


def write_rank_schema(out: Path) -> None:
    """Windows Transformer 版用了重排設定的方案 (佮 APK 仝款); 逐个方案干焦改 phah_taibun / _telex."""
    out.mkdir(parents=True, exist_ok=True)
    for name in RANK_SCHEMAS:
        text = (REPO_ROOT / "schema" / name).read_text(encoding="utf-8")
        for old, new in RANK_EDITS:
            if text.count(old) != 1:
                raise SystemExit(f"錯誤, {name} 揣無獨一个 {old!r}, 重排設定掛袂起來")
            text = text.replace(old, new)
        (out / name).write_text(text + RANK_BLOCK, encoding="utf-8")


def build_zip(tree: Path, output: Path) -> Path:
    """把 overlay 目錄壓成決定性 zip: 路徑排序, 固定時間戳與權限位."""
    output.parent.mkdir(parents=True, exist_ok=True)
    files = sorted(path for path in tree.rglob("*") if path.is_file())
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path in files:
            info = zipfile.ZipInfo(str(path.relative_to(tree)), date_time=ZIP_TIMESTAMP)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, path.read_bytes())
    return output


def _resolve_output(output: Path, *, with_liur: bool, is_default: bool) -> Path:
    """--with-liur 且未指定 --output 時, 輸出名稱加 -liur 後綴, 不覆蓋輕量包."""
    if with_liur and is_default:
        return output.with_name(f"{output.stem}-liur{output.suffix}")
    return output


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--with-liur",
        action="store_true",
        help="加入嘸蝦米, 產出 PhahTaiBun-Trime-liur.zip (與不含嘸蝦米版並行發佈)",
    )
    parser.add_argument(
        "--liur-dir",
        type=Path,
        default=Path(os.environ.get("PHAH_TAIBUN_LIUR_DIR", Path.home() / "projects" / "rime-liur-arch")),
        help="rime-liur-arch checkout 路徑 (只在 --with-liur 時使用)",
    )
    parser.add_argument("--rime-data-dir", type=Path, default=Path("/usr/share/rime-data"))
    parser.add_argument("--common-licenses-dir", type=Path, default=Path("/usr/share/common-licenses"))
    parser.add_argument("--output", type=Path, default=REPO_ROOT / "dist" / "PhahTaiBun-Trime.zip")
    parser.add_argument("--tree-only", type=Path, default=None, help="只產出 overlay 目錄, 不壓 zip")
    parser.add_argument(
        "--apk-assets",
        type=Path,
        default=None,
        metavar="DIR",
        help="產出 Trime 客製 APK 的 assets/shared 內容樹 (台語+注音+嘸蝦米全包; 需 --with-liur)",
    )
    parser.add_argument(
        "--rank-schema", type=Path, default=None, metavar="DIR", help="干焦寫出加了重排設定的方案到 DIR"
    )
    args = parser.parse_args(argv)

    if args.rank_schema is not None:
        write_rank_schema(args.rank_schema)
        return 0

    liur_dir = args.liur_dir if args.with_liur else None
    output = _resolve_output(
        args.output,
        with_liur=liur_dir is not None,
        is_default=args.output == parser.get_default("output"),
    )
    if args.tree_only is not None:
        tree = build_tree(
            args.tree_only,
            liur_dir=liur_dir,
            rime_data_dir=args.rime_data_dir,
            common_licenses_dir=args.common_licenses_dir,
        )
        print(f"overlay: {tree}")
        return 0

    if args.apk_assets is not None:
        if not (args.with_liur and args.liur_dir.is_dir()):
            raise SystemExit("錯誤, --apk-assets 需要 --with-liur 與可用的 --liur-dir (F2 全包)")
        tree = build_apk_assets(
            args.apk_assets,
            liur_dir=args.liur_dir,
            rime_data_dir=args.rime_data_dir,
            common_licenses_dir=args.common_licenses_dir,
        )
        print(f"apk-assets: {tree}")
        return 0

    with tempfile.TemporaryDirectory(prefix="phah-taibun-trime-") as tmp:
        tree = build_tree(
            Path(tmp) / "overlay",
            liur_dir=liur_dir,
            rime_data_dir=args.rime_data_dir,
            common_licenses_dir=args.common_licenses_dir,
        )
        archive = build_zip(tree, output)
    print(f"zip: {archive} ({archive.stat().st_size} bytes)")
    if liur_dir is None:
        print("bundle: phah_taibun + bopomofo_tw + terra_pinyin")
    else:
        print(f"bundle: phah_taibun + bopomofo_tw + terra_pinyin + liur ({liur_dir})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
