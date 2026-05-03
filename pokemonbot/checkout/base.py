import asyncio
import logging
from abc import ABC, abstractmethod
from typing import Optional

from playwright.async_api import BrowserContext, async_playwright

from pokemonbot.browser import create_browser_context
from pokemonbot.models import BotConfig, CheckoutCreds, Product, SiteKey
from pokemonbot.notifier import Notifier
from pokemonbot.utils import ProxyPool, next_user_agent

logger = logging.getLogger("pokemonbot")


class CheckoutError(Exception):
    pass


class CaptchaEncounteredError(Exception):
    pass


class BaseCheckout(ABC):
    site_key: SiteKey

    def __init__(self, config: BotConfig, notifier: Notifier, proxy_pool: ProxyPool):
        self.config = config
        self.notifier = notifier
        self.proxy_pool = proxy_pool
        self.site_cfg = config.sites[self.site_key]
        self.creds: Optional[CheckoutCreds] = config.creds.get(self.site_key)
        self._lock = asyncio.Semaphore(1)

    async def attempt(self, product: Product) -> None:
        async with self._lock:
            if not self.creds:
                logger.warning("No credentials for %s — skipping checkout", self.site_key.value)
                return

            logger.info("Starting checkout: %s @ %s", product.name, self.site_key.value)
            async with async_playwright() as pw:
                proxy = self.proxy_pool.next() if self.config.proxy_enabled else None
                browser, context = await create_browser_context(
                    pw,
                    user_agent=next_user_agent(),
                    headless=self.config.headless,
                    slow_mo_ms=max(self.config.slow_mo_ms, 50),
                    proxy=proxy,
                    storage_state=self._session_path(),
                )
                try:
                    order_id = await self.run_checkout(context, product)
                    if order_id:
                        await self.notifier.checkout_success(product, order_id)
                    else:
                        await self.notifier.checkout_failed(product, "No order confirmation received")
                except CaptchaEncounteredError as exc:
                    await self.notifier.captcha_detected(self.site_key, str(exc))
                except CheckoutError as exc:
                    await self.notifier.checkout_failed(product, str(exc))
                except Exception as exc:
                    await self.notifier.checkout_failed(product, f"Unexpected: {exc}")
                    logger.exception("Checkout exception for %s", product.name)
                finally:
                    # Persist session state to skip login next run
                    try:
                        await context.storage_state(path=self._session_path())
                    except Exception:
                        pass
                    await context.close()
                    await browser.close()

    @abstractmethod
    async def run_checkout(self, context: BrowserContext, product: Product) -> Optional[str]:
        ...

    def _session_path(self) -> str:
        return f"sessions/{self.site_key.value}.json"
