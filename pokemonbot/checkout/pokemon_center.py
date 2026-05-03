import asyncio
import logging
from typing import Optional

from playwright.async_api import BrowserContext, Page

from pokemonbot.checkout.base import BaseCheckout, CaptchaEncounteredError, CheckoutError
from pokemonbot.models import Product, SiteKey
from pokemonbot.utils import human_delay

logger = logging.getLogger("pokemonbot")

_QUEUE_POLL_INTERVAL = 5   # seconds between queue position checks
_QUEUE_MAX_WAIT = 600      # 10 minutes max wait in queue


class PokemonCenterCheckout(BaseCheckout):
    site_key = SiteKey.POKEMON_CENTER

    async def run_checkout(self, context: BrowserContext, product: Product) -> Optional[str]:
        page = await context.new_page()

        await page.goto(product.url, wait_until="domcontentloaded", timeout=self.config.default_timeout_ms)
        await human_delay(2.0, 3.5)

        # Wait out virtual queue if present
        await self._wait_for_queue(page)

        if await page.locator("iframe[src*='hcaptcha']").count() > 0:
            raise CaptchaEncounteredError(page.url)

        atc_btn = page.locator("button:has-text('Add to Cart')").first
        if not await atc_btn.count() or await atc_btn.is_disabled():
            raise CheckoutError("Add to Cart unavailable — item out of stock")
        await atc_btn.click()
        await human_delay(1.5, 2.5)

        # Navigate to cart
        await page.goto(f"{self.site_cfg.base_url}/en-us/cart", wait_until="domcontentloaded")
        await human_delay(1.0, 2.0)

        checkout_btn = page.locator("button:has-text('Checkout')").first
        if not await checkout_btn.count():
            raise CheckoutError("Checkout button not found in cart")
        await checkout_btn.click()
        await page.wait_for_load_state("domcontentloaded")
        await human_delay(2.0, 3.5)

        # Check for hCaptcha on checkout page
        if await page.locator("iframe[src*='hcaptcha']").count() > 0:
            raise CaptchaEncounteredError(page.url)

        if "login" in page.url or await page.locator("input[type='email']").count() > 0:
            await self._login(page)
            await human_delay(2.0, 3.5)

        # Confirm address
        addr_btn = page.locator("button:has-text('Continue to payment')").first
        if await addr_btn.count() > 0:
            await addr_btn.click()
            await human_delay(1.5, 2.5)

        # Confirm payment
        pay_btn = page.locator("button:has-text('Review Order')").first
        if await pay_btn.count() > 0:
            await pay_btn.click()
            await human_delay(1.5, 2.5)

        place_order_btn = page.locator("button:has-text('Place Order')").first
        if not await place_order_btn.count():
            raise CheckoutError("Place Order button not found")
        await place_order_btn.click()
        await page.wait_for_load_state("networkidle", timeout=30000)
        await human_delay(1.0, 2.0)

        order_el = page.locator("[data-testid='order-number'], text=/Order #/i").first
        if await order_el.count() > 0:
            return (await order_el.inner_text()).strip()
        if "confirmation" in page.url or "thank-you" in page.url:
            return "confirmed"

        raise CheckoutError("No order confirmation found")

    async def _wait_for_queue(self, page: Page) -> None:
        elapsed = 0
        while elapsed < _QUEUE_MAX_WAIT:
            # Queue is active when the queue iframe or "waiting room" text is present
            in_queue = (
                await page.locator("iframe[src*='queue']").count() > 0
                or await page.locator("text=You are in the waiting room").count() > 0
                or await page.locator("text=queue").count() > 0
            )
            if not in_queue:
                return
            logger.info("PokemonCenter: in virtual queue, waiting %ss...", _QUEUE_POLL_INTERVAL)
            await asyncio.sleep(_QUEUE_POLL_INTERVAL)
            elapsed += _QUEUE_POLL_INTERVAL
            try:
                await page.reload(wait_until="domcontentloaded", timeout=self.config.default_timeout_ms)
            except Exception:
                pass
        raise CheckoutError("Queue wait timed out after 10 minutes")

    async def _login(self, page: Page) -> None:
        email_input = page.locator("input[type='email']").first
        await email_input.fill(self.creds.email)
        await human_delay(0.5, 1.0)
        pw_input = page.locator("input[type='password']").first
        await pw_input.fill(self.creds.password)
        await human_delay(0.5, 1.2)
        await page.locator("button[type='submit']").first.click()
        await page.wait_for_load_state("networkidle", timeout=20000)
