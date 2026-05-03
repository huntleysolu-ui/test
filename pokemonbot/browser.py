import random
from typing import Optional

from playwright.async_api import Browser, BrowserContext, Page, Playwright

# Injected before any page JS runs to mask automation fingerprints
STEALTH_INIT_SCRIPT = """
    Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
    Object.defineProperty(navigator, 'plugins', { get: () => [1, 2, 3, 4, 5] });
    Object.defineProperty(navigator, 'languages', { get: () => ['en-US', 'en'] });
    window.chrome = { runtime: {} };
    const _origQuery = window.navigator.permissions.query;
    window.navigator.permissions.query = (params) =>
        params.name === 'notifications'
            ? Promise.resolve({ state: Notification.permission })
            : _origQuery(params);
    Object.defineProperty(screen, 'width',  { get: () => 1920 });
    Object.defineProperty(screen, 'height', { get: () => 1080 });
"""

_VIEWPORTS = [
    {"width": 1920, "height": 1080},
    {"width": 1440, "height": 900},
    {"width": 1366, "height": 768},
]


async def create_browser_context(
    playwright: Playwright,
    user_agent: str,
    headless: bool,
    slow_mo_ms: int,
    proxy: Optional[str] = None,
    storage_state: Optional[str] = None,
) -> tuple[Browser, BrowserContext]:
    browser = await playwright.chromium.launch(
        headless=headless,
        slow_mo=slow_mo_ms,
        args=[
            "--disable-blink-features=AutomationControlled",
            "--no-sandbox",
            "--disable-dev-shm-usage",
            "--disable-infobars",
            "--disable-extensions",
        ],
    )

    context_kwargs: dict = {
        "user_agent": user_agent,
        "viewport": random.choice(_VIEWPORTS),
        "locale": "en-US",
        "timezone_id": "America/Los_Angeles",
        "java_script_enabled": True,
        "accept_downloads": False,
        "extra_http_headers": {
            "Accept-Language": "en-US,en;q=0.9",
            "Accept-Encoding": "gzip, deflate, br",
        },
    }

    if proxy:
        context_kwargs["proxy"] = {"server": proxy}

    if storage_state:
        context_kwargs["storage_state"] = storage_state

    context = await browser.new_context(**context_kwargs)
    await context.add_init_script(STEALTH_INIT_SCRIPT)
    return browser, context


async def new_page(context: BrowserContext, timeout_ms: int = 30000) -> Page:
    page = await context.new_page()
    page.set_default_timeout(timeout_ms)
    return page
