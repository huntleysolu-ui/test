import logging
import re
from typing import Optional

from playwright.async_api import BrowserContext

from pokemonbot.models import Product, SiteKey
from pokemonbot.monitors.base import BaseMonitor
from pokemonbot.utils import human_delay, keyword_matches

logger = logging.getLogger("pokemonbot")


class GameStopMonitor(BaseMonitor):
    site_key = SiteKey.GAMESTOP

    async def search_for_products(self, context: BrowserContext) -> list[Product]:
        results: list[Product] = []
        for keyword in self.config.keywords:
            url = self.site_cfg.search_url.format(keyword=keyword.replace(" ", "+"))
            page = await context.new_page()
            try:
                await page.goto(url, wait_until="domcontentloaded", timeout=self.config.default_timeout_ms)
                await human_delay(self.config.min_delay_seconds, self.config.max_delay_seconds)

                # Scroll to trigger lazy-loaded product grid
                await page.evaluate("window.scrollTo(0, document.body.scrollHeight / 2)")
                await human_delay(0.8, 1.5)

                cards = await page.locator(".product-grid-item").all()
                for card in cards:
                    name_el = card.locator(".product-title")
                    name = (await name_el.inner_text()).strip() if await name_el.count() > 0 else ""
                    if not name or not keyword_matches(name, self.config.keywords):
                        continue

                    link_el = card.locator("a").first
                    href = await link_el.get_attribute("href") if await link_el.count() > 0 else ""
                    full_url = (
                        f"https://www.gamestop.com{href}"
                        if href and href.startswith("/")
                        else (href or url)
                    )

                    price_el = card.locator(".product-price")
                    price_text = await price_el.inner_text() if await price_el.count() > 0 else ""
                    price = _parse_price(price_text)

                    atc_btn = card.locator("button:has-text('Add to Cart')")
                    in_stock = await atc_btn.count() > 0 and await atc_btn.is_enabled()

                    results.append(Product(
                        site=self.site_key,
                        name=name,
                        url=full_url,
                        price=price,
                        in_stock=in_stock,
                    ))

            except Exception as exc:
                logger.error("GameStop search error for '%s': %s", keyword, exc)
            finally:
                await page.close()
        return results


def _parse_price(text: str) -> Optional[float]:
    m = re.search(r"[\d]+\.?\d*", text.replace(",", "").replace("$", ""))
    return float(m.group()) if m else None
