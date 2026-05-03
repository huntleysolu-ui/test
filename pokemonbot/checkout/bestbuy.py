import logging
from typing import Optional

from playwright.async_api import BrowserContext, Page

from pokemonbot.checkout.base import BaseCheckout, CaptchaEncounteredError, CheckoutError
from pokemonbot.models import Product, SiteKey
from pokemonbot.utils import human_delay

logger = logging.getLogger("pokemonbot")


class BestBuyCheckout(BaseCheckout):
    site_key = SiteKey.BESTBUY

    async def run_checkout(self, context: BrowserContext, product: Product) -> Optional[str]:
        page = await context.new_page()

        await page.goto(product.url, wait_until="domcontentloaded", timeout=self.config.default_timeout_ms)
        await human_delay(1.5, 3.0)

        if await page.locator("text=Access Denied").count() > 0:
            raise CaptchaEncounteredError(page.url)

        atc_btn = page.locator("button.add-to-cart-button").first
        if not await atc_btn.count() or await atc_btn.is_disabled():
            raise CheckoutError("Add to Cart unavailable — item may be sold out")
        await atc_btn.click()
        await human_delay(1.5, 2.5)

        # Dismiss cart modal if present, then navigate to cart
        cart_modal_btn = page.locator("button:has-text('Go to Cart'), a:has-text('Go to Cart')").first
        if await cart_modal_btn.count() > 0:
            await cart_modal_btn.click()
            await page.wait_for_load_state("domcontentloaded")
        else:
            await page.goto("https://www.bestbuy.com/cart", wait_until="domcontentloaded")
        await human_delay(1.0, 2.0)

        checkout_btn = page.locator("button:has-text('Checkout')").first
        if not await checkout_btn.count():
            raise CheckoutError("Checkout button not found")
        await checkout_btn.click()
        await page.wait_for_load_state("domcontentloaded")
        await human_delay(2.0, 3.5)

        if "signin" in page.url or await page.locator("input[name='frmSignIn.emailAddress']").count() > 0:
            await self._login(page)
            await human_delay(2.0, 3.5)

        # Continue as guest or with account — click through checkout steps
        for step_text in ["Continue", "Continue to Payment", "Place Your Order"]:
            step_btn = page.locator(f"button:has-text('{step_text}')").first
            if await step_btn.count() > 0 and not await step_btn.is_disabled():
                if step_text == "Place Your Order":
                    await step_btn.click()
                    await page.wait_for_load_state("networkidle", timeout=30000)
                    await human_delay(1.0, 2.0)
                    break
                await step_btn.click()
                await human_delay(1.5, 2.5)

        order_el = page.locator(".order-number, [data-track='Order Number']").first
        if await order_el.count() > 0:
            return (await order_el.inner_text()).strip()
        if "thank-you" in page.url or "order-confirmation" in page.url:
            return "confirmed"

        raise CheckoutError("No order confirmation found")

    async def _login(self, page: Page) -> None:
        email_input = page.locator("input[name='frmSignIn.emailAddress']").first
        await email_input.fill(self.creds.email)
        await human_delay(0.5, 1.0)
        pw_input = page.locator("input[name='frmSignIn.password']").first
        await pw_input.fill(self.creds.password)
        await human_delay(0.5, 1.2)
        await page.locator("button[type='submit']:has-text('Sign In')").first.click()
        await page.wait_for_load_state("networkidle", timeout=20000)
