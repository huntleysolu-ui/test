import logging
import re
from typing import Optional

from playwright.async_api import BrowserContext

from pokemonbot.models import Product, SiteKey
from pokemonbot.monitors.base import BaseMonitor
from pokemonbot.utils import human_delay, keyword_matches

logger = logging.getLogger("pokemonbot")


class BestBuyMonitor(BaseMonitor):
    site_key = SiteKey.BESTBUY

    async def search_for_products(self, context: BrowserContext) -> list[Product]:
        results: list[Product] = []
        for keyword in self.config.keywords:
            url = self.site_cfg.search_url.format(keyword=keyword.replace(" ", "+"))
            page = await context.new_page()
            try:
                await page.goto(url, wait_until="domcontentloaded", timeout=self.config.default_timeout_ms)
                await human_delay(self.config.min_delay_seconds, self.config.max_delay_seconds)

                if await page.locator("text=Access Denied").count() > 0:
                    await self.notifier.monitor_error(self.site_key, "Best Buy blocked request")
                    continue

                cards = await page.locator(".sku-item").all()
                for card in cards:
                    name_el = card.locator(".sku-title a")
                    name = (await name_el.inner_text()).strip() if await name_el.count() > 0 else ""
                    if not name or not keyword_matches(name, self.config.keywords):
                        continue

                    href = await name_el.get_attribute("href") if await name_el.count() > 0 else ""
                    full_url = f"https://www.bestbuy.com{href}" if href else ""

                    sku = await card.get_attribute("data-sku-id") or ""

                    price_el = card.locator(".priceView-hero-price span").first
                    price_text = await price_el.inner_text() if await price_el.count() > 0 else ""
                    price = _parse_price(price_text)

                    atc_btn = card.locator("button.add-to-cart-button")
                    atc_text = (await atc_btn.inner_text()).strip() if await atc_btn.count() > 0 else ""
                    in_stock = (
                        await atc_btn.count() > 0
                        and not await atc_btn.is_disabled()
                        and atc_text == "Add to Cart"
                    )

                    results.append(Product(
                        site=self.site_key,
                        name=name,
                        url=full_url,
                        price=price,
                        in_stock=in_stock,
                        sku=sku,
                    ))

            except Exception as exc:
                logger.error("BestBuy search error for '%s': %s", keyword, exc)
            finally:
                await page.close()
        return results


def _parse_price(text: str) -> Optional[float]:
    m = re.search(r"[\d]+\.?\d*", text.replace(",", "").replace("$", ""))
    return float(m.group()) if m else None
