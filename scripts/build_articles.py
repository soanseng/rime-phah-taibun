# ruff: noqa: E501, RUF001  -- HTML 模板佮台文全形標點
"""文章專區: docs/articles/*.md → docs/articles/index.html 佮 docs/articles/<slug>/index.html 靜態網頁.

文章用 Markdown 寫, 頭前一段 front matter (YAML):

    ---
    title: 組句搭配表 octagram
    date: 2026-12-17
    tags: [技術分享, 輸入法]
    summary: 一句話講這篇咧講啥.
    ---

網站內底的連結佮圖寫對網站根目錄起算 (/guide.html#/agent、/octagram.svg).
改文章抑是加新文章了後重跑:

    uv run python scripts/build_articles.py          # 寫入 HTML 佮 sitemap
    uv run python scripts/build_articles.py --check  # 檢查仝步 (測試用)
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

import yaml
from markdown_it import MarkdownIt

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
ARTICLES = DOCS / "articles"
SITEMAP = DOCS / "sitemap.xml"
SITE = "https://taigi.anatomind.com/"
ARTS_TITLE = "台語輸入法文章：開發筆記、比較、語料｜寫台文 Siá Tâi-bûn"

# 標籤照這个順序排; 新標籤愛先加佇遮 (打毋著的標籤會分出一个新分類)
TAGS = ["教學", "技術分享", "輸入法", "語料資料", "AI"]

_md = MarkdownIt("commonmark", {"html": True}).enable("table")


@dataclass(frozen=True)
class Article:
    slug: str
    title: str
    date: dt.date
    tags: tuple[str, ...]
    summary: str
    body_html: str
    order: int = 0  # 仝一工的文章, 數字大的排頭前

    @property
    def url(self) -> str:
        return f"{SITE}articles/{self.slug}/"


def esc(s: str) -> str:
    return html.escape(s, quote=True)


def parse(path: Path) -> Article:
    text = path.read_text(encoding="utf-8")
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    if not m:
        raise SystemExit(f"{path.relative_to(ROOT)}: 頭前愛有 --- front matter ---")
    meta = yaml.safe_load(m.group(1)) or {}
    missing = [k for k in ("title", "date", "tags", "summary") if not meta.get(k)]
    if missing:
        raise SystemExit(f"{path.relative_to(ROOT)}: front matter 欠 {', '.join(missing)}")
    unknown = [t for t in meta["tags"] if t not in TAGS]
    if unknown:
        raise SystemExit(f"{path.relative_to(ROOT)}: 無這个標籤 {unknown}（會使的：{TAGS}）")
    date = meta["date"] if isinstance(meta["date"], dt.date) else dt.date.fromisoformat(str(meta["date"]))
    return Article(
        slug=path.stem,
        title=str(meta["title"]),
        date=date,
        tags=tuple(meta["tags"]),
        summary=str(meta["summary"]).strip(),
        body_html=render_body(text[m.end() :]),
        order=int(meta.get("order", 0)),
    )


def render_body(markdown: str) -> str:
    return finish_html(_md.render(markdown))


def finish_html(out: str) -> str:
    # 闊表格佇手機愛會當橫拖
    out = out.replace("<table>", '<div class="tbl-wrap"><table>').replace("</table>", "</table></div>")
    # 圖攏延後載, 免佮內文搶頻寬; 單獨一張的圖連去原檔, 手機會當放大看
    out = re.sub(r"<img (?![^>]*loading=)", '<img loading="lazy" decoding="async" ', out)
    return re.sub(r'<p>(<img [^>]*?src="([^"]+)"[^>]*>)</p>', r'<p class="fig"><a href="\2">\1</a></p>', out)


def load_articles() -> list[Article]:
    arts = [parse(p) for p in sorted(ARTICLES.glob("*.md"))]
    return sorted(arts, key=lambda a: (a.date, a.order, a.slug), reverse=True)


# ---- 頁面共用部分 (頂懸導覽愛佮其他頁仝款: tests/test_site_pages.py) ----


def head(*, title: str, description: str, url: str, prefix: str, og_type: str, ld: dict, css: list[str]) -> str:
    links = "\n".join(f'    <link rel="stylesheet" href="{prefix}{c}" />' for c in css)
    return f"""<!doctype html>
