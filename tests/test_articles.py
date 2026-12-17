"""文章專區 (docs/articles/): Markdown 原稿佮產生的靜態網頁愛仝步, 內底的連結佮圖袂使斷。"""

from __future__ import annotations

import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit

ROOT = Path(__file__).parents[1]
DOCS = ROOT / "docs"
SITE = "https://taigi.anatomind.com/"


def test_article_pages_match_their_markdown():
    """改 docs/articles/*.md 了後無重跑 scripts/build_articles.py, 網站就會是舊文章抑是漏一篇。"""
    r = subprocess.run(
        [sys.executable, "scripts/build_articles.py", "--check"], cwd=ROOT, capture_output=True, text=True
    )
    assert r.returncode == 0, r.stdout + r.stderr


class _Refs(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.refs: list[str] = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        for key in ("href", "src"):
            if a.get(key) and tag in ("a", "img", "link", "script"):
                self.refs.append(a[key])


def _target(page_url: str, ref: str) -> Path | None:
    """站內連結對應的檔案; 站外抑是純錨點回 None."""
    url = urljoin(page_url, ref)
    if not url.startswith(SITE):
        return None
    parts = urlsplit(url)
    path = unquote(parts.path[len(urlsplit(SITE).path) :])
    if parts.fragment.startswith("/") and path == "guide.html":
        # Docsify 路由: guide.html#/agent → docs/agent.md
        route = parts.fragment[1:].split("?")[0]
        return DOCS / f"{route or 'user-guide'}.md"
    if path in ("", "/") or path.endswith("/"):
        return DOCS / path / "index.html"
    return DOCS / path


def test_article_links_and_images_resolve():
    """文章徙位、圖改名了後, 頁面內底的站內連結佮圖攏愛揣會著檔案 (Docsify 路由對 .md)。"""
    pages = sorted((DOCS / "articles").glob("**/index.html"))
    assert len(pages) >= 2
    broken = []
    for page in pages:
        rel = page.relative_to(DOCS).parent.as_posix()
        page_url = SITE + (f"{rel}/" if rel != "." else "")
        parser = _Refs()
        parser.feed(page.read_text(encoding="utf-8"))
        for ref in parser.refs:
            target = _target(page_url, ref.split("?v=")[0])
            if target is not None and not target.is_file():
                broken.append((page.relative_to(DOCS).as_posix(), ref))
    assert not broken, broken
