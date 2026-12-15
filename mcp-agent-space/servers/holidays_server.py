"""Public holidays MCP server, using the offline `holidays` library (no API, no key).

One tool, public_holidays(start_date, end_date, state), lists India's public holidays in a
date range, so the agent can answer "which holidays fall during my Goa trip in March?"
together with the weather and docs-rag servers. National holidays are always included;
passing a state code (e.g. GA for Goa, MH for Maharashtra) adds that state's holidays.

Run: python servers/holidays_server.py   (stdio)
"""

from __future__ import annotations

from datetime import date

import holidays
from mcp.server.fastmcp import FastMCP

MAX_DAYS = 2 * 366
STATES = set(holidays.country_holidays("IN").subdivisions)

mcp = FastMCP("holidays")


def list_holidays(start_date: str, end_date: str, state: str = "") -> dict:
    try:
        start, end = date.fromisoformat(start_date), date.fromisoformat(end_date)
    except ValueError as exc:
        raise ValueError("Dates must look like 2026-03-10") from exc
    if end < start:
        start, end = end, start
    if (end - start).days > MAX_DAYS:
        raise ValueError("Ask for at most two years at a time")
    code = state.strip().upper()
    if code and code not in STATES:
        raise ValueError(f"Unknown state code {code!r}; use one of {', '.join(sorted(STATES))}")
    calendar = holidays.country_holidays("IN", subdiv=code or None, years=range(start.year, end.year + 1))
    found = [
        {"date": d.isoformat(), "weekday": d.strftime("%A"), "name": name}
        for d, name in sorted(calendar.items())
        if start <= d <= end
    ]
    return {
        "country": "India",
        "state": code or "national holidays only",
        "from": start.isoformat(),
        "to": end.isoformat(),
        "holidays": found,
        "note": "Gazetted public holidays; a company's own holiday list (e.g. the handbook's 12 days) may differ.",
    }


@mcp.tool()
def public_holidays(start_date: str, end_date: str, state: str = "") -> dict:
    """List India's public holidays between two dates (YYYY-MM-DD, at most two years apart).

    Optionally pass a state code to include that state's holidays, e.g. GA (Goa),
    MH (Maharashtra), KA (Karnataka), DL (Delhi), TN (Tamil Nadu).
    """
    return list_holidays(start_date, end_date, state)


if __name__ == "__main__":
    mcp.run()
