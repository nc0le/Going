# Flight monitor specification

**Local retrieval test approved.** See the [test findings](FINDINGS.md) for the observed results. The full application, public uploads, hosted runs, scheduling, Gmail connections and sending remain outside this stage.

## Confirmed scope

| Decision | Behavior |
| --- | --- |
| Airports | Choose and change origins and priority destinations in a Mac-only dashboard. Test from JFK to Tokyo, Zürich and Egypt. Test settings are separate from live preferences. |
| Trip length | Round trips of 3–10 nights inclusive. |
| Fares and baggage | Use the displayed fare including mandatory taxes and fees. Do not add optional carry-on prices. Flag basic economy and known restrictions. Mark missing baggage information as unknown. |
| Active searches | Only search the selected priority destinations. Do not run open-destination searches. |
| Schedule | Poll the watchlist three times a day, including when the Mac is off. Option A's once-daily broad scan is deferred while the monitor is priority-only. |
| Baseline | Use Google's 12-month typical price for comparable trips. Keep no separate historical fare database. |
| Missing baseline | Skip the deal unless it qualifies independently as a competing-airline outlier. |
| Delivery | Use Gmail to email verified deals immediately upon detection once activated. Never book a flight. |
| Cost | Stay within free allowances. Never buy credits or upgrade a plan. |

## Local feasibility test

Establish whether a free browser session can retrieve Google's actual typical price, a matching round-trip fare and a working link for a selected destination. The [Google Flight Deals landing page](https://www.google.com/travel/flights/deals) loaded in signed-out Chrome during local testing. Access from a hosted runner remains untested.

