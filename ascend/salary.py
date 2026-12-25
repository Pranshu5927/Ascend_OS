"""Salary research helpers: web search, amount parsing, conversion to annual figures, statistics.

Numbers are computed by code from data points whose quotes were found in the search results,
so a model cannot invent a salary.
"""

import re
import statistics
import unicodedata
from dataclasses import dataclass

import httpx

TAVILY_URL = "https://api.tavily.com/search"

# Approximate exchange rates, units per 1 USD, set 2026-12-25. Good enough to compare ranges;
# not for anything that needs exact money.
FX_PER_USD = {"USD": 1.0, "SGD": 1.30, "INR": 88.0, "EUR": 0.88, "GBP": 0.76, "AUD": 1.52, "CAD": 1.38,
              "HKD": 7.8, "AED": 3.67, "JPY": 150.0, "CHF": 0.82, "MYR": 4.3, "IDR": 16000.0, "CNY": 7.2}
FX_DATE = "2026-12-25"

COUNTRY_CURRENCY = {"singapore": "SGD", "india": "INR", "united states": "USD", "usa": "USD", "us": "USD",
                    "united kingdom": "GBP", "uk": "GBP", "australia": "AUD", "canada": "CAD", "hong kong": "HKD",
                    "united arab emirates": "AED", "uae": "AED", "japan": "JPY", "switzerland": "CHF",
                    "malaysia": "MYR", "indonesia": "IDR", "china": "CNY", "germany": "EUR", "france": "EUR",
                    "netherlands": "EUR", "ireland": "EUR", "spain": "EUR"}

PER_YEAR = {"year": 1, "month": 12, "week": 52, "day": 260, "hour": 2080}

_MULTIPLIERS = {"k": 1e3, "thousand": 1e3, "lakh": 1e5, "lakhs": 1e5, "lac": 1e5, "lacs": 1e5, "l": 1e5,
                "lpa": 1e5, "cr": 1e7, "crore": 1e7, "crores": 1e7, "m": 1e6, "mn": 1e6, "million": 1e6}
_AMOUNT = re.compile(r"(\d+(?:[.,]\d+)*)\s*(k|thousand|lakhs?|lacs?|lpa|l|crores?|cr|million|mn|m)?(?![a-z])", re.I)


class SearchError(Exception):
    pass


@dataclass
class Source:
    url: str
    title: str
    text: str


def tavily_search(query: str, api_key: str, max_results: int = 5) -> list[Source]:
    try:
        r = httpx.post(TAVILY_URL, timeout=30, headers={"Authorization": f"Bearer {api_key}"},
                       json={"query": query, "search_depth": "advanced", "max_results": max_results})
    except httpx.HTTPError as e:
        raise SearchError(f"Search request failed: {type(e).__name__}") from e
    if r.status_code in (401, 403):
        raise SearchError("The Tavily key was rejected. Check TAVILY_API_KEY in .env.")
    if r.status_code != 200:
        raise SearchError(f"Search failed with HTTP {r.status_code}.")
    return [Source(x.get("url", ""), x.get("title", ""), x.get("content", "") or "") for x in r.json().get("results", [])]


def norm(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).lower().replace("\u2013", "-").replace("\u2014", "-")
    return re.sub(r"\s+", " ", text).strip()


def amounts(text: str) -> list[float]:
    """Every amount written in a text: '$120k' -> 120000, 'S$5,000' -> 5000, '12 LPA' -> 1200000."""
    out = []
    for number, suffix in _AMOUNT.findall(text):
        try:
            value = float(number.replace(",", ""))
        except ValueError:
            continue
        out.append(value * _MULTIPLIERS.get((suffix or "").lower(), 1))
    return out


def appears(amount: float, quote: str) -> bool:
    return any(abs(a - amount) <= max(1.0, amount * 0.01) for a in amounts(quote))


def currency_for(country: str | None, posted: str | None = None) -> str | None:
    if posted:
        m = re.search(r"\b(" + "|".join(FX_PER_USD) + r")\b", posted.upper())
        if m:
            return m.group(1)
        if "S$" in posted:
            return "SGD"
        if "₹" in posted:
            return "INR"
    return COUNTRY_CURRENCY.get((country or "").strip().lower())


def convert(amount: float, currency: str, target: str) -> float | None:
    if currency not in FX_PER_USD or target not in FX_PER_USD:
        return None
    return amount / FX_PER_USD[currency] * FX_PER_USD[target]


def annual(amount: float, period: str) -> float:
    return amount * PER_YEAR[period]


@dataclass
class Stats:
    n: int
    min: float | None
    max: float | None
    mean: float | None
    median: float | None
    confidence: str


def summarise(values: list[float]) -> Stats:
    """Range from any number of points; mean and median only from 3 points up."""
    n = len(values)
    confidence = "high" if n >= 5 else "medium" if n >= 3 else "low"
    if not values:
        return Stats(0, None, None, None, None, "low")
    mean = round(statistics.fmean(values)) if n >= 3 else None
    median = round(statistics.median(values)) if n >= 3 else None
    return Stats(n, round(min(values)), round(max(values)), mean, median, confidence)
