"""Local, signed-out Flight Deals browser probe. No email, billing or scheduler."""

import argparse
import calendar
import json
import os
import random
import re
import time
from collections import Counter
from datetime import date, datetime
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from zoneinfo import ZoneInfo

from playwright.sync_api import Error, sync_playwright

ROOT = Path(__file__).parent / ".local"
CACHE = ROOT / "cache"
TTL = 6 * 3600
ZONES = ZoneInfo("America/New_York")
DEALS = "https://www.google.com/travel/flights/deals?hl=en&gl=US&curr=USD"
DESTINATIONS = {"Tokyo": "Tokyo, Japan", "Zurich": "Zurich, Switzerland", "Egypt": "Egypt"}
BLOCK = re.compile(
    r"verify (?:your identity|you are human)|verifying your request|"
    r"unusual traffic|not a robot|access denied|automated queries",
    re.I,
)


def month_after(day, months):
    year, m = divmod(day.year * 12 + day.month - 1 + months, 12)
    return date(year, m + 1, min(day.day, calendar.monthrange(year, m + 1)[1]))


def prompt(city, today):
    start, end = month_after(today, 1), month_after(today, 11)
    first = start.strftime("%B %-d" if start.year == end.year else "%B %-d, %Y")
    return (
        f"Round trip to {DESTINATIONS[city]}, departing {first} through "
        f"{end:%B %-d, %Y}, staying 3 to 10 nights. Economy, nonstop or one stop."
    )


def store(path, value):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    temp = path.with_suffix(".part")
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    temp.replace(path)


def cached(path, key, now):
    if not path.exists():
        return None
    record = json.loads(path.read_text())
    if 0 <= now - record["at"] < TTL and record["query"] == key:
        return record
    return None


def wait_between():
    time.sleep(random.uniform(3, 8))


class Blocked(Exception):
    pass


class Session:
    def __init__(self, chrome):
        self.context = chrome.new_context(
            locale="en-US", timezone_id=ZONES.key, accept_downloads=False
        )
        self.counts = Counter()
        self.failures = Counter()
        self.denied = False
        self.context.on("request", lambda r: self.counts.update([r.resource_type]))
        self.context.on("requestfailed", lambda r: self.note(r, r.failure))
        self.context.on("response", self.response)
        self.page = self.context.new_page()
        self.page.set_default_timeout(9000)

    def response(self, response):
        if response.status >= 400:
            self.note(response.request, str(response.status))

    def note(self, req, status):
        if req.resource_type in ("document", "fetch", "xhr"):
            # Strip all parameters. Never write cookies, headers or tokens to disk.
            url = urlsplit(req.url)
            self.failures[f"{status} {url.hostname}{url.path[:100]}"] += 1
            if (
                url.hostname == "www.google.com"
                and status in ("403", "429")
                and (req.resource_type == "document" or "Flights" in url.path)
            ):
                self.denied = True

    def check(self):
        body = self.page.locator("body").inner_text()
        url = urlsplit(self.page.url)
        if (
            self.denied
            or BLOCK.search(body)
            or "/sorry/" in url.path
            or url.hostname != "www.google.com"
            or not url.path.startswith("/travel/flights")
        ):
            raise Blocked("Stopped at access restriction or unexpected navigation")
        return body

    def origin(self):
        p = self.page
        p.goto(DEALS, wait_until="domcontentloaded", timeout=40000)
        p.wait_for_timeout(4000)
        self.check()
        ok = p.get_by_role("button", name="Got it", exact=True)
        if ok.is_visible():
            ok.click()
        search = p.get_by_role("search")
        if not search.get_by_role("combobox", name=re.compile(r"\bJFK\b")).is_visible():
            search.get_by_role("combobox").first.locator("..").click()
            wait_between()
            p.get_by_role("dialog", name="Enter your origin").get_by_role("combobox").fill("JFK")
            option = p.get_by_role("option", name=re.compile(r"\(JFK\)"))
            option.wait_for()
            wait_between()
            option.click()
            p.wait_for_timeout(3000)
            self.check()
        search.get_by_role("combobox", name=re.compile(r"\bJFK\b")).wait_for()

    def search(self, query):
        p = self.page
        form = p.get_by_role("search")
        field = form.get_by_role("textbox")
        field.fill(query)
        wait_between()
        self.check()
        if not form.get_by_role("combobox", name=re.compile(r"\bJFK\b")).is_visible():
            raise RuntimeError("Origin not confirmed")
        begin = time.monotonic()
        form.get_by_role("button", name="Search", exact=True).click()
        p.wait_for_timeout(4500)
        for _ in range(20):
            self.check()
            submitted = parse_qs(urlsplit(p.url).query).get("q") == [query]
            main = p.get_by_role("main")
            if (
                submitted
                and main.count()
                and re.search(
                    r"\$\d|something went wrong|no (?:results|deals|flights)",
                    main.inner_text(),
                    re.I,
                )
            ):
                break
            p.wait_for_timeout(800)
        # Record only the visible results, excluding unrelated navigation and scripts.
        text = main.inner_text() if main.count() else ""
        status = response_status(text, submitted)
        return {
            "status": status,
            "text": text[:14000],
            "cards": cards(main) if status == "results" else [],
            "search_seconds": round(time.monotonic() - begin, 2),
        }


