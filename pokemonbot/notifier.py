import logging
import time
from typing import Optional

import httpx

from pokemonbot.models import Product, SiteKey

logger = logging.getLogger("pokemonbot")

_SITE_COLORS = {
    SiteKey.POKEMON_CENTER: 0xF5C518,
    SiteKey.WALMART: 0x007DC6,
    SiteKey.BESTBUY: 0xFFE000,
    SiteKey.GAMESTOP: 0xD62828,
}

_POKE_BALL_URL = "https://raw.githubusercontent.com/PokeAPI/sprites/master/sprites/items/poke-ball.png"


class Notifier:
    def __init__(
        self,
        webhook_url: Optional[str],
        discord_enabled: bool,
        rate_limit_seconds: float,
        console_level: str,
    ):
        self._webhook_url = webhook_url
        self._discord_enabled = discord_enabled
        self._rate_limit_seconds = rate_limit_seconds
        self._last_sent: dict[str, float] = {}

        logging.basicConfig(
            level=getattr(logging, console_level.upper(), logging.INFO),
            format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )

    async def product_found(self, product: Product) -> None:
        logger.info(
            "[IN STOCK] %s | %s | $%.2f | %s",
            product.site.value.upper(),
            product.name,
            product.price or 0,
            product.url,
        )
        await self._send_discord(product, event="IN STOCK")

    async def checkout_success(self, product: Product, order_id: Optional[str]) -> None:
        logger.info(
            "[PURCHASED] %s | %s | Order: %s",
            product.site.value.upper(),
            product.name,
            order_id,
        )
        await self._send_discord(product, event="PURCHASED", order_id=order_id)

    async def checkout_failed(self, product: Product, reason: str) -> None:
        logger.warning(
            "[CHECKOUT FAILED] %s | %s | %s",
            product.site.value.upper(),
            product.name,
            reason,
        )
        await self._send_discord(product, event="CHECKOUT FAILED", extra=reason)

    async def captcha_detected(self, site: SiteKey, url: str) -> None:
        logger.warning("[CAPTCHA] %s | Manual solve needed: %s", site.value.upper(), url)
        await self._post_webhook({
            "username": "PokéBot",
            "avatar_url": _POKE_BALL_URL,
            "embeds": [{
                "title": "CAPTCHA Detected — Manual Intervention Required",
                "description": f"**Site:** {site.value}\n**URL:** {url}",
                "color": 0xFF6B00,
            }],
        })

    async def monitor_error(self, site: SiteKey, error: str) -> None:
        logger.error("[ERROR] %s | %s", site.value.upper(), error)

    async def _send_discord(
        self,
        product: Product,
        event: str,
        order_id: Optional[str] = None,
        extra: Optional[str] = None,
    ) -> None:
        if not self._discord_enabled or not self._webhook_url:
            return

        now = time.monotonic()
        if now - self._last_sent.get(product.url, 0.0) < self._rate_limit_seconds:
            return
        self._last_sent[product.url] = now

        fields = [
            {"name": "Site", "value": product.site.value, "inline": True},
            {"name": "Price", "value": f"${product.price:.2f}" if product.price else "N/A", "inline": True},
        ]
        if order_id:
            fields.append({"name": "Order ID", "value": order_id, "inline": False})
        if extra:
            fields.append({"name": "Details", "value": extra[:1024], "inline": False})

        embed: dict = {
            "title": f"{event}: {product.name}",
            "url": product.url,
            "color": _SITE_COLORS.get(product.site, 0x7289DA),
            "fields": fields,
            "footer": {"text": "PokéBot Monitor"},
        }
        if product.image_url:
            embed["thumbnail"] = {"url": product.image_url}

        await self._post_webhook({
            "username": "PokéBot",
            "avatar_url": _POKE_BALL_URL,
            "embeds": [embed],
        })

    async def _post_webhook(self, payload: dict) -> None:
        if not self._webhook_url:
            return
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(self._webhook_url, json=payload)
                if resp.status_code == 429:
                    retry_after = resp.json().get("retry_after", 5)
                    logger.warning("Discord rate limited, retry_after=%ss", retry_after)
                elif resp.status_code not in (200, 204):
                    logger.warning("Discord webhook HTTP %s", resp.status_code)
        except Exception as exc:
            logger.error("Discord webhook error: %s", exc)
