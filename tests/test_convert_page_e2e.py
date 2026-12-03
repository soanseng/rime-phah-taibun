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


@pytest.mark.e2e
def test_direction_clicked_while_modules_load_is_kept() -> None:
    """網路較慢 (轉換模組 3 秒才到) 時, 頁面一開就點「羅→漢」: 鈕仔愛隨時切換,
    詞典載入了照羅→漢轉 (較早 click 落空 → 照漢→羅出, 羅馬字原樣倒轉來)。"""
    pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import sync_playwright

    port = _serve_docs()
    with sync_playwright() as p:
        try:
            browser = p.chromium.launch()
        except Exception as e:
            if "Executable doesn't exist" in str(e):
                pytest.skip(f"Chromium 執行檔無安裝: {e}")
            raise
        try:
            page = browser.new_page()

            def slow(route):
                time.sleep(3)
                route.continue_()

            page.route("**/thak/js/ui/converter.js*", slow)
            page.add_init_script(EARLY_CLICK)
            page.goto(f"http://127.0.0.1:{port}/convert/")
            page.wait_for_function(
                "() => !document.querySelector('#load-state') || "
                "/jQuery/.test(document.querySelector('#load-state').textContent)",
                timeout=60_000,
            )
            state = page.locator("#load-state")
            if state.count() and "jQuery" in state.text_content():
                pytest.skip("jQuery CDN 連袂著")
            assert page.evaluate("window.__activeAfterClick") == "r2h"
            page.wait_for_function(
                "() => /[\\u3400-\\u9fff]/.test(document.querySelector('#cv-tl').textContent)", timeout=30_000
            )
            assert page.locator("#panel-convert h2").text_content() == "羅馬字 → 漢字"
            assert "某乜人" in page.locator("#cv-tl").text_content()
        finally:
            browser.close()
