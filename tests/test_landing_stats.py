"""Landing-page stats must be computed from the shipped dictionary.

The #data visuals on docs/index.html quote dictionary statistics (entry
count, word-length distribution, multi-reading characters). This suite
recomputes every number from schema/phah_taibun.dict.yaml and pins the
rendered values, so the landing page can never show made-up or stale
figures; detailed research text lives in docs/research.md instead.
"""

# ruff: noqa: RUF001 - 文件原文用全形標點, 比對字串照原文
from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path

from scripts.tl_poj_convert import poj_diacritics_to_tone_numbers

ROOT = Path(__file__).parents[1]
INDEX = ROOT / "docs" / "index.html"
DICT = ROOT / "schema" / "phah_taibun.dict.yaml"
RESEARCH = ROOT / "docs" / "research.md"


def _dict_entries() -> list[tuple[str, str]]:
    entries: list[tuple[str, str]] = []
    for line in DICT.read_text(encoding="utf-8").splitlines():
        if line.startswith(("#", "name:", "version:", "sort:", "...", "---")) or "\t" not in line:
            continue
        parts = line.split("\t")
        entries.append((parts[0], parts[1]))
    return entries


def _syllables(reading: str) -> int:
    return max(reading.count("-") + 1, len(reading.split()))


def test_landing_entry_count_matches_dictionary():
    total = len(_dict_entries())
    html = INDEX.read_text(encoding="utf-8")
    assert f"{total:,}" in html, f"landing must show the real entry count {total:,}"


ENTRY_DOCS = (ROOT / "README.md", ROOT / "docs" / "user-guide.md", ROOT / "docs" / "llms.txt", RESEARCH)


def test_entry_docs_quote_the_real_entry_count_and_no_other():
    """README / user guide / llms.txt / research copy the entry count by hand: pin every copy."""
    total = len(_dict_entries())
    for path in ENTRY_DOCS:
        text = path.read_text(encoding="utf-8")
        quoted = {int(n.replace(",", "")) for n in re.findall(r"\b(\d{3},\d{3}) ?(?:詞條|條目|條)", text)}
        assert quoted, f"{path.name} must state the dictionary entry count"
        assert quoted == {total}, f"{path.name} quotes {sorted(quoted)}, dictionary has {total}"


def test_entry_docs_lua_module_count_matches_lua_dir():
    modules = len(list((ROOT / "lua").glob("phah_taibun_*.lua")))
    pattern = re.compile(
        r"lua-(\d+)%20modules"
        r"|(\d+) ?[个個] ?(?:Lua 模組|`phah_taibun_\*\.lua`)"
        r"|Lua 模組[(（](\d+) ?[个個]"
    )
    for name in ("README.md", "docs/user-guide.md", "AGENTS.md", "docs/index.html"):
        text = (ROOT / name).read_text(encoding="utf-8")
        counts = {int(next(g for g in m.groups() if g)) for m in pattern.finditer(text)}
        assert counts <= {modules}, f"{name} quotes Lua module counts {sorted(counts)}, lua/ has {modules}"


def test_landing_version_is_release_safe():
    """softwareVersion 佮 pyproject 仝版; 首頁袂使留「猶原裝 0.20.0」這款切版就變錯的句。"""
    version = re.search(r'^version = "([^"]+)"', (ROOT / "pyproject.toml").read_text(encoding="utf-8"), re.M).group(1)
    html = INDEX.read_text(encoding="utf-8")
    assert f'"softwareVersion": "{version}"' in html
    for stale in ("猶原裝 0.20.0", "v0.21.0-beta"):
        assert stale not in html, stale


def test_llms_txt_version_matches_pyproject():
    version = re.search(r'^version = "([^"]+)"', (ROOT / "pyproject.toml").read_text(encoding="utf-8"), re.M).group(1)
    llms = (ROOT / "docs" / "llms.txt").read_text(encoding="utf-8")
    assert f"版本：{version}" in llms


def test_llms_txt_matches_current_input_flow():
    """No Tab-era instructions and the Android APK is named first."""
    llms = (ROOT / "docs" / "llms.txt").read_text(encoding="utf-8")
    assert "無官方 APK" not in llms
    assert "中途 Tab" not in llms
    assert "Tab＋`\\`" not in llms
    android_line = next(line for line in llms.splitlines() if line.startswith("- Android"))
    assert "rime-trime-taigi" in android_line


