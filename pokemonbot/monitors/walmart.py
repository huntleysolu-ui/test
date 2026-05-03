import json
import logging
import re
from typing import Optional

from playwright.async_api import BrowserContext

from pokemonbot.models import Product, SiteKey
from pokemonbot.monitors.base import BaseMonitor
from pokemonbot.utils import human_delay, keyword_matches

logger = logging.getLogger("pokemonbot")


class WalmartMonitor(BaseMonitor):
    site_key = SiteKey.WALMART

    async def search_for_products(self, context: BrowserContext) -> list[Product]:
        results: list[Product] = []
        for keyword in self.config.keywords:
            url = self.site_cfg.search_url.format(keyword=keyword.replace(" ", "+"))
            page = await context.new_page()
            try:
                await page.goto(url, wait_until="networkidle", timeout=self.config.default_timeout_ms)
                await human_delay(self.config.min_delay_seconds, self.config.max_delay_seconds)

                if await page.locator("text=Robot or human?").count() > 0:
                    await self.notifier.captcha_detected(self.site_key, page.url)
                    continue

                # Try fast JSON extraction from Next.js embedded data
                json_text: Optional[str] = await page.evaluate(
                    "() => document.getElementById('__NEXT_DATA__')?.textContent"
                )
                if json_text:
                    try:
                        data = json.loads(json_text)
                        items = (
                            data.get("props", {})
                            .get("pageProps", {})
                            .get("initialData", {})
                            .get("searchResult", {})
                            .get("itemStacks", [{}])[0]
                            .get("items", [])
                        )
                        for item in items:
                            name = item.get("name", "")
                            if not keyword_matches(name, self.config.keywords):
                                continue
                            price_val = (
                                item.get("priceInfo", {})
                                .get("currentPrice", {})
                                .get("price")
                            )
                            item_id = item.get("usItemId", "")
                            product_url = f"https://www.walmart.com/ip/{item_id}"
                            in_stock = item.get("availabilityStatus") == "IN_STOCK"
                            img = item.get("imageInfo", {}).get("thumbnailUrl")
                            results.append(Product(
                                site=self.site_key,
                                name=name,
                                url=product_url,
                                price=float(price_val) if price_val else None,
                                in_stock=in_stock,
                                sku=item_id,
                                image_url=img,
                            ))
                        continue
                    except (json.JSONDecodeError, IndexError, KeyError):
                        pass  # fall through to DOM scraping

                # DOM fallback
                cards = await page.locator("[data-item-id]").all()
                for card in cards:
                    name_el = card.locator("[data-automation-id='product-title']").first
                    name = (await name_el.inner_text()).strip() if await name_el.count() > 0 else ""
                    if not name or not keyword_matches(name, self.config.keywords):
                        continue

                    link_el = card.locator("a").first
                    href = await link_el.get_attribute("href") if await link_el.count() > 0 else ""
                    full_url = f"https://www.walmart.com{href}" if href.startswith("/") else href

                    price_el = card.locator("[itemprop='price']").first
                    price_text = await price_el.get_attribute("content") if await price_el.count() > 0 else ""
                    price = _parse_price(price_text)

                    atc_btn = card.locator("button:has-text('Add to cart')")
                    in_stock = await atc_btn.count() > 0 and await atc_btn.is_enabled()

                    results.append(Product(
                        site=self.site_key,
                        name=name,
                        url=full_url,
                        price=price,
                        in_stock=in_stock,
                    ))

            except Exception as exc:
                logger.error("Walmart search error for '%s': %s", keyword, exc)
            finally:
                await page.close()
        return results


def _parse_price(text: str) -> Optional[float]:
    m = re.search(r"[\d]+\.?\d*", text.replace(",", "").replace("$", ""))
    return float(m.group()) if m else None