<html lang="zh-Hant-TW">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>{esc(title)}</title>
    <meta name="description" content="{esc(description)}" />
    <meta name="robots" content="index,follow,max-image-preview:large" />
    <link rel="canonical" href="{url}" />
    <link rel="icon" type="image/png" sizes="32x32" href="{prefix}favicon.png" />
    <link rel="icon" type="image/png" sizes="128x128" href="{prefix}icon.png" />
    <link rel="apple-touch-icon" href="{prefix}assets/img/apple-touch-icon.png" />
    <meta property="og:type" content="{og_type}" />
    <meta property="og:locale" content="zh_TW" />
    <meta property="og:site_name" content="寫台文 Siá Tâi-bûn" />
    <meta property="og:title" content="{esc(title)}" />
    <meta property="og:description" content="{esc(description)}" />
    <meta property="og:url" content="{url}" />
    <meta property="og:image" content="{SITE}icon.png" />
    <meta name="twitter:card" content="summary" />
    <meta name="twitter:title" content="{esc(title)}" />
    <meta name="twitter:description" content="{esc(description)}" />
    <meta name="theme-color" content="#0b6f55" />
    <script type="application/ld+json">
{json.dumps(ld, ensure_ascii=False, indent=2)}
    </script>
    <link rel="preconnect" href="https://fonts.googleapis.com" />
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
    <link rel="stylesheet" media="print" onload="this.media='all'"
      href="https://fonts.googleapis.com/css2?family=Iansui&display=optional" />
    <noscript>
      <link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Iansui&display=optional" />
    </noscript>
{links}
    <script defer src="https://umami.anatomind.com/script.js" data-website-id="42feef16-dddc-4003-b155-19cba296c797"></script>
  </head>"""


def header(prefix: str, articles_href: str) -> str:
    p = prefix
    return f"""  <body>
    <a class="skip-link" href="#main">跳到主要內容</a>
    <header class="site-header" data-elevate>
      <div class="container header-grid">
        <a class="brand" href="{p}" aria-label="寫台文首頁"
          ><img src="{p}assets/img/brand-88.webp" alt="" width="44" height="44" /><span
            ><strong>寫台文</strong><small>Siá Tâi-bûn</small></span
          ></a
        ><button
          class="nav-toggle"
          type="button"
          aria-expanded="false"
          aria-controls="site-nav"
        >
          <span></span><span></span><span></span
          ><span class="sr-only">開啟選單</span>
        </button>
        <nav class="site-nav" id="site-nav" aria-label="主要導覽">
          <a href="{p}#features">特色</a><a href="{p}#typing-schemes">拼音</a
          ><a href="{p}#compare">比較</a><a href="{p}#install">安裝</a
          ><a href="{p}poj.html">白話字 POJ</a
          ><div class="nav-group"
            ><button class="nav-group-btn" type="button" aria-expanded="false" aria-controls="nav-tools">工具</button
            ><div class="nav-menu" id="nav-tools"
              ><a href="{p}try/">網頁試拍</a><a href="{p}convert/">漢羅轉換・台語發音</a><a href="{p}check/">寫作檢查</a><a href="{p}guide.html#/agent">AI agent 台文檢查</a><a href="{p}vocab/">詞彙查詢</a><a href="{p}grammar/">文法筆記</a></div
            ></div
          ><div class="nav-group"
            ><button class="nav-group-btn" type="button" aria-expanded="false" aria-controls="nav-study">檢定</button
            ><div class="nav-menu" id="nav-study"
              ><a href="{p}study/">檢定練習總覽</a><a href="{p}pronounce/">拼音發音教學</a><a href="{p}read/">讀文章（全文・羅馬字）</a><a href="{p}try/#practice">打字練習・模擬考</a><a href="{p}try/#listen">聽寫練習</a><a href="{p}study/iongji/">推薦用字選擇</a><a href="{p}study/hoa2tai/">華語→台語造句</a><a href="{p}study/sandhi/">變調練習</a><a href="{p}study/review/">弱點複習</a><a href="{p}study/worksheet/">學習單列印</a></div
            ></div
          ><a href="{articles_href}" aria-current="page">文章</a><a href="{p}manual/">使用說明</a
          ><a
            class="nav-cta"
            href="{RELEASES_LATEST}"
            >下載</a
          >
        </nav>
      </div>
    </header>"""


RELEASES_LATEST = "https://github.com/soanseng/rime-phah-taibun/releases/latest"
GITHUB = "https://github.com/soanseng/rime-phah-taibun"

# 全站頁尾連結 (逐頁仝一組, tests/test_site_pages.py 守): (文字, 站內相對網址)
FOOTER_LINKS = [
    ("首頁", ""),
    ("白話字 POJ", "poj.html"),
    ("文章", "articles/"),
    ("使用說明", "manual/"),
    ("快速上手", "manual/quickstart-card/"),
    ("網頁試拍", "try/"),
    ("轉換", "convert/"),
    ("詞彙", "vocab/"),
    ("文法", "grammar/"),
    ("寫作檢查", "check/"),
    ("檢定練習", "study/"),
    ("Sitemap", "sitemap.xml"),
]


def footer_nav(prefix: str) -> str:
    links = [f'<a href="{prefix}{href}">{text}</a>' for text, href in FOOTER_LINKS]
    links.append(f'<a href="{GITHUB}">GitHub</a>')
    body = "\n          ".join(links)
    return f'<nav aria-label="頁尾連結">\n          {body}\n        </nav>'


def footer(prefix: str, scripts: list[str]) -> str:
    p = prefix
    tags = "\n".join(f'    <script defer src="{p}{s}"></script>' for s in scripts)
    return f"""    <footer class="site-footer">
      <div class="container footer-grid">
        <p>寫台文 Siá Tâi-bûn · RIME 台語輸入法方案</p>
        {footer_nav(p)}
      </div>
    </footer>

    <script defer src="https://code.jquery.com/jquery-4.0.0.min.js"></script>
{tags}
  </body>
