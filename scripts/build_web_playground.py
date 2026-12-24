#!/usr/bin/env python3
"""Build docs/try/ - 寫台文網頁試打 (browser playground) data bundle.

Engine: My RIME (LibreService/my_rime, AGPL-3.0-or-later) - librime 1.17.0 +
librime-lua, octagram, predict and phah_rank compiled to WebAssembly
(packaging/web-engine). Its dist files are vendored once into
docs/try/ (``--my-rime-dist``); worker.js is patched only to load rime.js from
the same origin instead of jsDelivr.

Data (docs/try/<PACK_DIR>/, listed in docs/try/manifest.json):
- schema/lua/rule files from this repo for phah_taibun and phah_taibun_telex,
  minus desktop-only closures (注音反查 terra_pinyin/bopomofo, emoji opencc,
  rime.lua - the wasm librime-lua supports ``@*`` module loading)
- <schema>.custom.yaml: each schema's own engine lists with the components
  whose data is not shipped removed (WEB_DROP)
- default.yaml: the engine's built-in default.yaml with schema_list reduced to
  the two schemas (a user default.custom.yaml cannot patch it: the built-in one
  lives prebuilt in shared/build/)
- phah_taibun.rank: sentence reranking model for the phah_rank plugin
  (rank_model_path: the small web model when present, else the Android one)
- phah_taibun.dict.yaml: concise web dictionary. Words = (漢字, TL) pairs of the
  讀台文 public lexicon (docs/thak/data-public/dict.json: redistributable
  layers only), corpus-attested pairs first (iCorpus identity + 楊允言 reading
  counts from data/, selection signal only), then by main weight; plus the
  main dictionary's single characters (weight >= SINGLE_MIN) so any sentence
  can still be composed syllable by syllable. Selection uses the curated
  weights (curated_dict_path); the pack carries the shipped ranking weights.

Usage:
    uv run python scripts/build_web_playground.py \
        [--public-dict docs/thak/data-public/dict.json] \
        [--my-rime-dist /path/to/@libreservice/my-rime/dist]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import shutil
from collections.abc import Iterable
from pathlib import Path

import yaml

try:
    from scripts.build_grammar import gram_image
    from scripts.build_language_weights import build_candidate, curated_dict_path, usage_respeller
    from scripts.build_wordlist import generate_wordlist
    from scripts.curated_words import read_joined_words
except ModuleNotFoundError:
    from build_grammar import gram_image
    from build_language_weights import build_candidate, curated_dict_path, usage_respeller
    from build_wordlist import generate_wordlist
    from curated_words import read_joined_words

REPO_ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = REPO_ROOT / "docs" / "try"
# 唔通叫 data: .gitignore 的 data/ 規則會共伊食去, 正式站 (Git 部署) 就無檔案
PACK_DIR = "pack"
DEFAULT_PUBLIC_DICT = REPO_ROOT / "docs" / "thak" / "data-public" / "dict.json"

WORD_LIMIT = 45000
# 單字是逐音節組句的底: 500 收著日常虛詞白讀 (欲 beh4 800、咧 leh4 640、阮 gun2 565)
SINGLE_MIN = 500

SCHEMAS = ["phah_taibun", "phah_taibun_telex"]
SCHEMA_FILES = [f"{s}.schema.yaml" for s in SCHEMAS] + [
    "hanlo_rules.yaml",
    "lighttone_rules.json",
    "moe700.yaml",
    "homograph_hints.txt",
    "phah_taibun_predict.db",  # 預測下一个詞 (librime-predict); 網頁引擎愛有 predict 外掛 (packaging/web-engine)
]
# 網頁版無資料的元件: 注音反查(terra_pinyin)、emoji(opencc)、造詞(使用者 custom_phrase)
WEB_DROP = {
    "reverse_lookup_translator",
    "table_translator@custom_phrase",
    "reverse_lookup_filter@phah_taibun_reverse_lookup",
    "lua_filter@*phah_taibun_reverse_format",
    "simplifier@emoji_conversion",
}
LUA_EXCLUDE = {"phah_taibun_emoji_menu.lua", "phah_taibun_reverse_format.lua"}

ENGINE_FILES = ["rime.js", "rime.wasm", "rime.data", "worker.js"]
# 瀏覽器長期快取 rime.js/worker.js (186 工), 引擎重編了 glue 內底的 ASM_CONSTS 編號就變:
# 舊 rime.js 配新 rime.wasm 會「ASM_CONSTS[code] is not a function」。所以引擎檔的 URL 攏綴內容雜湊
# (?v=<hash>): worker.js 內底載 rime.js/rime.wasm/rime.data 的網址、頁面載 worker.js 的網址攏愛綴仝一个 hash。
ENGINE_VERSION_RE = re.compile(r'\+"\?v=[0-9a-f]{16}"')
WORKER_IMPORT = 'importScripts((i||"")+n)'
WORKER_LOCATE = "return(i||o)+c}"
WORKER_URL_RE = re.compile(r"(new Worker\('\./worker\.js)(?:\?v=[0-9a-f]{16})?(')")
# 網頁版搭配表較細 (使用者 2026-12-16 決定): 照網頁字典的詞統計、同音詞比 3 个。
# 次數是加重後的 (教育部用字來源 12 倍): 13 ≈ 彼款來源看過 2 擺以上。
# 國教院開發集整句首選: 13 → 45.8% (1.9 MB)、6 → 46.3% (5.1 MB)。
WEB_GRAMMAR_MIN_COUNT = 13
WEB_GRAMMAR_PATCH = {"translator/max_homophones": 3}
# 整句重排 (librime-phah-rank, 編入網頁引擎): 設定佮 APK 仝款 (build_trime_package.RANK_EDITS)
WEB_RANK_FILTER = "phah_rank_filter"  # 愛排佇改字的 filter 頭前
WEB_RANK_PATCH = {
    "translator/max_sentences": 32,
    "translator/sentence_cutoff_threshold": 1000.0,
    "phah_rank/weight": 1.0,
}
RANK_MODEL_NAME = "phah_taibun.rank"
MY_RIME_CDN = re.compile(r"https://cdn\.jsdelivr\.net/npm/@libreservice/my-rime@[^/]+/dist/")


def rank_model_path(packaging: Path = REPO_ROOT / "packaging") -> Path:
    """The web-sized model when present, else the Android one (same PHRK1 format, shape read from the file)."""
    small = packaging / "web-engine" / "phah_taibun_web.rank"
    return small if small.is_file() else packaging / "android" / RANK_MODEL_NAME


def read_dict(path: Path) -> tuple[str, dict[tuple[str, str], int]]:
    """Return (yaml header incl. '...', {(text, reading): max weight})."""
    header, sep, body = path.read_text(encoding="utf-8").partition("\n...\n")
    if not sep:
        raise SystemExit(f"錯誤, {path} 缺 YAML 結尾 '...'")
    entries: dict[tuple[str, str], int] = {}
    for line in body.splitlines():
        if not line or line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) < 3:
            continue
        key = (parts[0], parts[1])
        entries[key] = max(int(parts[2]), entries.get(key, 0))
    return header + "\n...\n", entries


def public_pairs(dict_json: dict) -> set[tuple[str, str]]:
    """讀台文 dict.json {text: {"r": [readings]}} to {(text, normalized reading)}."""
    return {(text, " ".join(reading.split())) for text, entry in dict_json.items() for reading in entry.get("r", [])}


def select_web_entries(
    main: dict[tuple[str, str], int],
    public: set[tuple[str, str]],
    attested: dict[tuple[str, str], int] | None = None,
    word_limit: int = WORD_LIMIT,
    single_min: int = SINGLE_MIN,
    orthography: Iterable[tuple[str, str, str]] = (),
) -> list[tuple[str, str, int]]:
    """Concise dictionary: public multi-char words + main singles, main weights unchanged.

    Word slots go first to corpus-attested pairs (``attested``: corpus count,
    desc), then by main weight desc. Main weights deliberately inflate long
    words (長詞不敗), so ranking by weight alone would drop everyday words
    (食飯 3591) for rare compounds. 詞身份 = (漢字, 讀音): everything is per pair.
    ``orthography`` (old, reading, new) from the 教典 normalization: an old
    spelling rides along with its selected recommended spelling, past the word
    limit, so it stays a lower candidate (不甘心 beside 毋甘心).
    Output sorted by weight desc, then text/reading for byte-stable builds.
    """
    attested = attested or {}
    words = sorted(
        (
            (text, reading, weight)
            for (text, reading), weight in main.items()
            if len(text) > 1 and (text, reading) in public
        ),
        key=lambda e: (-attested.get((e[0], e[1]), 0), -e[2], e[0], e[1]),
    )[:word_limit]
    chosen = {(text, reading) for text, reading, _ in words}
    for old, reading, new in orthography:
        pair = (old, reading)
        if len(old) > 1 and (new, reading) in chosen and pair in public and pair in main and pair not in chosen:
            words.append((old, reading, main[pair]))
            chosen.add(pair)
    singles = [
        (text, reading, weight) for (text, reading), weight in main.items() if len(text) == 1 and weight >= single_min
    ]
    return sorted(words + singles, key=lambda e: (-e[2], e[0], e[1]))


def read_orthography_pairs(path: Path) -> list[tuple[str, str, str]]:
    """data/orthography_pairs.tsv (old\\treading\\tnew) → triples, reading whitespace normalized."""
    triples = []
    for line in path.read_text(encoding="utf-8").splitlines():
        parts = line.split("\t")
        if len(parts) == 3:
            triples.append((parts[0], " ".join(parts[1].split()), parts[2]))
    return triples


def corpus_counts(pairs: set[tuple[str, str]], identity_freq: Path, reading_freq: Path) -> dict[tuple[str, str], int]:
    """(漢字, TL) corpus count = identity count (iCorpus) + count of its reading (楊允言).

    Selection signal only - no corpus data is shipped. Both files are build
    outputs of scripts/build_all.py (data/, hyphenated TL). Zero counts omitted.
    """
    identity: dict[tuple[str, str], int] = {}
    for line in identity_freq.read_text(encoding="utf-8").splitlines():
        parts = line.split("\t")
        if len(parts) == 3:
            key = (parts[0], parts[1].replace("-", " "))
            identity[key] = identity.get(key, 0) + int(parts[2])
    by_reading: dict[str, int] = {}
    for line in reading_freq.read_text(encoding="utf-8").splitlines():
        parts = line.split("\t")
        if len(parts) == 2:
            reading = parts[0].replace("-", " ")
            by_reading[reading] = by_reading.get(reading, 0) + int(parts[1])
    counts = {pair: identity.get(pair, 0) + by_reading.get(pair[1], 0) for pair in pairs}
    return {pair: n for pair, n in counts.items() if n}


def web_custom_yaml(schema_text: str) -> str:
    """<schema>.custom.yaml: the schema's translators/filters minus WEB_DROP, plus sentence reranking."""
    engine = yaml.safe_load(schema_text)["engine"]
    patch = {f"engine/{kind}": [c for c in engine[kind] if c not in WEB_DROP] for kind in ("translators", "filters")}
    patch["engine/filters"].insert(0, WEB_RANK_FILTER)
    patch.update(WEB_GRAMMAR_PATCH)
    patch.update(WEB_RANK_PATCH)
    head = (
        "# 網頁試打精簡版 (scripts/build_web_playground.py 產生): "
        "移除注音反查、emoji、造詞元件; 搭配表較細; 加整句重排\n"
    )
    return head + yaml.safe_dump({"patch": patch}, allow_unicode=True, sort_keys=False)


