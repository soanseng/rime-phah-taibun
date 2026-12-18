# ruff: noqa: E501, RUF001  -- HTML 模板佮台文全形標點
"""使用說明靜態網頁: docs/*.md (Docsify 內容) → docs/manual/<slug>/index.html 佮 docs/manual/index.html.

Docsify 靠 JS 才有內文, 搜尋引擎佮 AI 爬蟲看無。這个腳本照 Markdown 原稿產生一份純 HTML
(互動版 /guide 照舊), 標題的 id 照 Docsify 的算法, 所以 `#章節` 連結兩邊攏會通。
改 docs/*.md 了後重跑:

    uv run python scripts/build_guide_pages.py          # 寫入 HTML 佮 sitemap
    uv run python scripts/build_guide_pages.py --check  # 檢查仝步 (測試用)
"""

from __future__ import annotations

import argparse
import re
import sys
from urllib.parse import unquote

from build_articles import (
    BREAD_HOME,
    CSS,
    DOCS,
    ROOT,
    SITE,
    SITE_JS,
    _md,
    esc,
    finish_html,
    footer,
    head,
    header,
)

MANUAL = DOCS / "manual"
SITEMAP = DOCS / "sitemap.xml"

# slug (= docs/<slug>.md) -> (標題後綴, description 30-160 字)
PAGES: dict[str, str] = {
    "user-guide": "寫台文完整使用說明：Rime 台語輸入法安裝、POJ／TL 拼音輸入、漢羅混寫、選字、自訂詞庫、注音反查、萬用查字、快捷鍵與疑難排解。",
    "quickstart-card": "寫台文一分鐘上手：電腦與 Android 的安裝、第一句台語練習、常用快捷鍵與基本排錯，整理在一頁。",
    "packaged-installers": "寫台文 Windows 安裝包 PhahTaiBunSetup.exe 的下載、安裝、驗證 SHA256 與 Linux／macOS 手動安裝說明。",
    "android": "寫台文 Android 部署：同文 Trime 或 fcitx5-android 安裝台語輸入法、匯入 Trime 一鍵包、重新部署與更新。",
    "tools": "寫台文網頁工具原理與名詞：漢羅轉換、寫作檢查、詞彙查詢、文法筆記、檢定練習各自做啥、資料哪裡來。",
    "tts": "寫台文轉換頁的台語語音合成：使用 Meta MMS-TTS 台灣台語模型在瀏覽器本機唸出台文，說明限制與授權。",
    "agent": "taigi-check：讓 AI agent（Claude、Codex 等）檢查與修正台語文的 Skill 與 MCP 伺服器，說明安裝、指令與台語能力小考。",
    "research": "寫台文使用的資料來源與研究：ChhoeTaigi、教育部辭典、語料庫詞頻、LKK 用字規範與授權標示。",
}
ORDER = ["quickstart-card", "user-guide", "packaged-installers", "android", "tools", "tts", "agent", "research"]
assert set(ORDER) == set(PAGES)

_SLUG_STRIP = re.compile(r"[\u2000-\u206F\u2E00-\u2E7F\\'!\"#$%&()*+,./:;<=>?@\[\]^`{|}~]")


def docsify_slug(text: str) -> str:
    """照 Docsify 4 的標題 id 算法, 舊的 #章節 連結才會對著。"""
    s = _SLUG_STRIP.sub("", text.strip().lower())
    s = re.sub(r"\s", "-", s)
    s = re.sub(r"-+", "-", s)
    return re.sub(r"^(\d)", r"_\1", s)


def _fix_href(href: str) -> str:
    href = unquote(href)
    m = re.fullmatch(r"([\w-]+)\.md(#.*)?", href)
    if m and m.group(1) in PAGES:
        return f"/manual/{m.group(1)}/{m.group(2) or ''}"
    m = re.fullmatch(r"#/([\w-]+)", href)
    if m and m.group(1) in PAGES:
        return f"/manual/{m.group(1)}/"
    if re.match(r"(?:[a-z][a-z0-9+.-]*:|#|/)", href):
        return href
    return "/" + href


_RAW_URL_ATTR = re.compile(r'\b(src|href|poster)="([^"]*)"')


def _fix_raw_html_urls(html: str) -> str:
    """原稿內底直接寫的 HTML (<video src="demo/x.mp4">、<a href="check/">) 嘛愛照網站根目錄算,
    毋是對 /manual/<slug>/ 算 (Docsify 是對 / 算)。"""

    def fix(m: re.Match) -> str:
        value = m.group(2)
        if re.match(r"(?:[a-z][a-z0-9+.-]*:|#|/)", value):
            return m.group(0)
        return f'{m.group(1)}="{_fix_href(value)}"'

    return _RAW_URL_ATTR.sub(fix, html)


