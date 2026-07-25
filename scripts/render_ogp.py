"""Render the deterministic 1200x630 OGP source with Chromium."""

from pathlib import Path

from playwright.sync_api import sync_playwright


root = Path(__file__).resolve().parents[1]
source = root / "design" / "ogp.html"
output = root / "src" / "tradingagents_jp" / "static" / "tradingagents-jp-ogp.png"

with sync_playwright() as playwright:
    browser = playwright.chromium.launch(headless=True)
    page = browser.new_page(viewport={"width": 1200, "height": 630})
    page.goto(source.as_uri())
    page.wait_for_load_state("networkidle")
    page.screenshot(path=str(output))
    browser.close()

print(output)
