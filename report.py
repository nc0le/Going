"""Summarize local, fresh observations. Never issue a network request."""

import re
import time
from datetime import datetime, timedelta

from checks import date_ok, destination_ok, flights_link
from fast_probe import recent_rows, samples
from form import CONTROL
from probe import CACHE, ZONES, cached, month_after, prompt


def control_status(city, row, today):
    if not row:
        return "unavailable"
    if row.get("status") != "submitted":
        return "form error"
    start = month_after(today, 1)
    end = start + timedelta(days=3)
    code = CONTROL[city]
    if not (destination_ok(city, code) and date_ok(today, start, end) and flights_link(row["url"])):
        return "trip mismatch"
    # Compare the displayed trip on the results view as well as before clicking.
    for screen in (row["before"], row["ax"]):
        form = screen.split("- main:")[0]
        if not (
            re.search(r'Where from\? [^"]*\bJFK\b', form)
            and re.search(rf'Where to\? [^"]*\b{code}\b', form)
            and re.search(rf'textbox "Departure": [A-Za-z]+, {start:%b %-d}\b', form)
            and re.search(rf'textbox "Return": [A-Za-z]+, {end:%b %-d}\b', form)
            and "Change ticket type. Round trip" in form
            and "Change seating class. Economy" in form
        ):
            return "trip mismatch"
    if "something went wrong" in row["text"].lower():
        return "route and dates confirmed, provider error"
    if re.search(r"\$[0-9]", row["text"]):
        return "inspect round trip, price and baggage before comparing"
    return "route and dates confirmed, fare not found"


def status():
    now = time.time()
    today = datetime.fromtimestamp(now, ZONES).date()
    start = month_after(today, 1)
    end = start + timedelta(days=3)
    for city, airport in CONTROL.items():
        deal = cached(CACHE / f"{city}.json", prompt(city, today), now)
        key = f"JFK-{airport} {start} {end} 1 adult economy"
        control = cached(CACHE / f"form-{city}.json", key, now)
        print(
            city,
            "| Flight Deals:",
            deal["status"] if deal else "unavailable",
            "| Dated check:",
            control_status(city, control, today),
        )
    rows, paused = recent_rows(start, end, now)
    for code in samples():
        row = rows.get(code)
        message = "skipped after verification page" if paused else "no fresh observation"
        if row:
            message = row["status"]
            if row["offers"]:
                message += f" ({len(row['offers'])} candidate quotes, no typical price)"
        print(f"JFK–{code} | fast-flights: {message}")


if __name__ == "__main__":
    status()