def _inline_text(tok) -> str:
    return "".join(c.content for c in tok.children or [] if c.type in ("text", "code_inline"))


def render(markdown: str) -> tuple[str, str, list[tuple[str, str]]]:
    """回傳 (h1 標題, 內文 HTML, [(id, h2 標題)])。"""
    tokens = _md.parse(markdown)
    seen: dict[str, int] = {}
    title = ""
    toc: list[tuple[str, str]] = []
    for i, tok in enumerate(tokens):
        if tok.type == "heading_open":
            text = _inline_text(tokens[i + 1])
            slug = docsify_slug(text)
            n = seen.get(slug, 0)
            seen[slug] = n + 1
            hid = slug if n == 0 else f"{slug}-{n}"
            if tok.tag == "h1" and not title:
                title = text
            elif tok.tag == "h2":
                toc.append((hid, text))
            tok.attrSet("id", hid)
        for t in [tok, *(tok.children or [])]:
            if t.type in ("html_block", "html_inline"):
                t.content = _fix_raw_html_urls(t.content)
            elif t.type == "link_open":
                t.attrSet("href", _fix_href(t.attrGet("href") or ""))
                t.attrs.pop("title", None)
            elif t.type == "image":
                t.attrSet("src", _fix_href(t.attrGet("src") or ""))
                size = re.search(r":size=(\d+)x(\d+)", t.attrGet("title") or "")
                if size:
                    t.attrSet("width", size.group(1))
                    t.attrSet("height", size.group(2))
                t.attrs.pop("title", None)
    # 章節 h1 愛予頁面頂懸家己的 h1 (這馬 body 內底的 h1 毋免)
    body = _md.renderer.render(tokens, _md.options, {})
    body = re.sub(r"\A\s*<h1[^>]*>.*?</h1>\s*", "", body, count=1, flags=re.S)
    # 原稿內底直接寫的 HTML 連結 (Docsify 路由 #/slug) 嘛愛轉
    body = re.sub(
        r'href="#/([\w-]+)"', lambda m: f'href="/manual/{m.group(1)}/"' if m.group(1) in PAGES else m.group(0), body
    )
    return title, finish_html(body), toc


def url(slug: str) -> str:
    return f"{SITE}manual/{slug}/"


def _fix_nav(page: str) -> str:
    """頂懸導覽的「使用說明」標做目前頁 (header() 預設標「文章」)。"""
    page = page.replace(
        '<a href="../../articles/" aria-current="page">文章</a>', '<a href="../../articles/">文章</a>', 1
    )
    return page.replace(
        '<a href="../../manual/">使用說明</a', '<a href="../../manual/" aria-current="page">使用說明</a', 1
    )


def render_page(slug: str, title: str, body: str, toc: list[tuple[str, str]], titles: dict[str, str]) -> str:
    desc = PAGES[slug]
    full_title = f"{title}｜寫台文 Siá Tâi-bûn"
    ld = {
        "@context": "https://schema.org",
        "@type": "TechArticle",
        "@id": url(slug),
        "url": url(slug),
        "headline": title,
        "description": desc,
        "inLanguage": "zh-Hant-TW",
        "author": {"@type": "Organization", "name": "寫台文 Siá Tâi-bûn", "url": SITE},
        "isPartOf": {"@id": f"{SITE}manual/"},
        "breadcrumb": {
            "@type": "BreadcrumbList",
            "itemListElement": [
                BREAD_HOME,
                {"@type": "ListItem", "position": 2, "name": "使用說明", "item": f"{SITE}manual/"},
                {"@type": "ListItem", "position": 3, "name": title, "item": url(slug)},
            ],
        },
    }
    out = head(title=full_title, description=desc, url=url(slug), prefix="../../", og_type="article", ld=ld, css=CSS)
    chips = "".join(
        f'<a class="art-filter" href="../{s}/"'
        + (' aria-current="true"' if s == slug else "")
        + f">{esc(titles[s])}</a>"
        for s in ORDER
    )
    toc_html = ""
    if len(toc) > 3:
        items = "".join(f'<li><a href="#{esc(i)}">{esc(t)}</a></li>' for i, t in toc)
        toc_html = f'<nav class="manual-toc" aria-label="本頁目錄"><h2>本頁目錄</h2><ol>{items}</ol></nav>'
    out += (
        "\n"
        + _fix_nav(header("../../", "../../articles/"))
        + f"""
    <main id="main">
      <article class="art">
        <header class="art-head container art-narrow">
          <p class="art-crumb"><a href="../">使用說明</a></p>
          <h1>{esc(title)}</h1>
          <p class="lead">{esc(desc)}</p>
          <nav class="art-filters" aria-label="使用說明目錄">{chips}</nav>
          <p>互動版（含搜尋）：<a href="../../guide.html#/{"" if slug == "user-guide" else slug}">在使用說明頁開啟</a></p>
          {toc_html}
        </header>
        <div class="prose container art-narrow">
{body}
        </div>
      </article>
    </main>
"""
    )
    return out + footer("../../", [SITE_JS])