def test_landing_wordlength_chart_matches_dictionary():
    entries = _dict_entries()
    total = len(entries)
    buckets: dict[str, int] = {"1": 0, "2": 0, "3": 0, "4+": 0}
    for _word, reading in entries:
        n = _syllables(reading)
        buckets["4+" if n >= 4 else str(n)] += 1

    html = INDEX.read_text(encoding="utf-8")
    chart = re.search(r'<figure[^>]*id="chart-wordlength".*?</figure>', html, re.S)
    assert chart, "word-length chart missing"
    rows = re.findall(r'data-syllables="([^"]+)"[^>]*data-count="(\d+)"', chart.group(0))
    assert rows, "chart rows with data-count missing"
    rendered = dict(rows)
    for key, count in buckets.items():
        assert rendered.get(key) == str(count), f"{key}-syllable bucket: page {rendered.get(key)} vs dict {count}"
    assert sum(int(v) for v in rendered.values()) == total
    # The visible label must be the same number, not a stale copy.
    shown = re.findall(r'data-count="(\d+)".*?class="wl-value">([\d,]+)<', chart.group(0), re.S)
    assert len(shown) == len(rows)
    for count, label in shown:
        assert label == f"{int(count):,}", f"chart label {label} vs data-count {count}"


def test_landing_multi_reading_stat_and_examples_match_dictionary():
    readings: dict[str, set[str]] = defaultdict(set)
    for word, reading in _dict_entries():
        readings[word].add(reading)
    multi = sum(1 for word, rs in readings.items() if len(word) == 1 and len(rs) >= 2)

    html = INDEX.read_text(encoding="utf-8")
    assert f"{multi:,}" in html, f"multi-reading character count {multi:,} missing"

    # Each example chip shows a hanzi with its diacritic readings; convert
    # them back to tone numbers and require every reading in the dictionary.
    chips = re.findall(r'<li class="multi-example"[^>]*>(\S+) — ([^<]+)</li>', html)
    assert len(chips) >= 3, "expected at least three multi-reading examples"
    for hanzi, shown in chips:
        for syllable in shown.split("·"):
            numbered = poj_diacritics_to_tone_numbers(syllable.strip())
            assert numbered in readings.get(hanzi, set()), f"{hanzi} {syllable} (→{numbered}) not a dictionary reading"


def test_research_page_holds_moved_details():
    md = RESEARCH.read_text(encoding="utf-8")
    for marker in ("楊允言", "建置流程", "外部資源", "一字多音"):
        assert marker in md, marker
    sidebar = (ROOT / "docs" / "_sidebar.md").read_text(encoding="utf-8")
    assert "research.md" in sidebar
    sitemap = (ROOT / "docs" / "sitemap.xml").read_text(encoding="utf-8")
    assert "/manual/research/" in sitemap


def test_landing_dense_research_blocks_moved_off():
    html = INDEX.read_text(encoding="utf-8")
    for gone in ("resource-ledger", "craft-grid", "pipeline-card", "research-note"):
        assert gone not in html, f"{gone} should live in docs/research.md, not the landing page"


def test_ranking_accuracy_matches_the_checked_in_baseline():
    """重量排序基線了後, 首頁、使用說明、文章的「新排序」數字若無綴咧改, 就是舊成績."""
    baseline = json.loads((ROOT / "tests" / "fixtures" / "ranking_baseline.json").read_text(encoding="utf-8"))
    clause = f"{100 * baseline['coverage']['clause']['1']:.1f}%"
    word = f"{100 * baseline['coverage']['word']['1']:.1f}%"
    html = INDEX.read_text(encoding="utf-8")
    chart = html[html.index('class="rank-chart"') :]
    assert re.search(rf"新排序</span>.*?--w: {re.escape(clause)};.*?rank-value\">{re.escape(clause)}<", chart)
    for name in ("user-guide.md", "research.md", "articles/ranking-2026-12.md", "articles/probability-weights.md"):
        text = (ROOT / "docs" / name).read_text(encoding="utf-8")
        assert clause in text, name
        assert word in text, name
