"""Checks on extracted fare observations. No network calls."""

from datetime import date
from decimal import Decimal, InvalidOperation
from functools import lru_cache
from urllib.parse import urlsplit, parse_qs

import airportsdata

from probe import month_after


@lru_cache(maxsize=1)
def egypt():
    return {iata for iata, row in airportsdata.load("IATA").items() if row["country"] == "EG"}


def destination_ok(city, airport):
    if city == "Egypt":
        return airport in egypt()
    return airport in {"Tokyo": {"NRT", "HND"}, "Zurich": {"ZRH"}}[city]


def date_ok(today: date, depart: date, returning: date):
    return (
        month_after(today, 1) <= depart <= month_after(today, 11)
        and 3 <= (returning - depart).days <= 10
    )


def flights_link(url):
    parsed = urlsplit(url)
    return (
        parsed.scheme == "https"
        and parsed.netloc == "www.google.com"
        and parsed.path.rstrip("/") in ("/travel/flights", "/travel/flights/search")
        and bool(parse_qs(parsed.query).get("tfs"))
    )


def compare(fare, typical):
    """Values must already be verified on the same trip and fare basis."""
    if not fare or not typical:
        return None
    try:
        p, b = Decimal(str(fare)), Decimal(str(typical))
    except InvalidOperation:
        return None
    if not (p.is_finite() and b.is_finite() and p > 0 and b > 0):
        return None
    saving = 100 * (b - p) / b
    if saving >= 75:
        label = "suspected mistake"
    elif saving >= 25:
        label = "watchlist"
    else:
        label = "below threshold"
    return {"saving_pct": str(saving.quantize(Decimal("0.01"))), "classification": label}
