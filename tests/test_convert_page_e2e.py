"""轉換頁 (docs/convert/) Chromium e2e: 詞典載入中點方向鈕袂使落空。

標 e2e marker (日常 addopts 跳過), 愛 playwright:
`uv run --with playwright pytest tests/test_convert_page_e2e.py -v -m e2e`。
無 playwright 套件、無 Chromium 執行檔、jQuery CDN 連袂著就 skip。
"""

from __future__ import annotations

import http.server
import threading
import time
from pathlib import Path

import pytest

DOCS = Path(__file__).resolve().parents[1] / "docs"

# DOMContentLoaded 就點「羅→漢」、貼羅馬字、點轉換 (使用者頁面一開就操作)。
EARLY_CLICK = """
document.addEventListener('DOMContentLoaded', () => {
  const b = document.querySelector('button[data-dir="r2h"]');
  b.click();
  window.__activeAfterClick = document.querySelector('.seg-btn.is-active').dataset.dir;
  document.querySelector('#cv-in').value = 'Bóo-mí-lâng kā guá kóng.';
  document.querySelector('#cv-run').click();
});
"""


def _serve_docs() -> int:
    def handler(*args, **kwargs):
        return http.server.SimpleHTTPRequestHandler(*args, directory=str(DOCS), **kwargs)

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server.server_address[1]


# 記錄 #cv-tl 逐擺變化 (MutationObserver), 揣「中途出現的怪字」。
RECORD_OUTPUT = """
document.addEventListener('DOMContentLoaded', () => {
  window.__outs = [];
  const out = document.querySelector('#cv-tl');
  new MutationObserver(() => window.__outs.push(out.textContent.trim()))
    .observe(out, { childList: true, subtree: true, characterData: true });
});
"""
# 等著真正的漢字結果 (「語言模型載入中…」本身嘛是漢字, 愛排除)
HAS_HAN = (
    "() => { const t = document.querySelector('#cv-tl').textContent;"
    " return t !== '語言模型載入中…' && /[\\u3400-\\u9fff]/.test(t); }"
)


def _convert_page(p, routes: dict, init_scripts: list[str]):
    """開轉換頁 (指定 route 攔截、init script), 等詞典載入煞; 環境欠缺就 skip。"""
    try:
        browser = p.chromium.launch()
    except Exception as e:
        if "Executable doesn't exist" in str(e):
            pytest.skip(f"Chromium 執行檔無安裝: {e}")
        raise
    page = browser.new_page()
    for pattern, handler in routes.items():
        page.route(pattern, handler)
    for script in init_scripts:
        page.add_init_script(script)
    page.goto(f"http://127.0.0.1:{_serve_docs()}/convert/")
    page.wait_for_function(
        "() => !document.querySelector('#load-state') || "
        "/jQuery/.test(document.querySelector('#load-state').textContent)",
        timeout=60_000,
    )
    state = page.locator("#load-state")
    if state.count() and "jQuery" in state.text_content():
        browser.close()
        pytest.skip("jQuery CDN 連袂著")
    return browser, page


def _delayed(seconds: float):
    def handler(route):
        time.sleep(seconds)
        route.continue_()

    return handler


@pytest.mark.e2e
def test_direction_clicked_while_modules_load_is_kept() -> None:
    """網路較慢 (轉換模組 3 秒才到) 時, 頁面一開就點「羅→漢」: 鈕仔愛隨時切換,
    詞典載入了照羅→漢轉 (較早 click 落空 → 照漢→羅出, 羅馬字原樣倒轉來)。"""
    pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser, page = _convert_page(p, {"**/thak/js/ui/converter.js*": _delayed(3)}, [EARLY_CLICK])
        try:
            assert page.evaluate("window.__activeAfterClick") == "r2h"
            page.wait_for_function(HAS_HAN, timeout=30_000)
            assert page.locator("#panel-convert h2").text_content() == "羅馬字 → 漢字"
            assert "某乜人" in page.locator("#cv-tl").text_content()
        finally:
            browser.close()


@pytest.mark.e2e
def test_r2h_waits_for_language_model_instead_of_greedy_guess() -> None:
    """語言模型 (bigrams.json) 3 秒才到: 中途袂使先出貪婪反查的怪字
    (較早先出「某乜人 漖 我 狂.」才換做「某乜人 共 我 講.」)——漢字結果干焦一款。"""
    pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser, page = _convert_page(
            p, {"**/thak/data-public/bigrams.json*": _delayed(3)}, [RECORD_OUTPUT, EARLY_CLICK]
        )
        try:
            page.wait_for_function(HAS_HAN, timeout=30_000)
            page.wait_for_timeout(1000)
            outs = page.evaluate("window.__outs")
            assert "語言模型載入中…" in outs  # 載入中有提示, 毋是空白
            han_outputs = {o for o in outs if o != "語言模型載入中…" and any("\u3400" <= c <= "\u9fff" for c in o)}
            assert han_outputs == {"某乜人 共 我 講."}, han_outputs
        finally:
            browser.close()


@pytest.mark.e2e
def test_r2h_falls_back_to_greedy_when_language_model_fails() -> None:
    """語言模型載入失敗: 毋通永遠停佇「載入中」, 退回貪婪反查照常出漢字。"""
    pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser, page = _convert_page(
            p, {"**/thak/data-public/bigrams.json*": lambda route: route.abort()}, [EARLY_CLICK]
        )
        try:
            page.wait_for_function(HAS_HAN, timeout=30_000)
            assert "某乜人" in page.locator("#cv-tl").text_content()
        finally:
            browser.close()
