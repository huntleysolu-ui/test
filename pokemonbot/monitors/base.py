import asyncio
import logging
from abc import ABC, abstractmethod

from playwright.async_api import BrowserContext, async_playwright

from pokemonbot.browser import create_browser_context
from pokemonbot.models import BotConfig, Product, SiteKey
from pokemonbot.notifier import Notifier
from pokemonbot.utils import ProxyPool, human_delay, next_user_agent

logger = logging.getLogger("pokemonbot")


class BaseMonitor(ABC):
    site_key: SiteKey

    def __init__(
        self,
        config: BotConfig,
        notifier: Notifier,
        proxy_pool: ProxyPool,
        checkout_handler,
    ):
        self.config = config
        self.notifier = notifier
        self.proxy_pool = proxy_pool
        self.checkout_handler = checkout_handler
        self.site_cfg = config.sites[self.site_key]
        self._consecutive_errors = 0
        self._seen_urls: set[str] = set()

    async def run(self) -> None:
        logger.info("Starting monitor: %s", self.site_key.value)
        async with async_playwright() as pw:
            while True:
                try:
                    proxy = self.proxy_pool.next() if self.config.proxy_enabled else None
                    browser, context = await create_browser_context(
                        pw,
                        user_agent=next_user_agent(),
                        headless=self.config.headless,
                        slow_mo_ms=self.config.slow_mo_ms,
                        proxy=proxy,
                    )
                    try:
                        products = await self.search_for_products(context)
                        self._consecutive_errors = 0

                        for product in products:
                            if product.in_stock and product.url not in self._seen_urls:
                                if self._price_ok(product):
                                    self._seen_urls.add(product.url)
                                    await self.notifier.product_found(product)
                                    asyncio.create_task(
                                        self.checkout_handler.attempt(product),
                                        name=f"checkout-{self.site_key.value}",
                                    )
                    finally:
                        await context.close()
                        await browser.close()

                except asyncio.CancelledError:
                    logger.info("Monitor %s cancelled", self.site_key.value)
                    raise
                except Exception as exc:
                    self._consecutive_errors += 1
                    await self.notifier.monitor_error(self.site_key, str(exc))
                    if self._consecutive_errors >= self.config.max_consecutive_errors:
                        backoff = min(300, 30 * self._consecutive_errors)
                        logger.warning(
                            "%s: backing off %ss after %s consecutive errors",
                            self.site_key.value,
                            backoff,
                            self._consecutive_errors,
                        )
                        await asyncio.sleep(backoff)
                    else:
                        await asyncio.sleep(self.site_cfg.poll_interval_seconds)
                    continue

                interval = self.site_cfg.poll_interval_seconds
                await human_delay(interval * 0.9, interval * 1.1)

    @abstractmethod
    async def search_for_products(self, context: BrowserContext) -> list[Product]:
        ...

    def _price_ok(self, product: Product) -> bool:
        if product.price is None:
            return True
        return product.price <= self.site_cfg.max_price_usd
