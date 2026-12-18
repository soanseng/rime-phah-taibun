# ruff: noqa: E501, RUF001, RUF002  -- 台文全形標點、UA 字串
"""網站版面 Chromium e2e (手機選單、橫拖、安裝指令切字、桌面兩欄、依平台開安裝頁籤)。

標 e2e marker (日常 addopts 跳過), 愛 playwright:
`uv run --with playwright pytest tests/test_site_layout_e2e.py -v -m e2e`。
無 playwright 套件抑是 Chromium 執行檔就 skip。站外資源 (字型、jQuery CDN) 攏擋掉, 免網路。
"""

from __future__ import annotations

import http.server
import threading
from pathlib import Path

import pytest

DOCS = Path(__file__).resolve().parents[1] / "docs"


@pytest.fixture(scope="module")
def base_url():
    def handler(*args, **kwargs):
        return http.server.SimpleHTTPRequestHandler(*args, directory=str(DOCS), **kwargs)

    handler.log_message = lambda *a, **k: None
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()


@pytest.fixture(scope="module")
def browser():
    pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception as e:
            if "Executable doesn't exist" in str(e):
                pytest.skip(f"Chromium 執行檔無安裝: {e}")
            raise
        yield b
        b.close()


def _open(browser, base_url: str, path: str, width: int, height: int = 800, **ctx):
    context = browser.new_context(viewport={"width": width, "height": height}, **ctx)
    context.route("**/*", lambda r: r.continue_() if r.request.url.startswith(base_url) else r.abort())
    page = context.new_page()
    page.goto(base_url + path, wait_until="domcontentloaded")
    return context, page


@pytest.mark.e2e
@pytest.mark.parametrize("width,height", [(375, 667), (768, 1024)])
def test_mobile_menu_reaches_every_link(browser, base_url, width, height) -> None:
    """手機／平板展開選單: 24 个連結比螢幕懸, 選單愛家己會捲, 上尾的「下載」愛揀會著。"""
    context, page = _open(browser, base_url, "/", width, height)
    try:
        page.click(".nav-toggle")
        nav = page.locator("#site-nav")
        box = nav.bounding_box()
        assert box["y"] + box["height"] <= height + 1, "選單比螢幕懸，上尾的連結袂使揀"
        page.evaluate("document.querySelector('#site-nav').scrollTop = 1e6")
        last = page.locator("#site-nav > a.nav-cta").bounding_box()
        assert last["y"] >= 0 and last["y"] + last["height"] <= height + 1
    finally:
        context.close()


@pytest.mark.e2e
@pytest.mark.parametrize("path", ["/", "/grammar/", "/vocab/", "/read/", "/articles/"])
def test_no_horizontal_overflow_on_phone(browser, base_url, path) -> None:
    context, page = _open(browser, base_url, path, 375)
    try:
        page.wait_for_timeout(300)
        assert page.evaluate("document.documentElement.scrollWidth") <= 376
    finally:
        context.close()


@pytest.mark.e2e
@pytest.mark.parametrize("width", [641, 768, 1000, 1100])
def test_install_commands_are_not_clipped(browser, base_url, width) -> None:
    """安裝指令尾 (| iex、| bash) 袂使予 .install-tabs 切掉。"""
    context, page = _open(browser, base_url, "/", width)
    try:
        for tab in ("windows", "macos", "android"):
            page.click(f'[role="tab"][data-tab="{tab}"]')
            clipped = page.evaluate(
                """(tab) => {
                  const panel = document.querySelector('#panel-' + tab);
                  const edge = panel.getBoundingClientRect().right;
                  return [...panel.querySelectorAll('code')]
                    .filter((c) => c.getBoundingClientRect().right > edge + 1)
                    .map((c) => c.textContent.slice(0, 40));
                }""",
                tab,
            )
            assert not clipped, (tab, clipped)
    finally:
        context.close()


@pytest.mark.e2e
@pytest.mark.parametrize("width", [1160, 1440])
def test_desktop_hero_is_two_columns(browser, base_url, width) -> None:
    """桌面首屏: 說明佇倒爿、示範影片佇正爿，影片免捲就看會著。"""
    context, page = _open(browser, base_url, "/", width, 900)
    try:
        copy = page.locator(".hero-copy").bounding_box()
        media = page.locator(".hero-media").bounding_box()
        assert media["x"] >= copy["x"] + copy["width"] - 1
        assert media["y"] < 900
    finally:
        context.close()


@pytest.mark.e2e
@pytest.mark.parametrize(
    "user_agent,tab,label",
    [
        ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36", "windows", "下載 Windows 安裝包"),
        ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 Safari/605.1.15", "macos", "看 macOS 安裝步驟"),
        ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36", "linux", "看 Linux 安裝步驟"),
        ("Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 Chrome/120 Mobile Safari/537.36", "android", "下載 Android APK"),
    ],
)
def test_install_tab_and_download_button_follow_the_visitors_platform(browser, base_url, user_agent, tab, label) -> None:
    context, page = _open(browser, base_url, "/", 1280, user_agent=user_agent)
    try:
        assert page.get_attribute(f'[role="tab"][data-tab="{tab}"]', "aria-selected") == "true"
        assert page.locator(f"#panel-{tab}").is_visible()
        button = page.locator("[data-download]")
        assert button.text_content().strip() == label
        href = button.get_attribute("href")
        if tab == "windows":
            assert href.endswith("/releases/latest/download/PhahTaiBunSetup.exe")
        elif tab == "android":
            assert href == "https://github.com/soanseng/rime-trime-taigi/releases/latest"
        else:
            assert href == "#install"
    finally:
        context.close()


@pytest.mark.e2e
def test_android_chip_opens_the_android_install_tab(browser, base_url) -> None:
    context, page = _open(browser, base_url, "/", 1280)
    try:
        page.click('a[data-install-tab="android"]')
        assert page.locator("#panel-android").is_visible()
        assert not page.locator("#panel-windows").is_visible()
    finally:
        context.close()