def web_default_yaml(builtin_default: str) -> str:
    """Engine built-in default.yaml with schema_list = SCHEMAS."""
    config = yaml.safe_load(builtin_default)
    config.pop("__build_info", None)
    config["schema_list"] = [{"schema": s} for s in SCHEMAS]
    config["switcher"]["save_options"] = ["full_romanization", "poj_mode", "hanlo_manual"]
    head = (
        "# default.yaml - 網頁試打版 (scripts/build_web_playground.py 產生): My RIME 內建 default.yaml 改 schema_list\n"
    )
    return head + yaml.safe_dump(config, allow_unicode=True, sort_keys=False)


def extract_builtin_default(engine_dir: Path) -> str:
    """Read /usr/share/rime-data/build/default.yaml out of rime.data via rime.js offsets."""
    loader = (engine_dir / "rime.js").read_text(encoding="utf-8")
    match = re.search(r'\{filename:"/usr/share/rime-data/build/default\.yaml",start:(\d+),end:(\d+)', loader)
    if not match:
        raise SystemExit("錯誤, rime.js 找不到內建 default.yaml 位置")
    data = (engine_dir / "rime.data").read_bytes()
    return data[int(match.group(1)) : int(match.group(2))].decode("utf-8")


def vendor_engine(dist: Path, out: Path) -> None:
    for name in ENGINE_FILES:
        src = dist / name
        if not src.is_file():
            raise SystemExit(f"錯誤, 找不到 My RIME 檔案 {src}")
        shutil.copyfile(src, out / name)
    worker = (out / "worker.js").read_text(encoding="utf-8")
    patched, count = MY_RIME_CDN.subn("./", worker)
    if count != 1:
        raise SystemExit(f"錯誤, worker.js CDN 網址應出現 1 次, 實得 {count}")
    (out / "worker.js").write_text(patched, encoding="utf-8")
    license_src = dist.parent / "LICENSE"
    if license_src.is_file():
        shutil.copyfile(license_src, out / "LICENSE-my-rime.txt")