</html>
"""


SITE_JS = "assets/js/landing.js?v=4"
CSS = [
    "assets/css/base.css?v=3",
    "assets/css/layout.css?v=4",
    "assets/css/components.css?v=2",
    "articles/articles.css?v=2",
]
BREAD_HOME = {"@type": "ListItem", "position": 1, "name": "寫台文", "item": SITE}
BREAD_ARTS = {"@type": "ListItem", "position": 2, "name": "文章", "item": f"{SITE}articles/"}


def meta_line(a: Article, tag_href: str) -> str:
    tags = "".join(f'<a class="art-tag" href="{tag_href}?tag={esc(t)}">{esc(t)}</a>' for t in a.tags)
    return f'<p class="art-meta"><time datetime="{a.date.isoformat()}">{a.date.isoformat()}</time>{tags}</p>'


def render_index(arts: list[Article]) -> str:
    counts = {t: sum(t in a.tags for a in arts) for t in TAGS}
    filters = [f'<a class="art-filter" href="./" data-tag="" aria-current="true">全部（{len(arts)}）</a>']
    filters += [
        f'<a class="art-filter" href="?tag={esc(t)}" data-tag="{esc(t)}">{esc(t)}（{n}）</a>'
        for t, n in counts.items()
        if n
    ]
    items = "\n".join(
        f'          <li class="art-item" data-tags="{esc(" ".join(a.tags))}">'
        f"{meta_line(a, '')}"
        f'<h2><a href="{a.slug}/">{esc(a.title)}</a></h2>'
        f'<p class="art-summary">{esc(a.summary)}</p></li>'
        for a in arts
    )
    desc = "台語輸入法開發筆記：寫台文按怎做、佮其他台語輸入法比較、語料按怎整理、選字排序按怎調，kah AI 寫台文ê測試。"
    ld = {
        "@context": "https://schema.org",
        "@type": "CollectionPage",
        "@id": f"{SITE}articles/",
        "url": f"{SITE}articles/",
        "name": ARTS_TITLE,
        "inLanguage": "nan",
        "description": desc,
        "isPartOf": {"@id": f"{SITE}#website"},
        "breadcrumb": {"@type": "BreadcrumbList", "itemListElement": [BREAD_HOME, BREAD_ARTS]},
        "hasPart": [{"@type": "BlogPosting", "headline": a.title, "url": a.url} for a in arts],
    }
    page = head(
        title=ARTS_TITLE,
        description=desc,
        url=f"{SITE}articles/",
        prefix="../",
        og_type="website",
        ld=ld,
        css=CSS,
    )
    page += (
        "\n"
        + header("../", "./")
        + f"""
    <main id="main">
      <section class="art-hero">
        <div class="container art-narrow">
          <h1>文章</h1>
          <p class="lead">寫台文一路做落來ê心得：輸入法按怎組起來、語料按怎整理、演算法按怎調，koh有 AI 寫台文ê測試。</p>
        </div>
      </section>
      <section class="art-index">
        <div class="container art-narrow">
          <nav class="art-filters" aria-label="照標籤揀文章">
            {"".join(filters)}
          </nav>
          <ol class="art-list" reversed>
{items}
          </ol>
          <p class="art-empty" hidden>Tsit个標籤iáu無文章。</p>
        </div>
      </section>
    </main>
