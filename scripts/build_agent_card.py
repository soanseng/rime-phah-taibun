"""AI agent 台文檢查一頁說明圖: packaging/agent/card.html => docs/agent-card.png.

用法: uv run --with playwright python scripts/build_agent_card.py
字型對 Google Fonts 載 Iansui, 愛有網路; 改 card.html 了後重跑.
"""

from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "packaging" / "agent" / "card.html"
OUT = ROOT / "docs" / "agent-card.png"


def main() -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1200, "height": 800}, device_scale_factor=1.5)
        page.goto(SRC.as_uri(), wait_until="networkidle")
        page.evaluate("document.fonts.ready")
        page.screenshot(path=str(OUT), full_page=True)
        browser.close()
    print(OUT)


if __name__ == "__main__":
    main()