def response_status(text, submitted):
    if not submitted:
        return "submission_unconfirmed"
    if "something went wrong" in text.lower():
        return "provider_error"
    if re.search(r"\$\d", text):
        return "results"
    if re.search(r"no (results|deals|flights)", text, re.I):
        return "no_results"
    return "unrecognized_response"


def cards(main):
    # Read the displayed totals and struck-through comparison from the same link.
    return main.evaluate(
        """root => [...root.querySelectorAll('a[href]')].flatMap(a => {
      if (!a.getClientRects().length || typeof a.innerText !== 'string') return [];
      let url = new URL(a.href);
      if (url.origin !== 'https://www.google.com' || !url.pathname.startsWith('/travel/flights')
          || url.pathname.includes('/deals') || !url.searchParams.has('tfs')) return [];
      let parent = a;
      for (let i = 0; i < 4 && !parent.innerText.includes('$'); i++) {
        if (!parent.parentElement || parent.parentElement.querySelectorAll('a[href]').length !== 1) break;
        parent = parent.parentElement;
      }
      if (!parent.innerText.includes('$')) return [];
      const struck = [...parent.querySelectorAll('*')].filter(e =>
        e.getClientRects().length && getComputedStyle(e).textDecorationLine.includes('line-through')
        && e.innerText?.includes('$'));
      return [{text:parent.innerText, label:a.getAttribute('aria-label'), href:a.href,
               typical:[...new Set(struck.map(e=>e.innerText.trim()))]}];
    })"""
    )


def run(today, live):
    start = time.monotonic()
    results = {}
    for city in DESTINATIONS:
        row = cached(CACHE / f"{city}.json", prompt(city, today), time.time())
        if row:
            results[city] = row
            print(city, "cached", row["status"])
    todo = [city for city in DESTINATIONS if city not in results]
    if live and todo:
        with sync_playwright() as pw:
            chrome = pw.chromium.launch(channel="chrome", headless=True)
            session = Session(chrome)
            attempted = []
            try:
                session.origin()
                for city in todo:
                    attempted.append(city)
                    query = prompt(city, today)
                    before, failures = session.counts.copy(), session.failures.copy()
                    row = session.search(query)
                    row.update(
                        at=time.time(),
                        query=query,
                        requests=dict(session.counts - before),
                        http_errors=dict(session.failures - failures),
                    )
                    store(CACHE / f"{city}.json", row)
                    results[city] = row
                    print(
                        city, row["status"], row["search_seconds"], row["http_errors"], flush=True
                    )
            except (Blocked, Error, RuntimeError) as exc:
                print("Stopped:", str(exc).splitlines()[0][:160])
            finally:
                store(
                    ROOT / "session.json",
                    dict(
                        counts=session.counts,
                        failures=session.failures,
                        elapsed_seconds=round(time.monotonic() - start, 2),
                        attempted=attempted,
                    ),
                )
                chrome.close()
    for city in todo:
        if city not in results:
            print(city, "no fresh observation")
    return results


if __name__ == "__main__":
    os.umask(0o077)
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument(
        "--live", action="store_true", help="Query only the three uncached test destinations"
    )
    run(datetime.now(ZONES).date(), args.parse_args().live)
