"""Currency MCP server: converts amounts at the European Central Bank's reference rates.

Rates come from the free Frankfurter API (https://frankfurter.dev, no key), which
publishes the ECB rates once per working day. One tool, convert_currency, so the agent
can answer questions like "the London hotel limit is GBP 180 a night: how much is that
in rupees?" together with the docs-rag server.

Run: python servers/currency_server.py   (stdio)
"""

from __future__ import annotations

import re
import time

import httpx
from mcp.server.fastmcp import FastMCP

API_URLS = ("https://api.frankfurter.dev/v1/latest", "https://api.frankfurter.app/latest")
CACHE_SECONDS = 3600
CODE = re.compile(r"^[A-Z]{3}$")

mcp = FastMCP("currency")
_cache: dict[str, tuple[float, dict]] = {}


def _rates(base: str) -> dict:
    """{"date": "...", "rates": {"INR": 88.1, ...}} for one base currency, cached for an hour."""
    hit = _cache.get(base)
    if hit and time.time() - hit[0] < CACHE_SECONDS:
        return hit[1]
    last_error: Exception | None = None
    for url in API_URLS:
        try:
            response = httpx.get(url, params={"base": base}, timeout=10)
            if response.status_code == 404 or response.status_code == 422:
                raise ValueError(f"Unknown currency code: {base}")
            response.raise_for_status()
            data = response.json()
            _cache[base] = (time.time(), data)
            return data
        except ValueError:
            raise
        except Exception as exc:  # try the second address before giving up
            last_error = exc
    raise RuntimeError(f"Exchange-rate service unreachable: {last_error}")


def convert(amount: float, from_currency: str, to_currency: str, rates_for=_rates) -> dict:
    src, dst = from_currency.strip().upper(), to_currency.strip().upper()
    for code in (src, dst):
        if not CODE.match(code):
            raise ValueError(f"Use a 3-letter currency code like USD, GBP or INR, not {code!r}")
    if not 0 <= amount <= 1e12:
        raise ValueError("Amount must be between 0 and 1,000,000,000,000")
    if src == dst:
        return {"amount": amount, "from": src, "to": dst, "rate": 1.0, "converted": round(amount, 2),
                "rate_date": None, "source": "same currency"}
    data = rates_for(src)
    if dst not in data["rates"]:
        raise ValueError(f"No rate from {src} to {dst}")
    rate = float(data["rates"][dst])
    return {
        "amount": amount,
        "from": src,
        "to": dst,
        "rate": rate,
        "converted": round(amount * rate, 2),
        "rate_date": data.get("date"),
        "source": "European Central Bank reference rate (via Frankfurter)",
    }


@mcp.tool()
def convert_currency(amount: float, from_currency: str, to_currency: str) -> dict:
    """Convert an amount between currencies at the latest ECB reference rate.

    Use 3-letter codes such as INR, USD, GBP, EUR, SGD or AED. Returns the converted
    amount, the rate used and the date of that rate (rates update on working days).
    """
    return convert(amount, from_currency, to_currency)


if __name__ == "__main__":
    mcp.run()
