#!/usr/bin/env python3
"""每鍵延遲量測: 同一份字典、搭配表, 逐層加 Lua, 看時間花佇佗位。

四種方案 (干焦 engine: 區段內的 Lua 項目無仝, 其他完全相同):
  bench_nolua       拍掉所有 lua_processor, lua_translator, lua_filter (純 librime)
  bench_processors  只留 lua_processor
  bench_translator  留 lua_processor + lua_translator
  phah_taibun       全部 (出貨設定)

用法: uv run python scripts/bench_keystroke.py [--reps 20] [--sentences FILE]
依賴: 系統 librime + librime-lua + librime-octagram、g++ (同 tests/test_real_rime.py)。
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
import test_real_rime as harness  # noqa: E402  (借 runtime 偵測佮部署函式)

LUA_KINDS = {
    "bench_nolua": (),
    "bench_processors": ("lua_processor",),
    "bench_translator": ("lua_processor", "lua_translator"),
    "phah_taibun": ("lua_processor", "lua_translator", "lua_filter"),
}

# 免調 (使用者主要用法) 、有調、短詞、長句
DEFAULT_SENTENCES = """\
tse-tsu-iau-si-tsiu-tsing-tso-sing-e
tse1-tsu2-iau3-si7-tsiu2-tsing1-tso7-sing5-e5
gua-beh-khi-tshit-tho
tai-uan-e-tsiu-ni-tsin-ho-tsiah
li-ho-bo
guan-lau-pe-ka-tsin-guan-ka-tsit-e-tsiah-pn-tshai
i-tsit-e-lang-tsin-hoo-lang-kam-tong
tsit-kang-ka-pe-khi-tsiah-pah-hue-tau-pn-tsiah
bo-tsai-iah-ai-khi-tsiah-bo
a-ma-kiann-tshing-bin-e-tsa-bo-kiann
""".splitlines()


def variant_text(source: str, schema_id: str, kinds: tuple[str, ...], drop: str | None = None) -> str:
    """換 schema_id, 並照 kinds 拍掉 engine: 區段內無留的 lua_* 項目; drop 另外拍掉指定模組。"""
    lines = source.splitlines()
    out: list[str] = []
    in_engine = False
    for line in lines:
        if line.startswith("engine:"):
            in_engine = True
        elif in_engine and line and not line.startswith((" ", "#")):
            in_engine = False
        if in_engine:
            m = re.match(r"\s*-\s*(lua_\w+)@\*(\w+)", line)
            if m and (m.group(1) not in kinds or m.group(2) == drop):
                continue
        out.append(line)
    text = "\n".join(out) + "\n"
    return re.sub(r"(?m)^(\s*schema_id:\s*)phah_taibun\s*$", rf"\g<1>{schema_id}", text, count=1)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reps", type=int, default=20)
    ap.add_argument("--sentences", type=Path)
    ap.add_argument(
        "--pass-filters",
        default="",
        help="逗號分隔 K 值: 另量「純 translator + K 个空轉 lua_filter」, 算每个 filter 每候選的過手成本",
    )
    ap.add_argument("--per-filter", action="store_true", help="另外逐个拍掉一个 lua_filter, 量各濾鏡的成本")
    args = ap.parse_args()

    runtime = harness._find_runtime()
    if runtime.octagram_plugin is None:
        sys.exit("需要 librime-octagram (否則組句搭配表無載入, 量的是無仝的引擎)")
    compiler = shutil.which("g++") or sys.exit("需要 g++")

    work = Path(tempfile.mkdtemp(prefix="bench-keystroke-"))
    user = work / "user"
    user.mkdir()
    for src in (ROOT / "schema").iterdir():
        if src.is_file():
            shutil.copy2(src, user / src.name)
    shutil.copytree(ROOT / "lua", user / "lua")
    shutil.copy2(ROOT / "rime.lua", user / "rime.lua")
    # BENCH_BALLAST=string:N|table:N 往 Lua 堆放 N 位元組的閒置資料, 量堆大細對每鍵的影響
    ballast = os.environ.get("BENCH_BALLAST", "")
    if ballast:
        kind, size = ballast.split(":")
        code = (
            f'_ballast = string.rep("x", {size})\n'
            if kind == "string"
            else f'_ballast = {{}}; for i = 1, {int(size) // 40} do _ballast[i] = "k" .. i end\n'
        )
        with (user / "rime.lua").open("a", encoding="utf-8") as fh:
            fh.write("\n" + code)
    if (ROOT / "opencc").is_dir():
        shutil.copytree(ROOT / "opencc", user / "opencc")
    if harness._reverse_closure_available(runtime):
        for name in harness._REVERSE_CLOSURE_FILES:
            shutil.copy2(runtime.shared_data_dir / name, user / name)

    base = (ROOT / "schema" / "phah_taibun.schema.yaml").read_text(encoding="utf-8")
    # BENCH_FULL_ROMAN=1: 全羅模式 (full_romanization reset: 1) 量 wordlist 那條路
    if os.environ.get("BENCH_FULL_ROMAN"):
        base = base.replace("  - name: full_romanization\n", "  - name: full_romanization\n    reset: 1\n", 1)
    # BENCH_RANK=模型檔: 掛重排 filter (RIME_PHAH_RANK_PLUGIN 指外掛) 量每鍵加偌濟
    rank = os.environ.get("BENCH_RANK", "")
    if rank:
        shutil.copy2(rank, user / "phah_taibun.rank")
        base = base.replace("  filters:\n", "  filters:\n    - phah_rank_filter\n", 1)
        base = base.replace(
            "  max_homophones:", "  max_sentences: 32\n  sentence_cutoff_threshold: 1000.0\n  max_homophones:", 1
        )
        (user / "phah_taibun.schema.yaml").write_text(base, encoding="utf-8")
    variants = dict(LUA_KINDS)
    drops: dict[str, str] = {}
    if args.per_filter:
        for m in re.finditer(r"(?m)^\s*-\s*lua_filter@\*(\w+)", base):
            drops[f"drop_{m.group(1).removeprefix('phah_taibun_')}"] = m.group(1)
            variants[f"drop_{m.group(1).removeprefix('phah_taibun_')}"] = LUA_KINDS["phah_taibun"]
    for schema_id, kinds in variants.items():
        if schema_id != "phah_taibun":
            text = variant_text(base, schema_id, kinds, drops.get(schema_id))
            (user / f"{schema_id}.schema.yaml").write_text(text, encoding="utf-8")

    if args.pass_filters:
        (user / "lua" / "bench_pass.lua").write_text(
            "return function(input)\n  for cand in input:iter() do yield(cand) end\nend\n", encoding="utf-8"
        )
        for k in (int(x) for x in args.pass_filters.split(",")):
            schema_id = f"bench_pass{k}"
            text = variant_text(base, schema_id, ("lua_processor", "lua_translator"))
            text = re.sub(r"(?m)^  filters:\n", "  filters:\n" + "    - lua_filter@*bench_pass\n" * k, text, count=1)
            (user / f"{schema_id}.schema.yaml").write_text(text, encoding="utf-8")
            variants[schema_id] = ()

    env = os.environ.copy()
    env["RIME_OCTAGRAM_PLUGIN"] = str(runtime.octagram_plugin)
    env["LD_LIBRARY_PATH"] = os.pathsep.join(
        filter(None, (str(runtime.library_dir), str(runtime.lua_plugin.parent), env.get("LD_LIBRARY_PATH")))
    )
    build = user / "build"
    build.mkdir()
    for schema_id in ["bopomofo_tw", *variants] if harness._reverse_closure_available(runtime) else variants:
        subprocess.run(
            [
                str(runtime.deployer),
                "--compile",
                str(user / f"{schema_id}.schema.yaml"),
                str(user),
                str(runtime.shared_data_dir),
                str(build),
            ],
            check=True,
            cwd=ROOT,
            env=env,
        )

    exe = work / "bench_keystroke"
    subprocess.run(
        [
            compiler,
            "-std=c++17",
            f"-I{runtime.include_dir}",
            str(ROOT / "scripts/bench_keystroke.cpp"),
            f"-L{runtime.library_dir}",
            f"-Wl,-rpath,{runtime.library_dir}",
            "-lrime",
            "-ldl",
            "-o",
            str(exe),
        ],
        check=True,
        cwd=ROOT,
        env=env,
    )

    sentences = work / "sentences.txt"
    if args.sentences:
        sentences.write_text(args.sentences.read_text(encoding="utf-8"), encoding="utf-8")
    else:
        sentences.write_text("\n".join(DEFAULT_SENTENCES) + "\n", encoding="utf-8")

    print("schema\tphase\tn\tmean_ms\tp50_ms\tp95_ms\tp99_ms\tmax_ms")
    for schema_id in variants:
        res = subprocess.run(
            [
                str(exe),
                str(runtime.lua_plugin),
                str(runtime.shared_data_dir),
                str(user),
                schema_id,
                str(sentences),
                str(args.reps),
            ],
            check=True,
            capture_output=True,
            text=True,
            cwd=ROOT,
            env=env,
        )
        if os.environ.get("BENCH_STDERR"):
            sys.stderr.write(res.stderr)
        for row in res.stdout.splitlines():
            f = row.split("\t")
            print("\t".join(f[:3] + [f"{float(x):.3f}" for x in f[3:]]))
    shutil.rmtree(work, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