def engine_cache_version(engine_dir: Path, worker_text: str | None = None) -> str:
    """Content hash of the four engine files; worker.js is hashed without its own ?v= stamps."""
    digest = hashlib.sha256()
    for name in ENGINE_FILES:
        if name == "worker.js":
            text = worker_text if worker_text is not None else (engine_dir / name).read_text(encoding="utf-8")
            data = ENGINE_VERSION_RE.sub("", text).encode("utf-8")
        else:
            data = (engine_dir / name).read_bytes()
        digest.update(name.encode() + b"\0" + data + b"\0")
    return digest.hexdigest()[:16]


def version_engine_worker(text: str, version: str) -> str:
    """Stamp ?v=<version> on the URLs worker.js uses to load rime.js, rime.wasm and rime.data."""
    text = ENGINE_VERSION_RE.sub("", text)
    for needle, stamped in (
        (WORKER_IMPORT, f'importScripts((i||"")+n+"?v={version}")'),
        (WORKER_LOCATE, f'return(i||o)+c+"?v={version}"}}'),
    ):
        if text.count(needle) != 1:
            raise SystemExit(f"錯誤, worker.js 應該有 1 个 {needle}, 實得 {text.count(needle)}")
        text = text.replace(needle, stamped)
    return text


def stamp_engine_version(out: Path) -> str:
    """Version worker.js, record engine_version in manifest.json and point index.html at worker.js?v=."""
    worker = (out / "worker.js").read_text(encoding="utf-8")
    version = engine_cache_version(out, worker_text=worker)
    (out / "worker.js").write_text(version_engine_worker(worker, version), encoding="utf-8")
    manifest_path = out / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["engine_version"] = version
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    index = out / "index.html"
    if index.is_file():
        text = index.read_text(encoding="utf-8")
        stamped, count = WORKER_URL_RE.subn(rf"\g<1>?v={version}\g<2>", text)
        if count != 1:
            raise SystemExit(f"錯誤, index.html 應該有 1 个 new Worker('./worker.js'), 實得 {count}")
        index.write_text(stamped, encoding="utf-8")
    return version


