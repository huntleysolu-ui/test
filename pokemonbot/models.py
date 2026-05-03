from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class SiteKey(str, Enum):
    POKEMON_CENTER = "pokemon_center"
    WALMART = "walmart"
    BESTBUY = "bestbuy"
    GAMESTOP = "gamestop"


@dataclass
class Product:
    site: SiteKey
    name: str
    url: str
    price: Optional[float]
    in_stock: bool
    sku: Optional[str] = None
    image_url: Optional[str] = None


@dataclass
class CheckoutCreds:
    email: str
    password: str


@dataclass
class SiteConfig:
    enabled: bool
    base_url: str
    search_url: str
    poll_interval_seconds: int
    max_price_usd: float


@dataclass
class BotConfig:
    keywords: list[str]
    sites: dict[SiteKey, SiteConfig]
    headless: bool
    slow_mo_ms: int
    default_timeout_ms: int
    min_delay_seconds: float
    max_delay_seconds: float
    max_consecutive_errors: int
    proxy_enabled: bool
    proxy_file: Optional[str]
    discord_enabled: bool
    discord_rate_limit_seconds: float
    console_level: str
    discord_webhook_url: Optional[str] = None
    creds: dict[SiteKey, CheckoutCreds] = field(default_factory=dict)
