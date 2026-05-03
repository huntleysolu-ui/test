import logging
from typing import Optional

from playwright.async_api import BrowserContext, Page

from pokemonbot.checkout.base import BaseCheckout, CaptchaEncounteredError, CheckoutError
from pokemonbot.models import Product, SiteKey
from pokemonbot.utils import human_delay

logger = logging.getLogger("pokemonbot")


class WalmartCheckout(BaseCheckout):
    site_key = SiteKey.WALMART

    async def run_checkout(self, context: BrowserContext, product: Product) -> Optional[str]:
        page = await context.new_page()

        await page.goto(product.url, wait_until="domcontentloaded", timeout=self.config.default_timeout_ms)
        await human_delay(1.5, 3.0)

        if await page.locator("text=Robot or human?").count() > 0:
            raise CaptchaEncounteredError(page.url)

        atc_btn = page.locator("button:has-text('Add to cart')").first
        if not await atc_btn.count() or await atc_btn.is_disabled():
            raise CheckoutError("Add to Cart button unavailable — item may have sold out")
        await atc_btn.click()
        await human_delay(1.5, 2.5)

        # Dismiss overlay / navigate to cart
        go_to_cart = page.locator("a:has-text('Go to cart'), button:has-text('View cart')").first
        if await go_to_cart.count() > 0:
            await go_to_cart.click()
            await page.wait_for_load_state("domcontentloaded")
        else:
            await page.goto("https://www.walmart.com/cart", wait_until="domcontentloaded")
        await human_delay(1.0, 2.0)

        checkout_btn = page.locator("button:has-text('Continue to checkout')").first
        if not await checkout_btn.count():
            raise CheckoutError("Checkout button not found")
        await checkout_btn.click()
        await page.wait_for_load_state("domcontentloaded")
        await human_delay(2.0, 3.5)

        if "account/login" in page.url or await page.locator("input[name='email']").count() > 0:
            await self._login(page)
            await human_delay(2.0, 3.5)

        # Confirm pre-saved shipping address
        addr_btn = page.locator("button:has-text('Continue')").first
        if await addr_btn.count() > 0:
            await addr_btn.click()
            await human_delay(1.0, 2.0)

        # Confirm pre-saved payment method
        pay_btn = page.locator("button:has-text('Continue')").first
        if await pay_btn.count() > 0:
            await pay_btn.click()
            await human_delay(1.0, 2.0)

        place_order_btn = page.locator("button:has-text('Place order')").first
        if not await place_order_btn.count():
            raise CheckoutError("Place Order button not found")
        await place_order_btn.click()
        await page.wait_for_load_state("networkidle", timeout=30000)
        await human_delay(1.0, 2.0)

        # Extract order confirmation
        order_el = page.locator("[data-automation-id='order-number']").first
        if await order_el.count() > 0:
            return (await order_el.inner_text()).strip()
        if "order-confirmed" in page.url or "thank-you" in page.url:
            return "confirmed"

        raise CheckoutError("No order confirmation found after placing order")

    async def _login(self, page: Page) -> None:
        email_input = page.locator("input[name='email']").first
        await email_input.fill(self.creds.email)
        await human_delay(0.5, 1.0)
        pw_input = page.locator("input[name='password']").first
        await pw_input.fill(self.creds.password)
        await human_delay(0.5, 1.2)
        await page.locator("button[type='submit']:has-text('Sign in')").first.click()
        await page.wait_for_load_state("networkidle", timeout=20000)