def build(
    out: Path,
    public_dict: Path,
    my_rime_dist: Path | None,
    corpus_freq: tuple[Path, Path],
    orthography_pairs: Path,
    grammar_data: Path,
) -> list[str]:
    out.mkdir(parents=True, exist_ok=True)
    if my_rime_dist is not None:
        vendor_engine(my_rime_dist, out)
    for name in ENGINE_FILES:
        if not (out / name).is_file():
            raise SystemExit(f"錯誤, {out / name} 不存在; 第一次請加 --my-rime-dist")

    data = out / PACK_DIR
    if data.exists():
        shutil.rmtree(data)
    (data / "lua").mkdir(parents=True)

    for name in SCHEMA_FILES:
        shutil.copyfile(REPO_ROOT / "schema" / name, data / name)
    shutil.copyfile(rank_model_path(), data / RANK_MODEL_NAME)
    for schema in SCHEMAS:
        text = (REPO_ROOT / "schema" / f"{schema}.schema.yaml").read_text(encoding="utf-8")
        (data / f"{schema}.custom.yaml").write_text(web_custom_yaml(text), encoding="utf-8")
    for src in sorted((REPO_ROOT / "lua").glob("*.lua")):
        if src.name not in LUA_EXCLUDE:
            shutil.copyfile(src, data / "lua" / src.name)
    (data / "default.yaml").write_text(web_default_yaml(extract_builtin_default(out)), encoding="utf-8")

    dict_path = REPO_ROOT / "schema" / "phah_taibun.dict.yaml"
    header, final_weights = read_dict(dict_path)
    # 選詞照原本權重 (curated_dict_path), 寫入去的是出貨的語料機率權重
    _, curated = read_dict(curated_dict_path(dict_path, grammar_data))
    public = public_pairs(json.loads(public_dict.read_text(encoding="utf-8")))
    attested = corpus_counts(public, *corpus_freq)
    orthography = read_orthography_pairs(orthography_pairs)
    selected = select_web_entries(curated, public, attested, orthography=orthography)
    entries = sorted(((t, r, final_weights[(t, r)]) for t, r, _ in selected), key=lambda e: (-e[2], e[0], e[1]))
    with (data / "phah_taibun.dict.yaml").open("w", encoding="utf-8") as f:
        f.write("# 網頁精簡字典 (scripts/build_web_playground.py 產生): 讀台文公開詞庫 x 主字典 + 主字典單字\n")
        f.write(header)
        for text, reading, weight in entries:
            f.write(f"{text}\t{reading}\t{weight}\n")
    # 全羅整句分詞 (phah_taibun_data.wordlist_codes): 對網頁字典產生, 詞界與候選一致
    # 詞 vs 片語 (我欲、真好) 看語料的詞界統計: build_all 產生的 data/word_boundaries.tsv, 無就攏當詞
    boundaries = grammar_data / "word_boundaries.tsv"
    joined = grammar_data / "joined_words.tsv"
    generate_wordlist(
        data / "phah_taibun.dict.yaml",
        data / "phah_taibun.wordlist",
        boundaries if boundaries.exists() else None,
        read_joined_words(joined) if joined.exists() else None,
    )
    # 搭配表照網頁字典的詞統計: 網頁字典無的詞, 搭配嘛無路用
    respell = usage_respeller(grammar_data, data / "phah_taibun.dict.yaml")
    _, values, _ = build_candidate(grammar_data, respell, WEB_GRAMMAR_MIN_COUNT)
    (data / "phah_taibun.gram").write_bytes(gram_image({key: math.exp(value) for key, value in values.items()}))

    files = sorted(str(p.relative_to(data)) for p in data.rglob("*") if p.is_file())
    # version = 全部資料內容雜湊: 前端比對 IndexedDB 快取, 字典/Lua 一改就重新部署
    digest = hashlib.sha256()
    for name in files:
        digest.update(name.encode() + b"\0" + (data / name).read_bytes() + b"\0")
    manifest = {"version": digest.hexdigest()[:16], "dir": PACK_DIR, "files": files}
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    stamp_engine_version(out)
    return files


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--public-dict", type=Path, default=DEFAULT_PUBLIC_DICT, help="讀台文 data-public/dict.json")
    parser.add_argument("--my-rime-dist", type=Path, default=None, help="@libreservice/my-rime dist/ (vendor engine)")
    parser.add_argument("--data-dir", type=Path, default=REPO_ROOT / "data", help="build_all.py 詞頻輸出目錄")
    parser.add_argument("--output", type=Path, default=OUT_DIR)
    args = parser.parse_args(argv)
    if not args.public_dict.is_file():
        raise SystemExit(f"錯誤, 找不到讀台文公開詞庫 {args.public_dict} (用 --public-dict 指定)")
    corpus_freq = (args.data_dir / "identity_freq.tsv", args.data_dir / "ungian_freq.tsv")
    orthography_pairs = args.data_dir / "orthography_pairs.tsv"
    for path in (*corpus_freq, orthography_pairs):
        if not path.is_file():
            raise SystemExit(f"錯誤, 找不到 {path} (先跑 scripts/build_all.py)")
    files = build(args.output, args.public_dict, args.my_rime_dist, corpus_freq, orthography_pairs, args.data_dir)
    size = sum((args.output / PACK_DIR / f).stat().st_size for f in files)
    print(f"{args.output}: {len(files)} data files, {size // 1024} KiB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
