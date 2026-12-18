# ruff: noqa: RUF001, RUF002, RUF003
"""台語台「台語新詞辭庫」(https://www.taigitv.org.tw/taigi-words)，CC BY 4.0。

公視台語台請專家學者定期討論新興詞彙（體育、科技、飲食等）的台語講法。
這支 script 三个子命令：

    fetch    爬全站，寫 scripts/taigitv_words.tsv（可 commit、可 diff 的快照）
    check    爬全站佮快照比；有新增／刪除／改動就 exit 1（發版前跑）
    entries  快照 → 字典來源 TSV（華語<TAB>漢羅<TAB>rime key），build_all Step 3f 用

快照欄位：id<TAB>漢羅<TAB>讀音（TL，多个用 | 隔）<TAB>對應華語<TAB>標籤（| 隔）
`entries` 干焦讀快照，建字典免網路。
"""

from __future__ import annotations

import argparse
import html
import re
import sys
import time
import unicodedata
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

try:
    from scripts.build_dictionary_supplement import romanization_to_rime_key
except ModuleNotFoundError:
    from build_dictionary_supplement import romanization_to_rime_key

BASE_URL = "https://www.taigitv.org.tw/taigi-words"
USER_AGENT = "rime-phah-taibun-dict-builder (+https://github.com/soanseng/rime-phah-taibun)"
SNAPSHOT_PATH = Path("scripts/taigitv_words.tsv")
MAX_PAGES = 1000  # 現在 180 頁；上限干焦擋無限迴圈
RETRIES = 3

EXIT_CHANGED = 1
EXIT_UNREACHABLE = 2

_BLOCK_SPLIT = 'class="btngaa'
_TITLE_RE = re.compile(r'taigi-words/(\d+)"\s+title="([^"]*)"')
_READING_RE = re.compile(r'<p class="eng[^"]*">\s*<span[^>]*>(.*?)</span>', re.S)
_HUA_RE = re.compile(r"對應華語：</div>\s*<div[^>]*>\s*<span[^>]*>(.*?)</span>", re.S)
_TAG_RE = re.compile(r'<b><a href="[^"]*"\s+title="#([^"]*)"')
_HUA_NOTE_RE = re.compile(r"[（(][^）)]*[）)]")
_CJK_RE = re.compile(r"[\u3400-\u9fff\U00020000-\U0003ffff]")


@dataclass(frozen=True)
class Word:
    id: int
    han: str
    readings: tuple[str, ...]
    hua: str
    tags: tuple[str, ...]


def parse_page(page_html: str) -> list[Word]:
    """Parse one list page. A block we cannot read raises: never drop words silently."""
    words = []
    for block in page_html.split(_BLOCK_SPLIT)[1:]:
        title = _TITLE_RE.search(block)
        hua = _HUA_RE.search(block)
        readings = tuple(html.unescape(r).strip() for r in _READING_RE.findall(block))
        if not title or not hua or not readings:
            raise ValueError(f"unrecognised taigi-words entry markup: {block[:200]!r}")
        words.append(
            Word(
                id=int(title.group(1)),
                han=html.unescape(title.group(2)).strip(),
                readings=readings,
                hua=html.unescape(hua.group(1)).strip(),
                tags=tuple(html.unescape(t) for t in _TAG_RE.findall(block)),
            )
        )
    return words


def http_get(url: str) -> str:
    last: Exception | None = None
    for attempt in range(RETRIES):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=30) as resp:
                return resp.read().decode("utf-8")
        except OSError as exc:
            last = exc
            time.sleep(2 * (attempt + 1))
    raise OSError(f"GET {url} failed after {RETRIES} tries: {last}")


def fetch_all(get: Callable[[str], str] = http_get, delay: float = 0.5) -> list[Word]:
    """Walk ?page=1.. until an empty page; dedup by id (new words shift pages mid-crawl)."""
    by_id: dict[int, Word] = {}
    for page in range(1, MAX_PAGES + 1):
        words = parse_page(get(f"{BASE_URL}?page={page}"))
        if not words:
            break
        for w in words:
            by_id.setdefault(w.id, w)
        if delay:
            time.sleep(delay)
    else:
        raise RuntimeError(f"taigi-words still had entries after {MAX_PAGES} pages")
    return sorted(by_id.values(), key=lambda w: w.id)


def write_snapshot(words: list[Word], path: Path) -> None:
    with path.open("w", encoding="utf-8") as out:
        for w in sorted(words, key=lambda w: w.id):
            out.write(f"{w.id}\t{w.han}\t{'|'.join(w.readings)}\t{w.hua}\t{'|'.join(w.tags)}\n")


