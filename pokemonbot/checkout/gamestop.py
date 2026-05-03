import logging
from typing import Optional

from playwright.async_api import BrowserContext, Page

from pokemonbot.checkout.base import BaseCheckout, CaptchaEncounteredError, CheckoutError
from pokemonbot.models import Product, SiteKey
from pokemonbot.utils import human_delay

logger = logging.getLogger("pokemonbot")


class GameStopCheckout(BaseCheckout):
    site_key = SiteKey.GAMESTOP

    async def run_checkout(self, context: BrowserContext, product: Product) -> Optional[str]:
        page = await context.new_page()

        await page.goto(product.url, wait_until="domcontentloaded", timeout=self.config.default_timeout_ms)
        await human_delay(1.5, 3.0)

        atc_btn = page.locator("button:has-text('Add to Cart')").first
        if not await atc_btn.count() or await atc_btn.is_disabled():
            raise CheckoutError("Add to Cart unavailable — item may be sold out")
        await atc_btn.click()
        await human_delay(1.5, 2.5)

        # Navigate to cart
        cart_btn = page.locator("a:has-text('View Cart'), button:has-text('View Cart')").first
        if await cart_btn.count() > 0:
            await cart_btn.click()
            await page.wait_for_load_state("domcontentloaded")
        else:
            await page.goto("https://www.gamestop.com/cart", wait_until="domcontentloaded")
        await human_delay(1.0, 2.0)

        checkout_btn = page.locator("button:has-text('Checkout')").first
        if not await checkout_btn.count():
            raise CheckoutError("Checkout button not found")
        await checkout_btn.click()
        await page.wait_for_load_state("domcontentloaded")
        await human_delay(2.0, 3.5)

        if "login" in page.url or await page.locator("input[name='loginEmail']").count() > 0:
            await self._login(page)
            await human_delay(2.0, 3.5)

        # Note: GameStop may require 2FA SMS — bot logs and alerts if it detects the prompt
        if await page.locator("text=Enter the code").count() > 0 or await page.locator("input[name='otpCode']").count() > 0:
            raise CaptchaEncounteredError(f"2FA required at {page.url} — manual intervention needed")

        # Step through checkout
        for step_text in ["Continue to Payment", "Review & Place Order", "Place Order"]:
            step_btn = page.locator(f"button:has-text('{step_text}')").first
            if await step_btn.count() > 0 and not await step_btn.is_disabled():
                if "Place Order" in step_text:
                    await step_btn.click()
                    await page.wait_for_load_state("networkidle", timeout=30000)
                    await human_delay(1.0, 2.0)
                    break
                await step_btn.click()
                await human_delay(1.5, 2.5)

        order_el = page.locator(".order-confirmation-number, [class*='orderNumber']").first
        if await order_el.count() > 0:
            return (await order_el.inner_text()).strip()
        if "confirmation" in page.url or "order-placed" in page.url:
            return "confirmed"

        raise CheckoutError("No order confirmation found")

    async def _login(self, page: Page) -> None:
        email_input = page.locator("input[name='loginEmail']").first
        await email_input.fill(self.creds.email)
        await human_delay(0.5, 1.0)
        pw_input = page.locator("input[name='loginPassword']").first
        await pw_input.fill(self.creds.password)
        await human_delay(0.5, 1.2)
        await page.locator("button[type='submit']:has-text('Sign In')").first.click()
        await page.wait_for_load_state("networkidle", timeout=20000)