"""
    )
    return page + footer("../", [SITE_JS, "articles/articles.js?v=1"])


def render_article(a: Article, arts: list[Article]) -> str:
    others = [o for o in arts if o.slug != a.slug][:4]
    more = "".join(
        f'<li><a href="../{o.slug}/">{esc(o.title)}</a><span class="art-more-date">{o.date.isoformat()}</span></li>'
        for o in others
    )
    ld = {
        "@context": "https://schema.org",
        "@type": "BlogPosting",
        "@id": a.url,
        "url": a.url,
        "headline": a.title,
        "description": a.summary,
        "datePublished": a.date.isoformat(),
        "inLanguage": "nan",
        "keywords": list(a.tags),
        "author": {"@type": "Organization", "name": "寫台文 Siá Tâi-bûn", "url": SITE},
        "isPartOf": {"@id": f"{SITE}articles/"},
        "breadcrumb": {
            "@type": "BreadcrumbList",
            "itemListElement": [
                BREAD_HOME,
                BREAD_ARTS,
                {"@type": "ListItem", "position": 3, "name": a.title, "item": a.url},
            ],
        },
    }
    page = head(
        title=f"{a.title}｜寫台文 Siá Tâi-bûn",
        description=a.summary,
        url=a.url,
        prefix="../../",
        og_type="article",
        ld=ld,
        css=CSS,
    )
    page += (
        "\n"
        + header("../../", "../")
        + f"""
    <main id="main">
      <article class="art">
        <header class="art-head container art-narrow">
          <p class="art-crumb"><a href="../">文章</a></p>
          <h1>{esc(a.title)}</h1>
          {meta_line(a, "../")}
          <p class="lead">{esc(a.summary)}</p>
        </header>
        <div class="prose container art-narrow">
{a.body_html}
        </div>
      </article>
      <aside class="art-more container art-narrow" aria-labelledby="art-more-h">
        <h2 id="art-more-h">其他文章</h2>
        <ul>{more}</ul>
        <p><a href="../">所有文章</a></p>
      </aside>
    </main>
"""
    )
    return page + footer("../../", [SITE_JS])


def render_sitemap(xml: str, arts: list[Article]) -> str:
    newest = max(a.date for a in arts).isoformat()
    entries = [(f"{SITE}articles/", newest, "0.8")] + [(a.url, a.date.isoformat(), "0.7") for a in arts]
    block = "\n".join(
        f"  <url>\n    <loc>{u}</loc>\n    <lastmod>{d}</lastmod>\n"
        f"    <changefreq>monthly</changefreq>\n    <priority>{p}</priority>\n  </url>"
        for u, d, p in entries
    )
    pattern = re.compile(r"(  <!-- articles:begin -->\n).*?(  <!-- articles:end -->)", re.S)
    if not pattern.search(xml):
        raise SystemExit(f"{SITEMAP.relative_to(ROOT)}: 揣無 <!-- articles:begin/end --> 標記")
    return pattern.sub(lambda m: f"{m.group(1)}{block}\n{m.group(2)}", xml, count=1)


HOME = DOCS / "index.html"
HOME_COUNT = 3


def render_home(html_text: str, arts: list[Article]) -> str:
    """首頁「文章」區: 上新的幾篇 + 所有文章的連結."""
    items = "\n".join(
        f'            <li><a href="articles/{a.slug}/"><time datetime="{a.date.isoformat()}">{a.date.isoformat()}</time>'
        f'<span class="home-article-title">{esc(a.title)}</span>'
        f'<span class="home-article-summary">{esc(a.summary)}</span></a></li>'
        for a in arts[:HOME_COUNT]
    )
    block = (
        f'          <ol class="home-articles">\n{items}\n          </ol>\n'
        f'          <p class="home-articles-more"><a class="text-link" href="articles/">看所有文章（{len(arts)} 篇）</a></p>\n'
    )
    pattern = re.compile(r"(<!-- articles-home:begin -->\n).*?([ \t]*<!-- articles-home:end -->)", re.S)
    if not pattern.search(html_text):
        raise SystemExit(f"{HOME.relative_to(ROOT)}: 揣無 <!-- articles-home:begin/end --> 標記")
    return pattern.sub(lambda m: f"{m.group(1)}{block}{m.group(2)}", html_text, count=1)


def outputs() -> dict[Path, str]:
    arts = load_articles()
    out = {ARTICLES / "index.html": render_index(arts)}
    out[HOME] = render_home(HOME.read_text(encoding="utf-8"), arts)
    for a in arts:
        out[ARTICLES / a.slug / "index.html"] = render_article(a, arts)
    out[SITEMAP] = render_sitemap(SITEMAP.read_text(encoding="utf-8"), arts)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="只檢查網頁佮 Markdown 仝步, 無寫入")
    args = ap.parse_args()
    out = outputs()
    stale = [p for p, s in out.items() if not p.exists() or p.read_text(encoding="utf-8") != s]
    if args.check:
        for p in stale:
            print(f"{p.relative_to(ROOT)} 佮 docs/articles/*.md 無仝步: 跑 scripts/build_articles.py")
        return 1 if stale else 0
    for p in stale:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(out[p], encoding="utf-8")
    print(f"文章 {len(out) - 3} 篇；寫入 {len(stale)} 个檔案")
    return 0


if __name__ == "__main__":
    sys.exit(main())
