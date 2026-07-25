"""Manual desktop/mobile and SEO browser verification."""

from pathlib import Path
import os

from playwright.sync_api import sync_playwright


desktop_output = Path("/tmp/tradingagents-jp-desktop.png")
base_url = os.getenv("TAJP_TEST_BASE_URL", "http://127.0.0.1:18337").rstrip("/")
errors: list[str] = []

with sync_playwright() as playwright:
    browser = playwright.chromium.launch(headless=True)
    page = browser.new_page(viewport={"width": 1440, "height": 1000})
    page.route(
        "**/googletagmanager.com/**",
        lambda route: route.fulfill(content_type="application/javascript", body=""),
    )
    page.route(
        "**/simpletrack.php**",
        lambda route: route.fulfill(content_type="application/javascript", body=""),
    )
    page.on(
        "console",
        lambda message: errors.append(message.text)
        if message.type == "error"
        else None,
    )
    page.goto(f"{base_url}/")
    page.wait_for_load_state("networkidle")
    assert page.title() == "TradingAgents-JP | 日本株AI投資委員会"
    assert page.locator('meta[property="og:image"]').get_attribute("content").endswith(
        "/assets/tradingagents-jp-ogp.png"
    )
    assert (
        page.locator('link[rel="canonical"]').get_attribute("href")
        == "https://tajp.exbridge.jp/"
    )
    assert page.get_by_text("Stock Brain × Gemma 4").is_visible()
    assert page.locator(".brain-chip img").get_attribute("src") == "/assets/ksbrain-icon.png"
    assert page.locator("#engineBadge").text_content() == "ksbrain接続"
    page.screenshot(path=str(desktop_output), full_page=True)

    mobile = browser.new_page(viewport={"width": 390, "height": 844})
    mobile.route(
        "**/googletagmanager.com/**",
        lambda route: route.fulfill(content_type="application/javascript", body=""),
    )
    mobile.route(
        "**/simpletrack.php**",
        lambda route: route.fulfill(content_type="application/javascript", body=""),
    )
    mobile.goto(f"{base_url}/")
    mobile.wait_for_load_state("networkidle")
    assert mobile.locator("body").evaluate("(el) => el.scrollWidth <= window.innerWidth")
    browser.close()

assert not errors, errors
print(desktop_output)
