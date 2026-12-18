"""Static site pages (docs/): shared header navigation and per-page SEO.

The landing page, POJ page, browser playground and the web tools (轉換、詞彙、
文法) are hand-written HTML with a copied header. Drift is invisible until a
visitor on one page cannot reach another, so the nav targets are pinned to be
identical on every page.
"""

from __future__ import annotations

from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin

ROOT = Path(__file__).parents[1]
SITE = "https://taigi.anatomind.com/"
# page file -> its public URL (relative links resolve against it)
PAGES = {
    "docs/index.html": SITE,
    "docs/poj.html": SITE + "poj.html",
    "docs/try/index.html": SITE + "try/",
    "docs/convert/index.html": SITE + "convert/",
    "docs/vocab/index.html": SITE + "vocab/",
    "docs/grammar/index.html": SITE + "grammar/",
    "docs/check/index.html": SITE + "check/",
    "docs/pronounce/index.html": SITE + "pronounce/",
    "docs/read/index.html": SITE + "read/",
    "docs/study/index.html": SITE + "study/",
}
TOOL_PAGES = ["convert", "vocab", "grammar", "check", "pronounce", "read"]
STUDY_PAGES = ["iongji", "hoa2tai", "sandhi", "review", "worksheet"]
for _s in STUDY_PAGES:
    PAGES[f"docs/study/{_s}/index.html"] = SITE + f"study/{_s}/"
# 文章專區 (scripts/build_articles.py 產生): 列表頁佮逐篇文章
PAGES["docs/articles/index.html"] = SITE + "articles/"
for _a in sorted((ROOT / "docs/articles").glob("*/index.html")):
    PAGES[str(_a.relative_to(ROOT))] = SITE + f"articles/{_a.parent.name}/"


