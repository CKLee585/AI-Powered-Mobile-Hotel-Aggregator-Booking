# Google Hotels prices via SerpApi

## Setup

Set these values in the backend's private `.env`, never Flutter or Git:

```dotenv
HEREWEGO_HOTEL_RATES_SOURCE=serpapi
HEREWEGO_SERPAPI_API_KEY=your_private_key
HEREWEGO_SERPAPI_CACHE_SECONDS=900
HEREWEGO_SERPAPI_TIMEOUT_SECONDS=15
```

The local background service reads
`/Users/leechunkit/Library/Application Support/herewego/backend/.env`.
The repository's `backend/.env` is separate and is used when running there.
After changing the background service settings, restart it:

```sh
launchctl kickstart -k gui/$(id -u)/com.herewego.backend
```

The API key is available in the [SerpApi account dashboard](https://serpapi.com/manage-api-key).
An engine URL such as `https://serpapi.com/search?engine=booking` is not a key.
This implementation uses `engine=google_hotels`, not the single-provider Booking.com engine.
Direct partner adapters remain available under `HEREWEGO_HOTEL_RATES_SOURCE=partner`.

## Request and verification flow

1. Confirm the hotel identity through the existing local catalogue / Google Places flow.
   Before requesting prices, resolve a missing Google place ID using the existing
   conservative name/address/location checks. Require one unambiguous candidate.
   Refresh the mapped ID's current name, address, coordinates and business status
   using a minimal Places Details field mask (no reviews or rating request).
   This avoids rejecting a property because the local catalogue uses an older or
   shorter name. A renamed listing is disclosed in the offer response/UI, rather
   than silently attaching another property's prices. Closed listings are flagged.
2. Send the hotel name and address, check-in/out, adults, MYR currency and zero children
   to SerpApi. If search returns a property list, select a unique strong name match
   and request its details using `property_token`.
3. Verify the detail name and location before attaching any rates. GPS must be
   within 1 km when both sources have coordinates; otherwise address tokens must
   substantially agree. Ambiguous or conflicting properties produce no quote.
4. Check the returned stay parameters and source retrieval timestamp.
5. Read each provider's `prices` / `featured_prices`, including nested room rates.
   Current supported providers are Agoda, Booking.com and Trip.com. Missing
   providers remain unavailable rather than receiving an invented amount.
6. Return structured quotes through the existing provider search endpoints and
   `/api/v1/hotels/{place_id}/dashboard`. Flutter sorts the returned MYR nightly
   amounts and shows source, tax status, room/discount conditions and retrieval time.

Quotes are third-party observations labelled **Google Hotels via SerpApi**, not
claims of an official partnership or a guaranteed checkout price. Review SerpApi
and relevant source terms before production distribution.

## Price normalization and limits

- Prefer explicitly tax-inclusive amounts. If only a base rate is supplied, say
  taxes are extra. `lowest` and `display_price` alone have **unknown** tax inclusion.
- When an actual full-stay total exists, divide that by the selected number of
  nights for the nightly comparison. Do not multiply a one-room quote into an
  unverified multi-room price.
- A fee breakdown is returned only when the source provides both the before-tax
  and after-tax full-stay amounts. No assumed tax percentage or currency conversion.
- One room, adults only. The documented Google Hotels request does not expose a
  room-count parameter, so multi-room requests explicitly return no verified quote.
- Budget filtering uses the returned displayed nightly amount and still hides
  rates above the user's limit. Other preferences do not block the price request.
  A genuine rate does not establish cleanliness, quietness, safety, family or
  non-smoking suitability. Such rates carry `unverified_filters` and an explicit
  notice in Flutter; they are not presented as verified preference matches.
  Free Wi-Fi is confirmed only by an explicit returned free-Wi-Fi amenity;
  otherwise it also remains unverified. A live price must not imply that a
  particular room meets a preference.
- Different providers can quote different room types/conditions. "Lowest shown"
  is not a claim of identical room inventory or the globally cheapest price.
- Exact HTTPS OTA hosts remain allow-listed. Google `/travel/lodging/clk`,
  `/travel/clk` and `/aclk` links are unpacked only when `pcurl` or `adurl`
  supplies a trusted destination. Known Trip.com locale hosts are rewritten to
  `www.trip.com`, retaining the property ID. Opaque ads are not followed.
- Prefer quotes with their own trusted booking URL; within that set prefer
  explicit tax-inclusive quotes, then the lowest amount. Never attach a cheaper
  opaque quote to the URL from a different room/rate. Promotion, room and rate-plan
  URL parameters are preserved, not rebuilt as a generic hotel search. Recognized
  dates/occupancy parameters that conflict with the requested stay are rejected.
- `booking_link_kind=quote` means the URL was supplied on the same quote row,
  not a guarantee of checkout availability. An inherited parent/property URL or
  search fallback is labelled `property`/`provider_search`, with a warning that
  the room/promotion is not preselected. Nested rates inherit descriptive room
  and discount context, never amounts or a sibling rate's link.
- Source discount remarks and inclusions are shown, with `has_discount` when a
  promotion is reported. Missing eligibility/room/tax information stays unknown.
  The redirection dialog repeats dates, occupancy, amount and offer conditions.
  A generic Google search explicitly does not preserve the quote. Expired quotes
  cannot be launched from an already-open quote confirmation dialog.

## Missing property links

Flutter calls `POST /api/v1/provider-links/resolve` only when a tapped provider
has no property link. The request includes the confirmed hotel ID/name, provider,
dates and occupancy. The backend uses the catalogue identity, not a client-supplied
destination URL. Known mappings need no network request. Otherwise one SerpApi
`google` search looks for the hotel on the selected provider's domain. Only an
unambiguous property page with matching name and geographic evidence is returned.
The lookup supports only Agoda, Booking.com and Trip.com; it does not create an
OTA partnership.

`provider_property_links` caches matched property pages for 30 days and a missing
match for one hour. Stay parameters are appended afresh each time (including Agoda's
`los` number of nights). This optional first-time lookup uses an additional SerpApi
search credit. It does not run automatically for every provider on every comparison.

If the lookup is unavailable or ambiguous, the confirmation dialog offers a
site-restricted Google search retaining the hotel name instead of opening an empty
provider homepage. Google search is explicitly separate from a property/booking
link; dates and guests must be entered again. The native Google app is used if
available, otherwise the device browser. Provider links still use the existing
HTTPS allow-list and external-app launcher.

## SQLite cache and API usage

`serpapi_rate_cache` stores only normalized genuine quotes, not generated prices.
Its version-4 key includes hotel identity, stay dates, adults, rooms and currency.
Budget and preference edits are applied to the cached genuine quotes, rather
than spending another search credit. The default lifetime is 15 minutes from
the source retrieval time. Repeated requests reuse this result and are labelled **cached**, retaining
the original timestamp. Expired prices are not served after a network failure.
Flutter also hides expired cards. Identical concurrent requests share one lookup
within a backend process.

The refresh icon sends `force_refresh=true` to recheck a quote older than 60
seconds; ordinary visits still use the 15-minute cache. Repeated refresh taps
within that minute reuse the newly fetched quote, with its original timestamp.
An upstream refresh failure returns an error instead of relabelling old prices
as fresh. Empty results retain their existing maximum 60-second cache.

`serpapi_property_tokens` stores verified property IDs for up to 30 days so later
stay-date requests can skip the initial search; every returned detail is still
checked for identity. API keys are never stored in either cache table or responses.
Fresh network lookups use `no_cache=true`; local reuse controls calls without
misrepresenting older upstream results as newly retrieved.

An initial lookup may cost two searches (search plus detail); a verified token
normally needs one. Thirty hotels therefore do not necessarily mean thirty API
credits. Check the current account allowance, errors and billing in SerpApi.
There is no automatic bulk prefetch. If a stored property token returns an
invalid reference or a different property, one bounded rediscovery by name and
address is allowed. This can consume up to two additional searches; authentication,
quota and network failures do not trigger repeated paid retries.

Direct `/provider-search` requests are no longer restricted to catalogue-only
hotels. If a new hotel name uniquely matches Google Places, its identity is
saved through the existing catalogue flow and used for the real price lookup.
Ambiguous brands or destinations still require hotel confirmation. Neither a
missing identity nor an absent provider rate is replaced with another hotel's price.

## Missing-price recovery

The price section includes its selected dates/occupancy and a refresh control.
Changing dates, guests or rooms clears the old quotes. Selected preferences are
retained, and unverified preferences are disclosed beside each affected rate.
When availability, quota, authentication, identity matching or connectivity
prevents a quote, links to the three supported providers remain available with a reason.

Source failures and missing matches are now displayed directly above the provider
links, not hidden below the initial generic message. A Change dates action opens
the existing date selector without silently changing the requested stay. An
expired quote explicitly asks for refresh. A verified property with no price
rows is labelled as missing source availability, not assumed to be sold out.
Empty results are cached for at most 60 seconds to prevent repeated refreshes
from spending another search credit immediately.

`price_lookup_identities` keeps the current mapped lookup identity for up to
24 hours; expired entries are purged during access. This avoids repeated identity
requests when changing preferences. Rate freshness remains a separate 15-minute
limit. The original catalogue record is not overwritten. As with other stored
provider data, review source terms before production deployment.

No implementation can guarantee a genuine quote for every hotel, provider and
date: listings, inventory and upstream API coverage differ. Multi-room rates
remain explicitly unavailable through this one-room adapter; they are not
estimated by multiplying a one-room price.

## Verification status

Automated HTTP contract tests cover normalization, nested rates, identity mismatch,
currency/stay mismatch, cache reuse/expiry, concurrency, authentication, timeout,
safe links and missing providers. Test prices exist only in test fixtures.
On 12 November 2026, the local running API returned real Booking.com, Agoda and
Trip.com quotes for J Hotel, Shanghai Tower for 13-14 November (two adults, one
room), including with Clean rooms and Non-smoking selected. The response clearly
marked those preferences unverified. Removing the preferences reused the cached
quotes, and setting a MYR100 nightly limit correctly excluded the higher rates.
The returned amounts were also checked against the original SerpApi search
record. A separate live lookup returned all three provider rates for Shangri-La
Kuala Lumpur. This verifies these requests, not universal hotel/date availability.
The full local regression suites passed: 181 backend tests and 86 Flutter tests;
Flutter analysis reported no issues.

Further same-day regression: The Smokehouse Hotel & Restaurant was rejected
because Google Hotels uses its longer current listing name. Refreshing the exact
mapped identity restored observed nightly quotes of MYR441 (Booking.com), MYR395
(Agoda) and MYR455 (Trip.com) for the same 13-14 November stay. Camellia Budget
Hotel resolved to the current Camlodge Budget Hotel listing, but that listing and
Hotel Titiwangsa returned no Google Hotels price rows for those dates. No price
was fabricated, copied from a neighbour, or silently taken from different dates.
After this correction, 188 backend tests and 88 Flutter tests passed, with no
Flutter analysis issues. Regression checks include current-name resolution without
depending on photo loading, closed properties, empty rate responses, lookup-error
visibility, date selection and preservation of existing provider links.

Sources: [Google Hotels API](https://serpapi.com/google-hotels-api),
[property details schema](https://serpapi.com/google-hotels-property-details),
[pricing](https://serpapi.com/pricing).

### Quote/link consistency check (12 November 2026)

Fixed cross-row price/link pairing and preserved nested promotion/inclusion
context. Regression verification: 199 backend tests, 92 Flutter tests, and clean
Flutter analysis. Tests cover exact promotion URL preservation, inherited-link
disclosure, conflicting dates/guests, explicit refresh, and expiry during the
redirection dialog.

One live request for Hotel De'la Ferns Cameron Highlands, 13-14 November 2026,
two adults and one room, returned Booking.com MYR398, Agoda MYR307 and Trip.com
MYR434. Each amount and its own destination URL matched the same row in the
original SerpApi archive. These rows did not state tax inclusion or room type;
the app keeps both unknown. This checks source consistency, not final OTA
checkout totals or eligibility for personalized discounts. No reservation or
payment was made.
