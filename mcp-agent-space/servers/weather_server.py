"""mcp-weather-server with a better place lookup.

The stock server sends the city name to Open-Meteo's geocoder and takes the first hit,
so "Goa" became Genoa (Italy) and "Manali" a Manali in Tamil Nadu. This launcher runs
the same server, but first resolves the place:

  - the model passes "place, state, country" (e.g. "Manali, Himachal Pradesh, India");
    hits whose state or country match the extra parts are preferred
  - a few regions people name like cities map to their main town (Goa -> Panjim)
  - among what's left, capitals and bigger places win

Every tool then reports the place it actually used ("Panjim, Goa, India"), so a wrong
match is visible in the answer and in the page's tool-call trace.
"""

from __future__ import annotations

import asyncio
import functools

import httpx

from mcp_weather_server import server
from mcp_weather_server.tools import tools_air_quality, tools_weather
from mcp_weather_server.tools.weather_service import WeatherService

GEO_URL = "https://geocoding-api.open-meteo.com/v1/search"

# Regions often asked about as if they were cities -> the town whose weather we report.
REGION_TOWNS = {
    "goa": "Panjim, Goa, India",
    "ladakh": "Leh, Ladakh, India",
    "kashmir": "Srinagar, Jammu and Kashmir, India",
    "sikkim": "Gangtok, Sikkim, India",
    "coorg": "Madikeri, Karnataka, India",
    "kodagu": "Madikeri, Karnataka, India",
}

# Capital > state/district capital > other towns.
FEATURE_RANK = {"PPLC": 0, "PPLA": 1, "PPLA2": 2, "PPLA3": 3, "PPLA4": 4}

_cache: dict[str, tuple[float, float, str]] = {}


def _norm(s: str | None) -> str:
    return (s or "").strip().lower()


def _label(hit: dict) -> str:
    parts = [hit.get("name"), hit.get("admin1"), hit.get("country")]
    out: list[str] = []
    for p in parts:
        if p and p not in out:
            out.append(p)
    return ", ".join(out)


def pick(hits: list[dict], hints: list[str]) -> dict:
    """The hit that best matches the hints (state/country words), then the biggest place."""

    def matches(hit: dict) -> int:
        fields = [_norm(hit.get(k)) for k in ("admin1", "admin2", "country", "country_code")]
        return sum(any(h == f or (len(h) > 2 and h in f) for f in fields if f) for h in hints)

    return min(
        hits,
        key=lambda h: (
            -matches(h),
            FEATURE_RANK.get(h.get("feature_code", ""), 9),
            -(h.get("population") or 0),
        ),
    )


async def resolve(place: str) -> tuple[float, float, str]:
    """(latitude, longitude, "Name, State, Country") for a place string."""
    key = _norm(place)
    if key in _cache:
        return _cache[key]
    parts = [p.strip() for p in place.split(",") if p.strip()]
    if not parts:
        raise ValueError("No place given")
    name, hints = parts[0], [_norm(p) for p in parts[1:]]
    alias = REGION_TOWNS.get(_norm(name))
    if alias:
        a_parts = [p.strip() for p in alias.split(",")]
        name, hints = a_parts[0], [_norm(p) for p in a_parts[1:]] + hints
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            r = await client.get(GEO_URL, params={"name": name, "count": 10, "language": "en"})
    except httpx.HTTPError as exc:
        raise ValueError(f"Network error while looking up {place}: {exc}") from exc
    if r.status_code != 200:
        raise ValueError(f"Geocoding API returned status {r.status_code}")
    hits = r.json().get("results") or []
    if not hits:
        raise ValueError(f"No place found for: {place}")
    hit = pick(hits, hints)
    result = (hit["latitude"], hit["longitude"], _label(hit))
    _cache[key] = result
    return result


async def _get_coordinates(self, city: str):
    lat, lon, _ = await resolve(city)
    return lat, lon


WeatherService.get_coordinates = _get_coordinates


def _with_resolved_city(run_tool):
    @functools.wraps(run_tool)
    async def wrapper(self, args: dict):
        if isinstance(args, dict) and args.get("city"):
            try:
                _, _, label = await resolve(str(args["city"]))
                args = {**args, "city": label}
            except ValueError:
                pass  # let the tool report its own error
        return await run_tool(self, args)

    return wrapper


for module in (tools_weather, tools_air_quality):
    for obj in vars(module).values():
        if isinstance(obj, type) and obj.__name__.endswith("ToolHandler") and "run_tool" in vars(obj):
            obj.run_tool = _with_resolved_city(obj.run_tool)


if __name__ == "__main__":
    asyncio.run(server.main())
