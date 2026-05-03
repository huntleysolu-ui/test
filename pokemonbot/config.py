import os
from pathlib import Path

import yaml
from dotenv import load_dotenv

from pokemonbot.models import BotConfig, CheckoutCreds, SiteConfig, SiteKey


def load_config(config_path: str = "config/config.yaml") -> BotConfig:
    load_dotenv()

    with open(config_path) as f:
        raw = yaml.safe_load(f)

    sites: dict[SiteKey, SiteConfig] = {}
    for key, val in raw["sites"].items():
        site_key = SiteKey(key)
        sites[site_key] = SiteConfig(
            enabled=val["enabled"],
            base_url=val["base_url"],
            search_url=val["search_url"],
            poll_interval_seconds=val["poll_interval_seconds"],
            max_price_usd=val["max_price_usd"],
        )

    cred_env_map = {
        SiteKey.POKEMON_CENTER: ("POKEMON_CENTER_EMAIL", "POKEMON_CENTER_PASSWORD"),
        SiteKey.WALMART: ("WALMART_EMAIL", "WALMART_PASSWORD"),
        SiteKey.BESTBUY: ("BESTBUY_EMAIL", "BESTBUY_PASSWORD"),
        SiteKey.GAMESTOP: ("GAMESTOP_EMAIL", "GAMESTOP_PASSWORD"),
    }
    creds: dict[SiteKey, CheckoutCreds] = {}
    for site_key, (email_var, pass_var) in cred_env_map.items():
        email = os.getenv(email_var)
        password = os.getenv(pass_var)
        if email and password:
            creds[site_key] = CheckoutCreds(email=email, password=password)

    browser = raw.get("browser", {})
    behavior = raw.get("behavior", {})
    proxy = raw.get("proxy", {})
    notif = raw.get("notifications", {})

    return BotConfig(
        keywords=raw["keywords"],
        sites=sites,
        headless=browser.get("headless", True),
        slow_mo_ms=browser.get("slow_mo_ms", 0),
        default_timeout_ms=browser.get("default_timeout_ms", 30000),
        min_delay_seconds=behavior.get("min_delay_seconds", 1.5),
        max_delay_seconds=behavior.get("max_delay_seconds", 4.0),
        max_consecutive_errors=behavior.get("max_consecutive_errors", 5),
        proxy_enabled=proxy.get("enabled", False),
        proxy_file=proxy.get("file"),
        discord_enabled=notif.get("discord_enabled", True),
        discord_rate_limit_seconds=notif.get("discord_rate_limit_seconds", 5),
        console_level=notif.get("console_level", "INFO"),
        discord_webhook_url=os.getenv("DISCORD_WEBHOOK_URL"),
        creds=creds,
    )