class _NavLinks(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.in_nav = False
        self.links: list[list[str]] = []
        self._href: str | None = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "nav" and "site-nav" in (a.get("class") or "").split():
            self.in_nav = True
        elif tag == "a" and self.in_nav:
            self._href = a.get("href") or ""
            self.links.append([self._href, ""])

    def handle_endtag(self, tag):
        if tag == "nav":
            self.in_nav = False
        elif tag == "a":
            self._href = None

    def handle_data(self, data):
        if self._href is not None:
            self.links[-1][1] += data.strip()


def nav_targets(page: str) -> list[tuple[str, str]]:
    parser = _NavLinks()
    parser.feed((ROOT / page).read_text(encoding="utf-8"))
    out = []
    for href, text in parser.links:
        url = urljoin(PAGES[page], href).replace("/index.html", "/")
        out.append((url, text))
    return out


def test_header_nav_is_identical_on_every_page():
    """逐頁頂懸的導覽愛仝款 (目標網址佮文字攏仝), 工具、檢定下拉愛連會著逐个功能。"""
    expected = nav_targets("docs/index.html")
    urls = {url for url, _ in expected}
    for path in [
        "try/",
        "try/#practice",
        *(f"{t}/" for t in TOOL_PAGES),
        "study/",
        *(f"study/{s}/" for s in STUDY_PAGES),
        "articles/",
    ]:
        assert SITE + path in urls, f"首頁導覽愛有 {path}"
    for page in PAGES:
        assert nav_targets(page) == expected, page


class _Head(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.meta: dict[str, str] = {}
        self.links: dict[str, str] = {}
        self.jsonld: list[str] = []
        self.h1 = 0
        self._in_ld = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "meta":
            key = a.get("name") or a.get("property")
            if key:
                self.meta[key] = a.get("content") or ""
        elif tag == "link" and a.get("rel"):
            self.links[a["rel"]] = a.get("href") or ""
        elif tag == "script" and a.get("type") == "application/ld+json":
            self._in_ld = True
            self.jsonld.append("")
        elif tag == "h1":
            self.h1 += 1

    def handle_endtag(self, tag):
        if tag == "script":
            self._in_ld = False

    def handle_data(self, data):
        if self._in_ld:
            self.jsonld[-1] += data


def test_try_page_has_search_and_share_metadata_like_other_pages():
    """網頁試拍愛會予搜尋/分享揣著: canonical、og/twitter、JSON-LD、sitemap 一致。"""
    import json

    head = _Head()
    head.feed((ROOT / "docs/try/index.html").read_text(encoding="utf-8"))
    canonical = SITE + "try/"
    assert head.links["canonical"] == canonical
    assert head.meta["description"]
    assert head.meta["og:url"] == canonical
    for key in ("og:title", "og:description", "og:image", "twitter:card", "twitter:title"):
        assert head.meta.get(key), key
    assert head.h1 == 1
    graph = [node for block in head.jsonld for node in json.loads(block)["@graph"]]
    page = next(n for n in graph if n["@type"] == "WebPage")
    assert page["@id"] == canonical and page["url"] == canonical
    assert any(n["@type"] == "WebApplication" and n["url"] == canonical for n in graph)
    assert f"<loc>{canonical}</loc>" in (ROOT / "docs/sitemap.xml").read_text(encoding="utf-8")


def test_tool_pages_are_part_of_the_main_site():
    """轉換、詞彙、文法逐頁: canonical/og/JSON-LD 指家己, 掛佇「寫台文」網站下, sitemap 有。"""
    import json

    sitemap = (ROOT / "docs/sitemap.xml").read_text(encoding="utf-8")
    for tool in TOOL_PAGES:
        head = _Head()
        head.feed((ROOT / f"docs/{tool}/index.html").read_text(encoding="utf-8"))
        canonical = SITE + f"{tool}/"
        assert head.links["canonical"] == canonical, tool
        assert head.meta["og:url"] == canonical, tool
        assert head.meta["og:site_name"] == "寫台文 Siá Tâi-bûn", tool
        assert head.meta.get("og:image", "").startswith(SITE), tool
        assert head.h1 == 1, tool
        graph = [node for block in head.jsonld for node in json.loads(block)["@graph"]]
        page = next(n for n in graph if n["@type"] == "WebPage")
        assert page["@id"] == canonical and page["isPartOf"] == {"@id": SITE + "#website"}, tool
        assert [i["item"] for i in page["breadcrumb"]["itemListElement"]] == [SITE, canonical], tool
        assert any(n["@type"] == "WebApplication" and n["url"] == canonical for n in graph), tool
        assert f"<loc>{canonical}</loc>" in sitemap, tool
    assert "/thak/</loc>" not in sitemap, "舊入口 /thak/ 已經轉址, sitemap 毋通閣列"


def test_study_pages_sit_under_the_study_overview():
    """檢定練習逐頁: canonical 指家己, 麵包屑 寫台文 → 檢定練習 → 本頁, sitemap 有。"""
    import json

    sitemap = (ROOT / "docs/sitemap.xml").read_text(encoding="utf-8")
    assert f"<loc>{SITE}study/</loc>" in sitemap
    for s in STUDY_PAGES:
        head = _Head()
        head.feed((ROOT / f"docs/study/{s}/index.html").read_text(encoding="utf-8"))
        canonical = SITE + f"study/{s}/"
        assert head.links["canonical"] == canonical == head.meta["og:url"], s
        assert head.h1 == 1, s
        graph = [node for block in head.jsonld for node in json.loads(block)["@graph"]]
        page = next(n for n in graph if n["@type"] == "WebPage")
        crumbs = [i["item"] for i in page["breadcrumb"]["itemListElement"]]
        assert crumbs == [SITE, SITE + "study/", canonical], s
        assert f"<loc>{canonical}</loc>" in sitemap, s


def test_old_thak_entry_redirects_to_converter():
    """舊讀台文入口 (/thak/、thak.anatomind.com 轉來的) 愛 301 去轉換頁, 舊連結袂斷。"""
    rules = {
        tuple(line.split()[:3])
        for line in (ROOT / "docs/_redirects").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.startswith("#")
    }
    for src in ("/thak", "/thak/", "/thak/index.html"):
        assert (src, "/convert/", "301") in rules, src
    assert not (ROOT / "docs/thak/index.html").exists(), "舊頁留咧會佮轉址衝突"
    for page in PAGES:
        assert "thak.anatomind.com" not in (ROOT / page).read_text(encoding="utf-8"), page


class _Assets(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.urls: list[str] = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "link" and a.get("rel") == "stylesheet":
            self.urls.append(a.get("href") or "")
        elif tag == "script" and a.get("src"):
            self.urls.append(a["src"])


def test_site_css_and_js_carry_a_version_query():
    """正式站 CSS/JS 快取 186 工: 本站資產網址無帶 ?v= 的話, 改版了後舊訪客會提著舊樣式
    (2026-10 導覽「工具」下拉因為按呢攏排佇導覽列頂懸)。"""
    for page in PAGES:
        parser = _Assets()
        parser.feed((ROOT / page).read_text(encoding="utf-8"))
        local = [u for u in parser.urls if not u.startswith(("http:", "https:", "//"))]
        assert local, page
        for url in local:
            assert "?v=" in url, f"{page}: {url}"


def test_site_css_and_js_version_is_one_value_per_file():
    """仝一个檔案佇逐頁愛仝一个 ?v=: 改 CSS/JS 了後若有頁猶指舊 ?v=, 彼頁的訪客會拄著 186 工的舊快取
    (導覽選單修好矣, 猶有頁袂使用)。"""
    seen: dict[str, dict[str, list[str]]] = {}
    for page in PAGES:
        parser = _Assets()
        parser.feed((ROOT / page).read_text(encoding="utf-8"))
        for url in parser.urls:
            if url.startswith(("http:", "https:", "//")) or "?v=" not in url:
                continue
            path, version = url.split("?v=")
            name = (ROOT / page).parent.joinpath(path).resolve().relative_to(ROOT).as_posix()
            seen.setdefault(name, {}).setdefault(version, []).append(page)
    stale = {n: v for n, v in seen.items() if len(v) > 1}
    assert not stale, stale


class _Footer(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.inside = False
        self.links: list[list[str]] = []
        self._open = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "nav" and a.get("aria-label") == "頁尾連結":
            self.inside = True
        elif tag == "a" and self.inside:
            self._open = True
            self.links.append([a.get("href") or "", ""])

    def handle_endtag(self, tag):
        if tag == "nav":
            self.inside = False
        elif tag == "a":
            self._open = False

    def handle_data(self, data):
        if self._open:
            self.links[-1][1] += data.strip()


def test_guide_page_third_party_scripts_are_pinned_with_sri():
    """Docsify 佮外掛 (jsdelivr) 愛釘版號加 integrity: 浮動版本一更新使用說明就壞, 抑是予人換掉。"""
    import re

    html = (ROOT / "docs/guide.html").read_text(encoding="utf-8")
    cdn = re.findall(r"<(?:script|link)\b[^>]*(?:src|href)=\"(https://cdn\.jsdelivr\.net/[^\"]+)\"[^>]*>", html)
    cdn = [u for u in cdn if not u.endswith("/")]
    assert len(cdn) >= 5
    for tag in re.findall(r"<(?:script|link)\b[^>]*cdn\.jsdelivr\.net/npm/[^>]*>", html):
        assert re.search(r"@\d+\.\d+\.\d+/", tag), f"版號無釘死: {tag}"
        assert 'integrity="sha384-' in tag and "crossorigin" in tag, tag


def test_footer_links_are_identical_on_every_page():
    """逐頁頁尾愛仝一組連結 (原本六款, 有的重複「寫作檢查」佮「檢定練習」, 有的無使用說明)。"""
    expected = None
    for page, url in PAGES.items():
        parser = _Footer()
        parser.feed((ROOT / page).read_text(encoding="utf-8"))
        got = [(urljoin(url, href).replace("/index.html", "/"), text) for href, text in parser.links]
        assert len({t for _, t in got}) == len(got), f"{page}: 頁尾連結重複"
        expected = expected or got
        assert got == expected, page


def _manual_heading_ids(slug: str) -> set[str]:
    """靜態使用說明頁 (scripts/build_guide_pages.py) 照原稿算出的標題 id."""
    import sys

    sys.path.insert(0, str(ROOT / "scripts"))
    import build_guide_pages as bgp
    from build_articles import _md

    tokens = _md.parse((ROOT / f"docs/{slug}.md").read_text(encoding="utf-8"))
    seen: dict[str, int] = {}
    ids = set()
    for i, tok in enumerate(tokens):
        if tok.type == "heading_open":
            s = bgp.docsify_slug(bgp._inline_text(tokens[i + 1]))
            n = seen.get(s, 0)
            seen[s] = n + 1
            ids.add(s if n == 0 else f"{s}-{n}")
    return ids


def test_landing_manual_links_point_at_static_manual_sections():
    """首頁內文連去使用說明愛用靜態頁 /manual/<slug>/#章節 (有頂懸導覽), 毋是無導覽的 guide.html Docsify;
    #章節 愛真正存在 (標題改名了, 連結就斷)。"""
    import re
    from urllib.parse import unquote

    html = (ROOT / "docs/index.html").read_text(encoding="utf-8")
    body = html.split('<main id="main">', 1)[1]
    assert "guide.html" not in body
    links = re.findall(r'href="manual/([\w-]+)/#([^"]+)"', body)
    assert links, "首頁愛有連去使用說明章節的連結"
    missing = [(slug, frag) for slug, frag in links if unquote(frag) not in _manual_heading_ids(slug)]
    assert not missing, missing


def test_download_button_opens_latest_stable_release_not_the_release_list():
    """「下載」愛去最新正式版 (releases/latest): releases 列表上頭是 beta 預告版, 初次來的人會當做愛裝彼个。"""
    latest = "https://github.com/soanseng/rime-phah-taibun/releases/latest"
    for page in PAGES:
        assert nav_targets(page)[-1] == (latest, "下載"), page


def test_study_data_files_are_not_gitignored():
    """根目錄 .gitignore 的 data/ 會吞著 docs/study/data/ (2026-10 首擺部署 JSON 全無去, 回首頁 HTML)。"""
    import subprocess

    files = sorted(str(p.relative_to(ROOT)) for p in (ROOT / "docs/study/data").glob("*.json"))
    assert len(files) >= 3
    r = subprocess.run(["git", "check-ignore", *files], cwd=ROOT, capture_output=True, text=True)
    assert r.stdout.strip() == "", f"予 .gitignore 擋著: {r.stdout}"


MANUAL_SLUGS = ["user-guide", "quickstart-card", "packaged-installers", "android", "tools", "tts", "agent", "research"]

# 公開網址 -> 檔案 (sitemap 逐條攏愛對著一頁, .md 是 guide 的 Docsify 內容, 另外處理)
INDEXABLE = (
    {canonical: page for page, canonical in PAGES.items() if page != "docs/poj.html"}
    | {
        SITE + "poj": "docs/poj.html",
        SITE + "guide": "docs/guide.html",
        SITE + "manual/": "docs/manual/index.html",
    }
    | {f"{SITE}manual/{slug}/": f"docs/manual/{slug}/index.html" for slug in MANUAL_SLUGS}
)


def _sitemap_locs() -> list[str]:
    import re

    return re.findall(r"<loc>([^<]+)</loc>", (ROOT / "docs/sitemap.xml").read_text(encoding="utf-8"))


def test_every_page_has_search_and_share_metadata():
    """逐頁 (包含使用說明) 攏愛有: canonical=家己、description、og/twitter 分享卡、index 允准。
    少一項, Google 搜尋結果抑是 LINE/FB 分享就無標題、無圖抑是指去別頁。"""
    for canonical, page in INDEXABLE.items():
        head = _Head()
        head.feed((ROOT / page).read_text(encoding="utf-8"))
        assert head.links.get("canonical") == canonical, page
        assert 30 <= len(head.meta.get("description", "")) <= 160, page
        assert head.meta.get("og:url") == canonical, page
        for key in ("og:title", "og:description", "og:image", "twitter:card", "twitter:title"):
            assert head.meta.get(key), f"{page}: {key}"
        assert "noindex" not in head.meta.get("robots", ""), page
        assert head.links.get("apple-touch-icon"), page


def test_sitemap_lists_exactly_the_indexable_pages():
    """sitemap 愛列逐頁的 canonical (無列的頁 Google 較慢揣著), 也袂使列無存在抑轉址的網址。"""
    locs = [u for u in _sitemap_locs() if not u.endswith(".md")]
    assert sorted(locs) == sorted(INDEXABLE), set(locs) ^ set(INDEXABLE)
    robots = (ROOT / "docs/robots.txt").read_text(encoding="utf-8")
    assert f"Sitemap: {SITE}sitemap.xml" in robots


def test_unknown_url_gets_a_real_404_page():
    """查無的網址愛回 404 (毋是首頁 200): 若回首頁, Google 當做 soft 404、重複內容。
    Cloudflare Workers assets 照 wrangler 的 not_found_handling 回 docs/404.html。"""
    import json
    import re

    cfg = json.loads(re.sub(r"^\s*//.*$", "", (ROOT / "wrangler.jsonc").read_text(), flags=re.M))
    assert cfg["assets"]["not_found_handling"] == "404-page"
    head = _Head()
    head.feed((ROOT / "docs/404.html").read_text(encoding="utf-8"))
    assert "noindex" in head.meta.get("robots", "")
    assert head.h1 == 1


def test_grammar_note_examples_are_wellformed_tl():
    """文法筆記例句 (真引擎打字測試的語料): 台羅逐音節愛是合法臺羅
    (kiaⁿ 是白話字鼻音符, 拍袂出來), 純漢字句的字數愛佮音節數對齊
    (對袂齊 = 漢字抑是台羅寫重/寫漏)。"""
    import json

    from tests.test_real_rime import (
        _GRAMMAR_HAN_PUNCT_RE,
        _GRAMMAR_HAN_RE,
        _TL_SYLLABLE_RE,
        _grammar_example_keys,
    )

    notes = json.loads((ROOT / "docs/thak/data-public/grammar-notes.json").read_text(encoding="utf-8"))["notes"]
    bad = []
    for note in notes:
        for example in note.get("examples", []):
            keys = _grammar_example_keys(example["tl"])
            malformed = [syl for syl in keys if not _TL_SYLLABLE_RE.fullmatch(syl)]
            if malformed:
                bad.append((note["id"], example["tl"], malformed))
                continue
            hanzi = _GRAMMAR_HAN_PUNCT_RE.sub("", example["han"])
            if _GRAMMAR_HAN_RE.fullmatch(hanzi) and len(hanzi) != len(keys):
                bad.append((note["id"], example["han"], f"{len(hanzi)} 字 vs {len(keys)} 音節"))
    assert not bad, bad


def test_grammar_notes_are_in_the_static_html():
    """文法筆記愛直接寫佇 HTML: 搜尋引擎免跑 JS 就讀會著, 頁面嘛免等 JSON 才有內容 (LCP)。
    HTML 愛佮 grammar-notes.json 仝步 (改 JSON 了後跑 scripts/build_grammar_page.py)。"""
    import json
    import subprocess
    import sys

    r = subprocess.run(
        [sys.executable, "scripts/build_grammar_page.py", "--check"], cwd=ROOT, capture_output=True, text=True
    )
    assert r.returncode == 0, r.stdout + r.stderr
    html = (ROOT / "docs/grammar/index.html").read_text(encoding="utf-8")
    notes = json.loads((ROOT / "docs/thak/data-public/grammar-notes.json").read_text(encoding="utf-8"))["notes"]
    for n in notes:
        assert f'id="note-{n["id"]}"' in html, n["id"]
