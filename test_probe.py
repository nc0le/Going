"""Offline boundary tests. Numbers are fixtures, never a source for live fares."""

import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from checks import compare, date_ok, destination_ok, flights_link
from probe import TTL, cached, month_after, prompt, store


class ProbeTests(unittest.TestCase):
    today = date(2026, 12, 24)

    def test_window(self):
        self.assertEqual(month_after(date(2028, 1, 31), 1), date(2028, 2, 29))
        self.assertEqual(month_after(date(2027, 1, 31), 1), date(2027, 2, 28))
        for day in (date(2027, 1, 24), date(2027, 11, 24)):
            for nights in [2, 3, 10, 11]:
                self.assertEqual(
                    date_ok(self.today, day, day + timedelta(days=nights)), nights in (3, 10)
                )
        for day in (date(2027, 1, 23), date(2027, 11, 25)):
            self.assertFalse(date_ok(self.today, day, day + timedelta(days=4)))

    def test_prompt_years(self):
        self.assertIn("January 24 through November 24, 2027", prompt("Egypt", self.today))
        self.assertIn(
            "December 15, 2026 through October 15, 2027", prompt("Tokyo", date(2026, 11, 15))
        )

    def test_airports(self):
        for code in ("NRT", "HND"):
            self.assertTrue(destination_ok("Tokyo", code))
        self.assertTrue(destination_ok("Zurich", "ZRH"))
        self.assertFalse(destination_ok("Zurich", "GVA"))
        for code in ("CAI", "HRG", "LXR", "SSH"):
            self.assertTrue(destination_ok("Egypt", code))
        for code in ("JFK", "TYO", "EG", "XYZ"):
            self.assertFalse(destination_ok("Egypt", code))

    def test_thresholds_before_rounding(self):
        self.assertEqual(compare(75, 100)["classification"], "watchlist")
        self.assertEqual(compare("75.001", 100)["classification"], "below threshold")
        self.assertEqual(compare(25, 100)["classification"], "suspected mistake")
        for typical in (0, -1, None, "NaN"):
            self.assertIsNone(compare(20, typical))

    def test_flights_link(self):
        for url in [
            "https://www.google.com/travel/flights",
            "https://www.google.com.example.com/travel/flights?tfs=x",
            "https://www.google.com/travel/flights/deals?q=x",
            "https://www.google.com/search?q=x",
        ]:
            self.assertFalse(flights_link(url))
        self.assertTrue(flights_link("https://www.google.com/travel/flights/search?tfs=fixture"))

    def test_cache(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "sample.json"
            store(path, {"query": "a", "at": 100})
            self.assertIsNotNone(cached(path, "a", 100 + TTL - 1))
            self.assertIsNone(cached(path, "a", 100 + TTL))
            self.assertIsNone(cached(path, "b", 100))
            self.assertIsNone(cached(path, "a", 99))


class EvidenceTests(unittest.TestCase):
    def test_error_overrides_no_results(self):
        from probe import response_status

        self.assertEqual(
            response_status("No results returned. Oops, something went wrong.", True),
            "provider_error",
        )
        self.assertEqual(response_status("No results returned", True), "no_results")
        self.assertEqual(response_status("No results returned", False), "submission_unconfirmed")
        self.assertEqual(
            response_status("Find cheap flights to anywhere", True), "unrecognized_response"
        )
        self.assertIsNone(compare(200, "range"))
        self.assertIsNone(compare(200, "25% less"))

    def test_control_requires_evidence_on_both_screens(self):
        from report import control_status

        today = date(2026, 12, 24)
        fields = (
            'Where from? New York JFK" Where to? Tokyo HND" Change ticket type. Round trip '
            'Change seating class. Economy textbox "Departure": Sun, Jan 24 '
            'textbox "Return": Wed, Jan 27'
        )
        row = dict(
            status="submitted",
            before=fields,
            ax=fields,
            url="https://www.google.com/travel/flights/search?tfs=fixture",
            text="No results returned. Oops, something went wrong.",
        )
        self.assertIn("provider error", control_status("Tokyo", row, today))
        for wrong in [
            fields.replace("JFK", "EWR"),
            fields.replace("Jan 27", "Jan 28"),
            fields.replace("HND", "NRT"),
            fields.replace("Economy", "First"),
        ]:
            self.assertEqual(control_status("Tokyo", dict(row, ax=wrong), today), "trip mismatch")
            self.assertEqual(
                control_status("Tokyo", dict(row, before=wrong), today), "trip mismatch"
            )

    def test_no_live_request_by_default(self):
        from unittest.mock import patch
        import probe, form

        with tempfile.TemporaryDirectory() as d, patch("probe.CACHE", Path(d)), patch(
            "form.CACHE", Path(d)
        ), patch("probe.sync_playwright") as p, patch("form.sync_playwright") as f, patch(
            "builtins.print"
        ):
            probe.run(date(2026, 12, 24), False)
            form.run(False)
            p.assert_not_called()
            f.assert_not_called()
