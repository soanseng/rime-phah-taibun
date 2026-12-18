# ruff: noqa: RUF002
"""使用說明靜態頁: 佮 docs/*.md 仝步, 章節連結攏揣會著 (Docsify 的 #章節 舊連結嘛會通)。"""

import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import build_guide_pages as bgp  # noqa: E402


def _html(slug: str) -> str:
    return (bgp.MANUAL / slug / "index.html").read_text(encoding="utf-8")


def test_static_pages_are_in_sync_with_markdown():
    r = subprocess.run(
        [sys.executable, "scripts/build_guide_pages.py", "--check"], cwd=ROOT, capture_output=True, text=True
    )
    assert r.returncode == 0, r.stdout


def test_every_anchor_link_resolves_to_a_heading_id():
    """user-guide.md 內底 `#八、注音反查（華→台）` 這款連結, 轉做靜態頁了後 id 愛對會著。"""
    ids = {s: set(re.findall(r' id="([^"]+)"', _html(s))) for s in bgp.ORDER}
    bad = []
    for s in bgp.ORDER:
        for href in re.findall(r'href="([^"]*)"', _html(s)):
            href = unquote(href)
            m = re.fullmatch(r"(?:/manual/([\w-]+)/)?#(.+)", href)
            if m:
                target = m.group(1) or s
                if m.group(2) not in ids[target]:
                    bad.append((s, href))
    assert not bad, bad


def test_no_docsify_leftovers_in_static_html():
    for s in bgp.ORDER:
        page = _html(s)
        assert ".md" not in " ".join(re.findall(r'href="([^"]*)"', page)), s
        assert ":size=" not in page and ":ignore" not in page, s
        assert page.count("<h1") == 1, s


def test_raw_html_urls_in_static_manual_resolve_from_site_root():
    """Raw HTML attributes in Markdown must not resolve beneath /manual/<slug>/."""
    source = """
<video src="demo/demo-part2.mp4"></video>
<a href="check/">寫作檢查</a>
<img src="/assets/img/quickstart.svg" alt="快速上手">
"""
    _, body, _ = bgp.render(source)
    assert 'src="/demo/demo-part2.mp4"' in body
    assert 'href="/check/"' in body
    assert 'src="/assets/img/quickstart.svg"' in body


def test_local_urls_in_static_manual_point_at_existing_files():
    """Every local src/href in a generated manual page (resolved from its own URL) must exist in docs/
    (S03: demo videos and tool links 404ed under /manual/<slug>/)."""
    from urllib.parse import urljoin, urlsplit

    bad = []
    for s in bgp.ORDER:
        page_url = f"{bgp.SITE}manual/{s}/"
        for ref in re.findall(r'\b(?:href|src)="([^"]*)"', _html(s)):
            url = urljoin(page_url, ref)
            if not url.startswith(bgp.SITE):
                continue
            path = unquote(urlsplit(url).path[1:])
            target = bgp.DOCS / path
            if path == "" or path.endswith("/"):
                target = target / "index.html"
            if not (target.is_file() or target.with_suffix(".html").is_file()):
                bad.append((s, ref))
    assert not bad, bad
