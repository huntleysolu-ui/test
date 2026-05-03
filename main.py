#!/usr/bin/env python3
"""
Pokemon Drop Bot
Monitors Pokémon Center, Walmart, Best Buy, and GameStop for keyword-matched
products and auto-purchases when a drop is detected.

Setup:
  1. cp .env.example .env  and fill in credentials + Discord webhook URL
  2. Edit config/config.yaml to set keywords, price caps, and enabled sites
  3. pip install -r requirements.txt && playwright install chromium
  4. python main.py
"""
import asyncio
import logging
import signal
import sys

from pokemonbot.checkout.bestbuy import BestBuyCheckout
from pokemonbot.checkout.gamestop import GameStopCheckout
from pokemonbot.checkout.pokemon_center import PokemonCenterCheckout
from pokemonbot.checkout.walmart import WalmartCheckout
from pokemonbot.config import load_config
from pokemonbot.models import SiteKey
from pokemonbot.monitors.bestbuy import BestBuyMonitor
from pokemonbot.monitors.gamestop import GameStopMonitor
from pokemonbot.monitors.pokemon_center import PokemonCenterMonitor
from pokemonbot.monitors.walmart import WalmartMonitor
from pokemonbot.notifier import Notifier
from pokemonbot.utils import ProxyPool, load_proxies

logger = logging.getLogger("pokemonbot")

_SITE_CLASSES = {
    SiteKey.POKEMON_CENTER: (PokemonCenterMonitor, PokemonCenterCheckout),
    SiteKey.WALMART:        (WalmartMonitor,        WalmartCheckout),
    SiteKey.BESTBUY:        (BestBuyMonitor,        BestBuyCheckout),
    SiteKey.GAMESTOP:       (GameStopMonitor,       GameStopCheckout),
}


async def main() -> None:
    config = load_config("config/config.yaml")

    notifier = Notifier(
        webhook_url=config.discord_webhook_url,
        discord_enabled=config.discord_enabled,
        rate_limit_seconds=config.discord_rate_limit_seconds,
        console_level=config.console_level,
    )

    proxies = (
        load_proxies(config.proxy_file)
        if config.proxy_enabled and config.proxy_file
        else []
    )
    proxy_pool = ProxyPool(proxies)

    if config.proxy_enabled and len(proxy_pool) == 0:
        logger.warning("Proxy rotation enabled but no proxies loaded — running without proxies")

    tasks: list[asyncio.Task] = []

    for site_key, (MonitorClass, CheckoutClass) in _SITE_CLASSES.items():
        if not config.sites[site_key].enabled:
            logger.info("Skipping disabled site: %s", site_key.value)
            continue

        checkout = CheckoutClass(config=config, notifier=notifier, proxy_pool=proxy_pool)
        monitor = MonitorClass(
            config=config,
            notifier=notifier,
            proxy_pool=proxy_pool,
            checkout_handler=checkout,
        )
        tasks.append(asyncio.create_task(monitor.run(), name=f"monitor-{site_key.value}"))

    if not tasks:
        logger.error("No sites enabled. Check config/config.yaml.")
        return

    logger.info("Bot running with %d site monitor(s). Press Ctrl+C to stop.", len(tasks))

    loop = asyncio.get_event_loop()
    stop_event = asyncio.Event()

    def _shutdown(sig_name: str) -> None:
        logger.info("Received %s — shutting down...", sig_name)
        for task in tasks:
            task.cancel()
        stop_event.set()

    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, _shutdown, sig.name)

    await asyncio.gather(*tasks, return_exceptions=True)
    logger.info("All monitors stopped.")


if __name__ == "__main__":
    asyncio.run(main())
