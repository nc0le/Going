"""Confirm each airport using Google's visible choices before searching.

Use only for controls whose prefilled links left the airport fields blank.
Never click through to a seller or send a message.
"""

import argparse
import base64
from urllib.parse import urlencode
import os
import re
import time
from datetime import datetime, timedelta

from playwright.sync_api import sync_playwright, Error

from checks import destination_ok, date_ok
from probe import Blocked, CACHE, ROOT, ZONES, Session, cached, month_after, store, wait_between

CONTROL = {"Tokyo": "HND", "Zurich": "ZRH", "Egypt": "CAI"}


def search_url(airports, start, end):
    """Encode the short public round-trip query format described by fast-flights.
    https://pypi.org/project/fast-flights/ (Airport and FlightInfo fields).
    The result is only an input. Require displayed itinerary evidence separately.
    """

    def field(number, value):
        if len(value) > 127:
            raise ValueError("Only short search fields are supported")
        return bytes([number * 8 + 2, len(value)]) + value

    def locations(number, codes):
        return b"".join(
            field(number, b"\x08\x01" + field(2, code.encode("ascii"))) for code in codes
        )

    def leg(day, origin, destination):
        data = field(2, day.isoformat().encode("ascii"))
        return field(3, data + locations(13, origin) + locations(14, destination))

    query = (
        b"\x08\x1c\x10\x02"
        + leg(start, ("JFK",), airports)
        + leg(end, airports, ("JFK",))
        + b"\x40\x01\x48\x01\x70\x01"
        + b"\x82\x01\x0b\x08"
        + b"\xff" * 9
        + b"\x01\x98\x01\x01"
    )
    params = {
        "tfs": base64.urlsafe_b64encode(query).decode("ascii").rstrip("="),
        "hl": "en",
        "gl": "US",
        "curr": "USD",
    }
    return "https://www.google.com/travel/flights/search?" + urlencode(params)


def select_airport(session, name, code):
    page = session.page
    if page.get_by_role("combobox", name=re.compile(rf"\b{code}\b")).count():
        return
    box = page.get_by_role("combobox", name=re.compile("^" + re.escape(name)))
    box.first.locator("..").click(timeout=4500)
    search = page.locator('input[role="combobox"]:visible:focus')
    if not search.count():
        search = page.locator('[role="dialog"]:visible input[role="combobox"]:visible')
    wait_between()
    search.last.fill(code)
    pattern = re.compile(rf"\b{code}\b")
    choice = page.get_by_role("option", name=pattern)
    try:
        choice.first.wait_for(timeout=4500)
    except Error:
        choice = page.locator('[role="option"]:visible').filter(has_text=pattern)
        choice.first.wait_for(timeout=4000)
    wait_between()
    choice.first.click()
    page.wait_for_timeout(600)
    session.check()
    if not page.get_by_role("combobox", name=pattern).count():
        raise ValueError(f"{code} not selected")


def one(session, code, start, end):
    p = session.page
    # Date controls were rendered correctly in the previous direct-link checks.
    # Start without a destination, then select the actual airport suggestions.
    url = search_url((), start, end)
    p.goto(url, wait_until="domcontentloaded", timeout=40000)
    p.wait_for_timeout(3500)
    session.check()
    p.get_by_role("search").first.wait_for()
    select_airport(session, "Where from?", "JFK")
    select_airport(session, "Where to?", code)
    before = p.get_by_role("search").first.aria_snapshot()
    for val in (
        "JFK",
        code,
        "Round trip",
        "Economy",
        start.strftime("%b %-d"),
        end.strftime("%b %-d"),
    ):
        if val not in before:
            raise ValueError("missing input: " + val)
    wait_between()
    session.check()
    t0 = time.monotonic()
    search = p.get_by_role("search").first
    search.get_by_role("button", name=re.compile(r"^Search( for flights)?$")).click()
    p.wait_for_timeout(8000)
    body = session.check()
    if not re.search(r"\$[0-9]|[Ss]omething went wrong|[Nn]o flights", body):
        p.wait_for_timeout(5000)
        body = session.check()
    return dict(
        status="submitted",
        before=before,
        url=p.url,
        search_seconds=round(time.monotonic() - t0, 2),
        text=body[:18000],
        ax=p.locator("body").aria_snapshot()[:60000],
    )


def run(live):
    today = datetime.now(ZONES).date()
    start = month_after(today, 1)
    end = start + timedelta(days=3)
    task = {}
    for city, code in CONTROL.items():
        if not destination_ok(city, code) or not date_ok(today, start, end):
            raise ValueError("Out-of-scope trip")
        key = f"JFK-{code} {start} {end} 1 adult economy"
        row = cached(CACHE / f"form-{city}.json", key, time.time())
        if row:
            print(city, "cached", row["status"])
        else:
            task[city] = key
    if not live or not task:
        return
    t = time.monotonic()
    attempted = []
    with sync_playwright() as pw:
        chrome = pw.chromium.launch(channel="chrome", headless=True)
        session = Session(chrome)
        try:
            for city, key in task.items():
                if attempted:
                    wait_between()
                attempted.append(city)
                before = session.counts.copy()
                begin = time.monotonic()
                try:
                    row = one(session, CONTROL[city], start, end)
                except (Error, ValueError) as exc:
                    session.check()
                    row = dict(
                        status="form_error",
                        error=str(exc).splitlines()[0][:220],
                        text=session.page.locator("body").inner_text()[:900],
                        ax=session.page.locator("body").aria_snapshot()[:4500],
                    )
                row.update(
                    at=time.time(),
                    query=key,
                    seconds=round(time.monotonic() - begin, 2),
                    requests=dict(session.counts - before),
                )
                store(CACHE / f"form-{city}.json", row)
                print(
                    city,
                    row["status"],
                    row.get("error", ""),
                    row["seconds"],
                    row["text"][:370],
                    flush=True,
                )
                if row["status"] == "form_error":
                    break
        except (Blocked, Error) as exc:
            print("Stopped:", str(exc).splitlines()[0][:160])
        finally:
            store(
                ROOT / "form-session.json",
                dict(
                    counts=session.counts,
                    failures=session.failures,
                    elapsed_seconds=round(time.monotonic() - t, 2),
                    attempted=attempted,
                ),
            )
            chrome.close()


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    run(parser.parse_args().live)
