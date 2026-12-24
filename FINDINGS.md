# Local Google Flights test

**December 24, 2026 · JFK · Signed-out Chrome on macOS**

**The price source is unverified.** Google accepted three exact airport pairs and displayed the requested dates. Each results page showed an error. None of the flexible searches exposed a usable current fare paired with Google's 12-month typical price. The test cannot establish whether deals exist.

## Follow-up using fast-flights

On December 24 at 8:57 am Eastern, the stock [fast-flights 3.1.0](https://pypi.org/project/fast-flights/3.1.0/) HTTP client requested a JFK–HND round trip for January 24–27, 2027. The test requested one adult in economy, USD and at most one connection each way, without adding carry-on costs.

Google returned a verification page titled “Verifying...” in 0.401 seconds. The response contained no flight data for the parser. This was one live query. The probe stopped before NRT, ZRH and CAI and cached the challenge for six hours. No retry is scheduled.

The package's built-in parser exposes itinerary segments and prices. Its typical-on-route field describes carbon emissions, not a historical fare. Even a successful response would still need a separate source for Google's 12-month typical price. The offline tests exercise the installed parser with synthetic inputs and keep outbound-only results separate from offers showing both directions. No live price, discount or booking link was verified.

## Browser results

The flexible search requested economy round trips departing January 24 through November 24, 2027, with stays of 3–10 nights and up to one stop. The dated checks used January 24–27, 2027 as a test of the earliest departure and shortest stay. Those dates were inputs, not a claim about the cheapest trip.

| Destination | Flexible Flight Deals search | Separate dated Google Flights check |
| --- | --- | --- |
| Tokyo | The query appeared in the URL. Google showed an error. | JFK–HND and both dates appeared on the results screen. No fare returned. NRT had no confirmed dated search. |
| Zürich | The query appeared in the URL. Google showed an error. | JFK–ZRH and both dates appeared on the results screen. No fare returned. |
| Egypt | The page showed an error. The submitted country query could not be confirmed in the URL. | JFK–CAI and both dates appeared on the results screen. Cairo was one diagnostic sample. No fare or countrywide coverage was established. |

The dated pages displayed both “No results returned” and “Oops, something went wrong.” The test classifies this combination as a provider error. Google did not supply a cause. The browser did not report an HTTP 403 or 429 for these dated searches.

No candidate was available to confirm a return itinerary, airline, bag rules, clickable fare link or savings calculation. No comparison against other airlines was possible. No portion of the 1–11 month window can be marked as fully covered.

## What worked and what failed

- Google Flight Deals loaded without signing in. The page accepted JFK as the departure airport. It supplied no usable deal cards.
- Undated links and public route overview pages returned generic content. The dated URL inputs populated dates but left the airport fields empty. Counting HTTP 200 responses would have overstated coverage.
- Selecting actual airport suggestions in the standard search form worked. Each result screen preserved the origin, destination, round-trip selection, cabin and dates. None produced a price. The local test did not establish whether another host would behave differently.

## Measurements

| Browser session | Wall time | Browser requests |
| --- | ---: | ---: |
| Interactive setup and Zürich Flight Deals search | 235.24 s | 84 |
| Tokyo and Egypt Flight Deals attempts | 53.88 s | 84 |
| Undated diagnostic, stopped on a local link-reading error | 7.11 s | 35 |
| Corrected undated diagnostic | 29.17 s | 113 |
| Date-prefilled diagnostic | 28.64 s | 110 |
| Airport form setup, stopped before submission on a button label mismatch | 45.76 s | 60 |
| Three submitted dated searches | 132.49 s | 232 |
| Public route overviews | 30.29 s | 110 |

The interactive time includes inspecting the form. The Zürich interval from the filled form snapshot to the first result snapshot was 10.77 seconds, including a randomized delay. The dated searches took 40.80 seconds for HND, 38.16 for ZRH and 41.51 for CAI, plus spacing between routes. These figures include deliberate waits and are not estimates of production latency.

The 828 browser requests include scripts, styles, images, autocomplete and other browser traffic. There were three flexible query attempts and three confirmed dated form submissions. No paid searches, email, account authentication, public uploads or scheduled runs were used.

## Decision

Keep automated alerting disabled. Before enabling it, require a clean run that returns a matching numeric benchmark and a current, re-openable round trip, or separately verifies the required competing-airline evidence. Do not substitute a typical range or a rounded badge. Retry only after the six-hour cache expires. A hosted test and any new data source are separate decisions.