def render_index(titles: dict[str, str]) -> str:
    desc = (
        "寫台文使用說明總覽：快速上手、完整使用說明、Windows 與 Android 安裝、網頁工具、AI agent 台文檢查、資料來源。"
    )
    ld = {
        "@context": "https://schema.org",
        "@type": "CollectionPage",
        "@id": f"{SITE}manual/",
        "url": f"{SITE}manual/",
        "name": "寫台文使用說明總覽",
        "inLanguage": "zh-Hant-TW",
        "description": desc,
        "breadcrumb": {
            "@type": "BreadcrumbList",
            "itemListElement": [
                BREAD_HOME,
                {"@type": "ListItem", "position": 2, "name": "使用說明", "item": f"{SITE}manual/"},
            ],
        },
        "hasPart": [{"@type": "TechArticle", "headline": titles[s], "url": url(s)} for s in ORDER],
    }
    out = head(
        title="寫台文使用說明總覽｜台語輸入法安裝與操作｜寫台文 Siá Tâi-bûn",
        description=desc,
        url=f"{SITE}manual/",
        prefix="../",
        og_type="website",
        ld=ld,
        css=CSS,
    )
    items = "\n".join(
        f'          <li class="art-item"><h2><a href="{s}/">{esc(titles[s])}</a></h2><p class="art-summary">{esc(PAGES[s])}</p></li>'
        for s in ORDER
    )
    page = header("../", "../articles/").replace(
        '<a href="../articles/" aria-current="page">文章</a>', '<a href="../articles/">文章</a>', 1
    )
    page = page.replace('<a href="../manual/">使用說明</a', '<a href="../manual/" aria-current="page">使用說明</a', 1)
    out += (
        "\n"
        + page
        + f"""
    <main id="main">
      <section class="art-hero">
        <div class="container art-narrow">
          <h1>寫台文使用說明</h1>
          <p class="lead">Rime 台語輸入法怎樣安裝、怎樣打字、怎樣用網頁工具。這是純 HTML 版；<a href="../guide.html">互動版（含搜尋與側欄）在這裡</a>。</p>
        </div>
      </section>
      <section class="art-index">
        <div class="container art-narrow">
          <ol class="art-list">
{items}
          </ol>
        </div>
      </section>
    </main>
"""
    )
    return out + footer("../", [SITE_JS])


def render_sitemap(xml: str) -> str:
    urls = [f"{SITE}manual/"] + [url(s) for s in ORDER]
    block = "\n".join(
        f"  <url>\n    <loc>{u}</loc>\n    <changefreq>monthly</changefreq>\n    <priority>{'0.8' if u == f'{SITE}manual/' else '0.7'}</priority>\n  </url>"
        for u in urls
    )
    pattern = re.compile(r"(  <!-- manual:begin -->\n).*?(  <!-- manual:end -->)", re.S)
    if not pattern.search(xml):
        raise SystemExit(f"{SITEMAP.relative_to(ROOT)}: 揣無 <!-- manual:begin/end --> 標記")
    return pattern.sub(lambda m: f"{m.group(1)}{block}\n{m.group(2)}", xml, count=1)


def outputs() -> dict:
    rendered = {s: render((DOCS / f"{s}.md").read_text(encoding="utf-8")) for s in ORDER}
    titles = {s: r[0] for s, r in rendered.items()}
    out = {MANUAL / "index.html": render_index(titles)}
    for s, (title, body, toc) in rendered.items():
        out[MANUAL / s / "index.html"] = render_page(s, title, body, toc, titles)
    out[SITEMAP] = render_sitemap(SITEMAP.read_text(encoding="utf-8"))
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="只檢查網頁佮 Markdown 仝步, 無寫入")
    args = ap.parse_args()
    out = outputs()
    stale = [p for p, s in out.items() if not p.exists() or p.read_text(encoding="utf-8") != s]
    if args.check:
        for p in stale:
            print(f"{p.relative_to(ROOT)} 佮 docs/*.md 無仝步: 跑 scripts/build_guide_pages.py")
        return 1 if stale else 0
    for p in stale:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(out[p], encoding="utf-8")
    print(f"使用說明 {len(PAGES)} 頁；寫入 {len(stale)} 个檔案")
    return 0


if __name__ == "__main__":
    sys.exit(main())
