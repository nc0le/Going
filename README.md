# JFK flight data probe

A local feasibility check for retrieving fare evidence. This project has no email, scheduling, account sign-in or paid API integration. See [the specification](SETUP.md) for the approved scope and [the local findings](FINDINGS.md) for the observed results.

## Local use

The test machine uses Python 3.13 and an installed Google Chrome. From this directory, create a virtual environment if needed and run the offline checks.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest -v
.venv/bin/python probe.py
.venv/bin/python form.py
.venv/bin/python fast_probe.py
.venv/bin/python report.py
```

The probes only inspect the cache by default. The report always runs offline. Adding `--live` to a probe enables uncached queries. The browser probes use a clean, signed-out Chrome session. The fast-flights probe uses the package's own HTTP client.

| Probe | Question |
| --- | --- |
| `probe.py` | Does Google Flight Deals return dated results and a visible struck-through comparison for the three flexible destination queries? |
| `form.py` | Can a dated search on standard Google Flights populate both airports and show a round-trip estimate? The inputs are the earliest day in the rolling window and a three-night stay. It samples HND, ZRH and CAI. |
| `fast_probe.py` | Does [fast-flights 3.1.0](https://pypi.org/project/fast-flights/3.1.0/) return itinerary and fare data for the same dates? This check includes HND, NRT, ZRH and CAI. |

The flexible queries cover JFK to Tokyo, Zürich and Egypt. A single dated control cannot establish coverage of Japan or Egypt. Results from one site view cannot supply a missing benchmark for a different trip.

## Direct fast-flights check

`.venv/bin/python fast_probe.py --live` requests one adult, economy, USD, round trip, at most one stop each way, with no optional bag surcharge. Each result uses one native fetch. A verification page pauses further fast-flights requests for the six-hour cache window. No retry is scheduled. Live mode returns exit code 2 for incomplete coverage or missing quotes. The local files `.local/cache/fast-*.json` hold the response classification and any candidate quotes. `.local/fast-session.json` lists the actual queries and elapsed time.

`outbound_only` means that even though the query asked for a round trip, the response only described the outbound segments. `both_directions_seen` requires matching segments in the same offer. Neither status establishes availability at checkout, baggage terms or a historical benchmark. This probe does not use the optional third-party integrations.

## Interpreting results

An HTTP success, an empty search form and a completed search with no offers are different outcomes. Inspect the rendered page and the actual displayed trip before trusting a number. The first leg's listing may display an estimated round-trip total without confirming a matching return. A dated control alone cannot qualify a deal.

Never calculate a discount from a range, a rounded savings badge or a typical price for a different set of airports, dates or fare conditions. Check basic economy and other known restrictions. Optional carry-on charges are excluded.

The scripts wait a random 3–8 seconds between application searches. Browser assets load normally. They reuse matching cached observations for six hours, including provider errors, and stop on access challenges. The cache lifetime controls reuse. The files remain locally until overwritten or removed. Private observations, page snippets, timestamps and request counts live under Git-ignored `.local/`. Keep them and the personal test configuration off public repositories.
