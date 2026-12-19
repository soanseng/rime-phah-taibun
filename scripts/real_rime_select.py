# ruff: noqa: RUF001, RUF002
"""照改過的檔案揀真引擎測試 (real_rime) 來跑, 免逐擺全套。

    uv run python scripts/real_rime_select.py            # 對 main 以來 (含未 commit) 的改動揀測試, 跑
    uv run python scripts/real_rime_select.py --dry-run  # 干焦印揀著啥
    uv run python scripts/real_rime_select.py --base v1.0.2 -- -x -k lkk

揀法 (RULES 頂懸先對著的算):
  - 引擎輸入 (方案、字典、搭配表、測試 harness、rime_smoke.cpp)、會影響排序／輸入的 Lua → 全套
  - 特殊輸入選單的 Lua (說明、日期、符號、emoji 目錄、萬用查字、查字)、emoji 詞表 → 干焦 test_real_rime.py
  - 各語料基線、各測試檔本身 → 對應彼个測試檔
部署結果有快取 (tests/test_real_rime.py _CACHE_DIR): 干焦改 Lua 毋免重編字典。
用 pytest-xdist 平行: 用仝一个部署 fixture 的測試仝一組 (tests/conftest.py)。
"""

from __future__ import annotations

import argparse
import fnmatch
import shlex
import subprocess
import sys

CORE = "tests/test_real_rime.py"
ARTICLES = "tests/test_real_rime_articles.py"
NAER = "tests/test_real_rime_naer.py"
PREDICT = "tests/test_real_rime_predict.py"
ALL = (CORE, ARTICLES, NAER, PREDICT)

MENU_LUA = (
    "lua/phah_taibun_menus.lua",
    "lua/phah_taibun_help.lua",
    "lua/phah_taibun_date.lua",
    "lua/phah_taibun_symbols.lua",
    "lua/phah_taibun_emoji_menu.lua",
    "lua/phah_taibun_wildcard.lua",
    "lua/phah_taibun_phrase.lua",
)

RULES: tuple[tuple[tuple[str, ...], tuple[str, ...]], ...] = (
    (("schema/phah_taibun_predict.db",), (PREDICT,)),
    ((*MENU_LUA, "rime.lua", "opencc/*", "scripts/taigi_emoji.tsv"), (CORE,)),
    (
        (
            "schema/*",
            "lua/*",
            "tests/rime_smoke.cpp",
            "tests/test_real_rime.py",
            "tests/conftest.py",
            "pyproject.toml",
            "uv.lock",
        ),
        ALL,
    ),
    (
        (
            "tests/fixtures/sentence_*",
            "tests/fixtures/grammar_baseline.json",
            "docs/thak/data-public/grammar-notes.json",
        ),
        (CORE,),
    ),
    (("tests/fixtures/article_baseline.json", "docs/read/data/articles.json", ARTICLES), (ARTICLES,)),
    (("tests/fixtures/naer_typing_baseline.json", "scripts/naer_typing_bench.py", NAER), (NAER,)),
    ((PREDICT,), (PREDICT,)),
)


def select(paths: list[str]) -> list[str]:
    """改過的檔案 → 愛跑的測試檔 (照 ALL 的順序)。"""
    chosen: set[str] = set()
    for path in paths:
        for patterns, tests in RULES:
            if any(fnmatch.fnmatch(path, pattern) for pattern in patterns):
                chosen.update(tests)
                break
    return [test for test in ALL if test in chosen]


def changed_files(base: str) -> list[str]:
    def git(*args: str) -> list[str]:
        out = subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout
        return [line for line in out.splitlines() if line]

    merge_base = git("merge-base", base, "HEAD")[0]
    files = git("diff", "--name-only", merge_base)  # commit 過的 + 工作區的
    files += git("ls-files", "--others", "--exclude-standard")
    return sorted(set(files))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base", default="main", help="佮佗一个版本比 (預設 main)")
    parser.add_argument("--dry-run", action="store_true", help="干焦印揀著的測試")
    parser.add_argument("pytest_args", nargs="*", help="-- 後壁的參數交予 pytest")
    args = parser.parse_args(argv)

    files = changed_files(args.base)
    tests = select(files)
    if not tests:
        print(f"對 {args.base} 以來的 {len(files)} 个改動攏無影響真引擎測試, 免跑。")
        return 0
    command = ["uv", "run", "pytest", "-m", "real_rime", "-o", "addopts=", "-n", "auto", "--dist", "loadgroup"]
    command += [*tests, *args.pytest_args]
    print("揀著：" + "、".join(tests))
    print("指令：" + shlex.join(command))
    if args.dry_run:
        return 0
    return subprocess.run(command, check=False).returncode


if __name__ == "__main__":
    sys.exit(main())
