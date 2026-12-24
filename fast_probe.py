"""Local fast-flights comparison. Read the six-hour cache unless --live is given."""

import argparse
import json
import os
import re
import time
from datetime import date, datetime, timedelta
from importlib.metadata import version

import primp
from fast_flights import FlightQuery, FlightsNotFound, Passengers, create_query, fetch_flights_html
from fast_flights.parser import parse
from selectolax.lexbor import LexborHTMLParser

from checks import date_ok, destination_ok
from probe import BLOCK, CACHE, ROOT, TTL, ZONES, month_after, store, wait_between

AIRPORTS = {"Tokyo": ("HND", "NRT"), "Zurich": ("ZRH",), "Egypt": ("CAI",)}
VERSION = version("fast-flights")


def build_query(airport, start, end):
    return create_query(
        flights=[
            FlightQuery(start.isoformat(), "JFK", airport),
            FlightQuery(end.isoformat(), airport, "JFK"),
        ],
        passengers=Passengers(adults=1),
        seat="economy",
        trip="round-trip",
        max_stops=1,
        language="en",
        currency="USD",
    )


def observation(offer, airport, start, end):
    """Require exact dates and airport continuity. Never join two independent prices."""
    if type(offer.price) is not int or offer.price <= 0 or not offer.flights:
        return None
    segments = [
        (f.from_airport.code, f.to_airport.code, date(*f.departure.date)) for f in offer.flights
    ]
    if segments[0][0] != "JFK" or segments[0][2] != start:
        return None
    if any(a[1] != b[0] or a[2] > b[2] for a, b in zip(segments, segments[1:])):
        return None
    split = next((i + 1 for i, part in enumerate(segments) if part[1] == airport), None)
    if split not in (1, 2) or segments[split - 1][2] >= end:
        return None
    back = segments[split:]
    if back and (len(back) > 2 or back[0][2] != end or back[-1][1] != "JFK"):
        return None
    return {
        "price": offer.price,
        "airlines": offer.airlines,
        "return_seen": bool(back),
        "segments": [[origin, dest, day.isoformat()] for origin, dest, day in segments],
    }


def analyze(html, airport, start, end):
    """Inspect the very same response the package parses. No retry or second lookup."""
    tree = LexborHTMLParser(html)
    title_node = tree.css_first("title")
    title = title_node.text().strip()[:160] if title_node else ""
    script = tree.css_first(r"script.ds\:1")
    payload = script.text() if script else ""
    for node in tree.css("script,style,noscript"):
        node.decompose()
    body = " ".join(tree.body.text(separator=" ", strip=True).split()) if tree.body else ""
    result = {
        "title": title,
        "response_chars": len(html),
        "payload_chars": len(payload),
        "offers": [],
        "typical_price": None,
    }
    if BLOCK.search(title + " " + body[:1200]) or re.search(
        r"^(?:403|429|verifying)\b|too many requests|before you continue|captcha", title, re.I
    ):
        return dict(result, status="access_challenge")
    if "something went wrong" in body.lower() or "errorHasStatus: true" in payload:
        return dict(result, status="provider_error")
    if not payload:
        return dict(result, status="missing_payload")
    try:
        # fast_flights.get_flights uses fetch_flights_html then parse. Keeping these
        # steps separate lets us diagnose empty or error pages without refetching.
        offers = parse(html)
    except (FlightsNotFound, AttributeError, TypeError, ValueError, IndexError, KeyError) as exc:
        status = "provider_error" if isinstance(exc, FlightsNotFound) else "parse_error"
        return dict(result, status=status, parser_exception=type(exc).__name__)
    result["rows"] = len(offers)
    for item in offers:
        try:
            row = observation(item, airport, start, end)
        except (TypeError, ValueError, AttributeError, IndexError):
            continue
        if row:
            result["offers"].append(row)
    result["offers"].sort(key=lambda item: item["price"])
    if not result["offers"]:
        result["status"] = "trip_mismatch" if offers else "no_rows"
    elif any(row["return_seen"] for row in result["offers"]):
        result["status"] = "both_directions_seen"
    else:
        result["status"] = "outbound_only"
    return result


def lookup(airport, start, end):
    query = build_query(airport, start, end)
    try:
        html = fetch_flights_html(query)
    except (primp.PrimpError, OSError, TimeoutError) as exc:
        return {
            "status": "transport_error",
            "exception": type(exc).__name__,
            "offers": [],
            "typical_price": None,
        }
    return analyze(html, airport, start, end)


def key(airport, start, end):
    return (
        f"fast-flights/{VERSION} JFK-{airport} {start} {end} RT USD en 1 adult economy max_stops=1"
    )


def samples():
    for city, codes in AIRPORTS.items():
        for airport in codes:
            if not destination_ok(city, airport):
                raise ValueError("Invalid test airport")
            yield airport


def recent_rows(start, end, now):
    """Keep an access challenge effective across all destinations and date rollovers."""
    rows = {}
    paused = False
    for airport in samples():
        path = CACHE / f"fast-{airport}.json"
        if not path.exists():
            continue
        row = json.loads(path.read_text())
        if not 0 <= now - row["at"] < TTL:
            continue
        paused |= row["status"] == "access_challenge"
        if row["query"] == key(airport, start, end):
            rows[airport] = row
    return rows, paused


def run(today, live=False):
    start = month_after(today, 1)
    end = start + timedelta(days=3)
    if not date_ok(today, start, end):
        raise ValueError("Invalid sample window")
    began = time.monotonic()
    calls = []
    results, paused = recent_rows(start, end, time.time())
    for airport in samples():
        row = results.get(airport)
        if not row and live and not paused:
            if calls:
                wait_between()
            t = time.monotonic()
            calls.append(airport)
            row = lookup(airport, start, end)
            row.update(
                query=key(airport, start, end),
                at=time.time(),
                seconds=round(time.monotonic() - t, 3),
                requested_currency="USD",
                origin="JFK",
                airport=airport,
                departure=str(start),
                return_date=str(end),
            )
            store(CACHE / f"fast-{airport}.json", row)
            results[airport] = row
            paused = row["status"] == "access_challenge"
        if not row:
            print(airport, "skipped after verification page" if paused else "no fresh observation")
            continue
        print(airport, row["status"], "live" if airport in calls else "cached", flush=True)
    if calls:
        store(
            ROOT / "fast-session.json",
            dict(
                version=VERSION, queries=calls, elapsed_seconds=round(time.monotonic() - began, 3)
            ),
        )
    return results


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--live", action="store_true", help="Use the free fast-flights fetcher on uncached trips."
    )
    args = parser.parse_args()
    records = run(datetime.now(ZONES).date(), args.live)
    if args.live and any(not records.get(code, {}).get("offers") for code in samples()):
        raise SystemExit(2)