def read_snapshot(path: Path) -> list[Word]:
    words = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line:
            continue
        id_, han, readings, hua, tags = line.split("\t")
        words.append(Word(int(id_), han, tuple(readings.split("|")), hua, tuple(t for t in tags.split("|") if t)))
    return sorted(words, key=lambda w: w.id)


def diff_snapshots(old: list[Word], new: list[Word]) -> tuple[list[Word], list[Word], list[tuple[Word, Word]]]:
    old_by_id = {w.id: w for w in old}
    new_by_id = {w.id: w for w in new}
    added = [w for i, w in new_by_id.items() if i not in old_by_id]
    removed = [w for i, w in old_by_id.items() if i not in new_by_id]
    changed = [(old_by_id[i], w) for i, w in new_by_id.items() if i in old_by_id and old_by_id[i] != w]
    return added, removed, changed


def build_entries(words: list[Word]) -> tuple[list[tuple[str, str, str]], dict[str, int]]:
    """Words → (華語, 漢羅, rime key) rows. Every reading is its own 詞身份 (漢羅, key).

    Skipped, not guessed: readings that are not plain TL (「kué/ké-á」、「A + B」),
    and titles with no 漢字 or with spaces (pure romanisation like 「hí-tooh」 —
    the dictionary already derives those from the reading).
    """
    stats = {"words": len(words), "entries": 0, "skipped_invalid": 0, "skipped_title": 0, "dupe_collapsed": 0}
    entries: list[tuple[str, str, str]] = []
    seen: set[tuple[str, str]] = set()
    for w in words:
        if not _CJK_RE.search(w.han) or any(c.isspace() for c in w.han):
            stats["skipped_title"] += len(w.readings)
            continue
        if any(unicodedata.category(c) == "Co" for c in w.han):  # PUA glyphs render as tofu
            stats["skipped_title"] += len(w.readings)
            continue
        hua = _HUA_NOTE_RE.sub("", w.hua).strip() or w.hua
        for reading in w.readings:
            code = romanization_to_rime_key(reading)
            if code is None:
                stats["skipped_invalid"] += 1
                continue
            if (w.han, code) in seen:
                stats["dupe_collapsed"] += 1
                continue
            seen.add((w.han, code))
            entries.append((hua, w.han, code))
    stats["entries"] = len(entries)
    return entries, stats


def _print_diff(added: list[Word], removed: list[Word], changed: list[tuple[Word, Word]]) -> None:
    for w in added:
        print(f"+ {w.id}\t{w.han}\t{'|'.join(w.readings)}\t{w.hua}")
    for w in removed:
        print(f"- {w.id}\t{w.han}\t{'|'.join(w.readings)}\t{w.hua}")
    for old, new in changed:
        print(f"~ {new.id}\t{old.han}→{new.han}\t{'|'.join(old.readings)}→{'|'.join(new.readings)}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="台語台台語新詞辭庫 snapshot / check / dictionary entries")
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ("fetch", "check"):
        p = sub.add_parser(name)
        p.add_argument("--snapshot", type=Path, default=SNAPSHOT_PATH)
        p.add_argument("--delay", type=float, default=0.5, help="seconds between page requests")
    p = sub.add_parser("entries")
    p.add_argument("--snapshot", type=Path, default=SNAPSHOT_PATH)
    p.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)

    if args.cmd == "entries":
        entries, stats = build_entries(read_snapshot(args.snapshot))
        with args.output.open("w", encoding="utf-8") as out:
            for hua, han, code in entries:
                out.write(f"{hua}\t{han}\t{code}\n")
        print(f"  taigitv words: {stats}")
        return 0

    try:
        words = fetch_all(delay=args.delay)
    except OSError as exc:
        print(f"UNREACHABLE: {exc}", file=sys.stderr)
        return EXIT_UNREACHABLE

    if args.cmd == "fetch":
        write_snapshot(words, args.snapshot)
        print(f"wrote {len(words)} words to {args.snapshot}")
        return 0

    added, removed, changed = diff_snapshots(read_snapshot(args.snapshot), words)
    if not (added or removed or changed):
        print(f"taigitv words up to date ({len(words)} words)")
        return 0
    _print_diff(added, removed, changed)
    print(
        f"CHANGED: +{len(added)} -{len(removed)} ~{len(changed)}; "
        f"run `uv run python scripts/taigitv_words.py fetch`, review the diff, rebuild the dictionary"
    )
    return EXIT_CHANGED


if __name__ == "__main__":
    sys.exit(main())
