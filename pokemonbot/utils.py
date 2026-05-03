import asyncio
import itertools
import random
from pathlib import Path

USER_AGENTS: list[str] = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
]

_ua_cycle = itertools.cycle(USER_AGENTS)


def next_user_agent() -> str:
    return next(_ua_cycle)


def keyword_matches(product_name: str, keywords: list[str]) -> bool:
    name_lower = product_name.lower()
    return any(kw.lower() in name_lower for kw in keywords)


async def human_delay(min_s: float, max_s: float) -> None:
    await asyncio.sleep(random.uniform(min_s, max_s))


def load_proxies(proxy_file: str) -> list[str]:
    path = Path(proxy_file)
    if not path.exists():
        return []
    return [line.strip() for line in path.read_text().splitlines() if line.strip()]


class ProxyPool:
    def __init__(self, proxies: list[str]):
        self._pool = proxies
        self._cycle: itertools.cycle | None = itertools.cycle(proxies) if proxies else None

    def next(self) -> str | None:
        if self._cycle is None:
            return None
        return next(self._cycle)

    def __len__(self) -> int:
        return len(self._pool)