The separately approved local fast-flights alternative is a current-fare check. It uses the same three-night dated controls, with both Tokyo airports in scope. Stop on a verification page, cache the failure and leave the remaining routes untested. See [the direct test outcome](FINDINGS.md#follow-up-using-fast-flights).

| Test from JFK | Match rule |
| --- | --- |
| [Tokyo](https://www.google.com/travel/flights/flights-to-tokyo.html) | Haneda (HND) and Narita (NRT). Record which airport each result actually uses. |
| [Zürich](https://www.google.com/travel/flights/flights-from-zurich.html) | Zürich Airport (ZRH). |
| Egypt | Treat as a country. Search for Egyptian destinations, verify each returned airport is in Egypt and report actual airport coverage. |

1. Use a fresh, signed-out browser profile and make one destination-specific Google Flight Deals request per test destination, with the requested departure window and 3–10 night stays. Use the randomized request spacing and cache. Stop on a persistent verification screen or access block. Use no paid calls, credentials or personal browser cookies.
2. Read the displayed current price and crossed-out typical price together from the same result. Capture the actual destination, dates, airline and Google Flights link. Check dates against the requested window and duration using the local travel dates.
3. For at most one candidate per destination, open the matching search link and confirm the actual airports, dates, round-trip price, cabin and fare conditions. Recompute the savings if the price changes. Do not use the midpoint of a typical range, a rounded discount badge or a future price calendar as the benchmark.
4. Report separately for each destination whether data was accessible, matched the request, included the benchmark and passed the link and price checks. Report missing dates and airports as coverage gaps. A result without a benchmark is inconclusive about retrieval capability. This initial test does not establish full coverage of all dates.

## How to identify a deal

1. Search each configured origin and priority destination over the rolling 1–11 month window. Use a free Google Flights scraper or free flight endpoint. Space scraper requests randomly by 3–8 seconds and reuse identical results for six hours. Do not substitute an open-destination search for an empty watchlist.
2. Confirm the exact airports and round-trip dates. Recheck the price, airline, currency, cabin, restrictions and direct Google Flights link before sending. Reject an incomplete or incompatible comparison. Clearly label basic economy and any known baggage fees.
3. Use the numeric typical price shown by [Google Flight Deals](https://support.google.com/travel/answer/16497283?hl=en) for a comparable trip. Google uses a median of low fares for similar trips over the previous year. Its experimental results may omit the benchmark or suggest dates or destinations outside the request. Reject mismatches and never derive a typical price from a range or rounded badge.
4. Calculate savings as 100 × (typical price − verified fare) ÷ typical price. Apply the inclusive thresholds before rounding. At 25% off, classify as a watchlist deal. At 75% off or for a qualifying competing-airline outlier, classify as a suspected mistake fare. Give the mistake classification precedence.
5. Suppress repeats for the same origin, destination and price tier for seven days, unless the fare falls another 15% or more from the last emailed price. Keep this record separate from temporary search results.
6. Send the required subject and an HTML email with the route, airlines, verified fare, comparison amount and basis, savings, verified sample dates and travel window, cabin, baggage, urgency and a **Book on Google Flights** button. Identify suspected pricing errors as unconfirmed. Do not invent dates, links or prices.

| Classification | Subject |
| --- | --- |
| Mistake | 🚨 MISTAKE FARE: [Origin] to [Destination] for $[Price] RT ([X]% off) |
| Priority | ⭐ WATCHLIST DEAL: [Origin] to [Destination] for $[Price] RT ([X]% off) |

If broad discovery is enabled in a later phase, retain the 40% threshold and original broad email subject. It is outside the initial release.

## Proposed Mac dashboard

- **Fly from** and **Priority destinations** are searchable lists. Find an airport by code, city or name. Show individual codes and preview any city or region expansion before saving.
- **Review** lists affected airport pairs. Reject invalid codes, collapse duplicates and skip same-airport trips. Propose applying each destination to all selected origins unless a narrower scope is chosen.
- **Save** syncs the preferences privately to the scheduled job. Confirm successful sync or show pending changes when offline. The next run uses the last confirmed settings. Keep the dashboard accessible only on the Mac.
- **Pause** stops searches and alerts. An empty origin or destination list also means no searches. Keep test and live settings and delivery records separate.

## GitHub Actions technical assessment

**The configured GitHub repository is public.** GitHub provides [free, unlimited compute on standard hosted runners in public repositories](https://docs.github.com/en/actions/reference/runners/github-hosted-runners#standard-github-hosted-runners-for-public-repositories). Profile visibility is irrelevant. Use a standard Linux runner and avoid larger runners and paid storage. The previous private-repository estimate does not apply here.

A [scheduled workflow](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule) can run while the Mac is off. It must be on the default branch. Runs can be delayed or dropped. GitHub disables scheduled workflows in public repositories after 60 days without repository activity. Surface the last completed run and stale status in the dashboard. Schedule away from the top of the hour and prevent overlapping runs.

| Need | Proposed design for review |
| --- | --- |
| Settings | Use [Actions secrets](https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-secrets) for private settings and credentials. Leave personal routes, recipients and tokens out of public files, logs and run names. Restrict secret access to trusted workflows. |
| Gmail | Decide between [Gmail send-only OAuth](https://developers.google.com/workspace/gmail/api/auth/scopes) and SMTP with an [eligible app password](https://support.google.com/accounts/answer/185833?hl=en) during delivery setup. Keep credentials out of the browser-based fare test. |
| Cache and delivery records | Users with read access can [download artifacts](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/download-workflow-artifacts). Protect private state before uploading any artifact. Use encrypted records with the key held separately, or a private store. Use six-hour cache expiry and seven-day deduplication. Hold ambiguous sends if previous delivery status cannot be verified. |

**Main technical uncertainty.** A free scraper on the hosted runner must retrieve Google's numeric 12-month benchmark for the selected route and produce a valid Google Flights search link. Ordinary price history, typical ranges and future-date calendars are insufficient. Report incomplete month coverage explicitly. Do not switch to a paid service if a free request fails.

## Proposals still awaiting approval

| Item | Proposed rule |
| --- | --- |
| Schedule | 6:17 am, 2:17 pm and 10:17 pm in America/New_York. Use local clock times through daylight saving changes. |
| Travel | One adult, US point of sale, USD round trip, economy, departures 1–11 calendar months ahead, any day, no blackout dates. Allow returns after the departure window. |
| Connections | At most one stop each way. Exclude overnight layovers, airport changes, self-transfers and separate tickets. |
| Competing airlines | Require at least 75% off the median of the cheapest comparable offers from at least three other operating airlines. Match airports, dates, cabin and stop count using advertised totals without optional carry-on charges. Exclude duplicate codeshares. If this test alone qualifies, label the percentage as savings versus competitors, including when Google's benchmark is missing. |
| Google link | Replace the incomplete URL template with the verified Google Flights search URL that opens the matching airports and dates. |
| Price tier | Treat all fares on a given airport pair as one tier per recipient, including upgrades to mistake fares. Choose the cheapest verified qualifying option among simultaneous results. Restart the seven-day clock after each successful alert. |
| Delivery | Send separately to each recipient at any hour. Retry definite transient failures only while the result remains verified. Record ambiguous deliveries for review. |
| SerpApi | Leave off unless configured. If enabled, reserve it for priority verification or suspected mistakes. Track account usage and stop before the [free limits](https://serpapi.com/pricing). Do not use it for routine polling. |

## Approval stages

1. **Local feasibility test, approved.** A limited script, free project-local dependencies and the test searches described above. Keep all files local. No scheduling, SerpApi, Gmail or public uploads.
2. **Hosted feasibility test.** Separately approve a public upload of reviewed generic test code and a single manual run with private inputs. Check the same data on a standard hosted runner. No schedule or email.
3. **Build and delivery setup.** Approve the remaining rules and implementation. Test offline first. Supply sender and recipient addresses privately. Authorize the settings connection and Gmail. Approve a single test message separately if wanted.
4. **Activation.** Confirm live origins and destinations, schedule, storage and authorization for recurring runs and automatic deal alerts.

Keep passwords, API keys, recipient addresses and access tokens out of this document.
