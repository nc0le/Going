"""Only synthetic parser fixtures are used. No requests or on-disk live quotes."""

import json
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

import fast_probe as ff

TODAY = date(2026, 12, 24)
START = date(2027, 1, 24)
END = date(2027, 1, 27)


def fixture(segments, price=123):
    """Minimal ds:1 layout to exercise the installed fast-flights 3.1 parser."""
    legs = []
    for origin, dest, day in segments:
        leg = [None] * 22
        leg[3:7] = [origin, origin, dest, dest]
        leg[8], leg[10], leg[11] = [8, 0], [9, 0], 60
        leg[20] = leg[21] = [day.year, day.month, day.day]
        legs.append(leg)
    flight = [None] * 23
    flight[:3] = ["test", ["Test carrier"], legs]
    flight[22] = [0] * 9
    payload = [None] * 8
    payload[3] = [[[flight, [[None, price]]]]]
    payload[7] = [None, [[], []]]
    return '<script class="ds:1">test({data:' + json.dumps(payload) + ",extra:0})</script>"


class FastProbeTests(unittest.TestCase):
    outbound = ("JFK", "HND", START)
    inbound = ("HND", "JFK", END)

    def test_query_uses_return_direction_and_no_bag_surcharge(self):
        q = ff.build_query("ZRH", START, END)
        self.assertEqual(
            (q.get_trip_type(), q.get_seat_type(), q.currency), ("round-trip", "economy", "USD")
        )
        self.assertEqual(len(q.passengers), 1)
        self.assertEqual(q.carry_on_bags, 0)
        self.assertEqual(
            [
                (d.from_airport.airport, d.to_airport.airport, d.date, d.max_stops)
                for d in q.flight_data
            ],
            [("JFK", "ZRH", str(START), 1), ("ZRH", "JFK", str(END), 1)],
        )

    def test_outbound_quote_does_not_confirm_return(self):
        row = ff.analyze(fixture([self.outbound]), "HND", START, END)
        self.assertEqual(row["status"], "outbound_only")
        self.assertFalse(row["offers"][0]["return_seen"])
        self.assertIsNone(row["typical_price"])

    def test_both_legs_still_do_not_supply_benchmark(self):
        row = ff.analyze(fixture([self.outbound, self.inbound]), "HND", START, END)
        self.assertEqual(row["status"], "both_directions_seen")
        self.assertEqual(row["offers"][0]["price"], 123)
        self.assertIsNone(row["typical_price"])

    def test_reject_bad_airports_dates_stops_or_amount(self):
        for legs in [
            [("EWR", "HND", START)],
            [("JFK", "NRT", START)],
            [self.outbound, ("NRT", "JFK", END)],
            [self.outbound, ("HND", "JFK", END + timedelta(days=1))],
            [("JFK", "ATL", START), ("ATL", "LAX", START), ("LAX", "HND", START)],
        ]:
            self.assertEqual(
                ff.analyze(fixture(legs), "HND", START, END)["status"], "trip_mismatch"
            )
        self.assertFalse(ff.analyze(fixture([self.outbound], 0), "HND", START, END)["offers"])

    def test_errors_are_distinct_from_empty_data(self):
        for html, expected in [
            ("<title>Verifying...</title>", "access_challenge"),
            ("<body>Oops, something went wrong.</body>", "provider_error"),
            ("<title>Flights</title>", "missing_payload"),
            ('<script class="ds:1">bad</script>', "parse_error"),
        ]:
            self.assertEqual(ff.analyze(html, "HND", START, END)["status"], expected)

    def test_challenge_stops_all_routes_and_cached_retries(self):
        with tempfile.TemporaryDirectory() as tmp, patch("fast_probe.ROOT", Path(tmp)), patch(
            "fast_probe.CACHE", Path(tmp) / "cache"
        ), patch("builtins.print"), patch(
            "fast_probe.fetch_flights_html", return_value="<title>Verifying...</title>"
        ) as fetch:
            ff.run(TODAY)
            fetch.assert_not_called()
            result = ff.run(TODAY, True)
            self.assertEqual(list(result), ["HND"])
            self.assertEqual(result["HND"]["status"], "access_challenge")
            ff.run(TODAY, True)
            ff.run(TODAY + timedelta(days=1), True)
            fetch.assert_called_once()

    def test_pause_between_uncached_requests_and_expiration(self):
        with tempfile.TemporaryDirectory() as tmp, patch("fast_probe.ROOT", Path(tmp)), patch(
            "fast_probe.CACHE", Path(tmp) / "cache"
        ), patch("builtins.print"), patch("fast_probe.wait_between") as pause, patch(
            "fast_probe.time.time", return_value=10
        ), patch(
            "fast_probe.fetch_flights_html", return_value="<title>Flights</title>"
        ) as fetch:
            ff.run(TODAY, True)
            ff.run(TODAY, True)
            self.assertEqual(fetch.call_count, 4)
            self.assertEqual(pause.call_count, 3)
            self.assertEqual(ff.recent_rows(START, END, 10 + ff.TTL), ({}, False))
