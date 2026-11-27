# Dashboard and Safe Provider Links

## File map

| File | Responsibility |
| --- | --- |
| `app/services/booking_links.py` | Validates stay inputs and exact OTA hosts, then URL-encodes booking links. No network calls or API keys. |
| `app/services/places.py` | Retrieves Google Places details and up to five attributed reviews using backend credentials. |
| `app/services/provider_offers.py` | Queries approved partner accounts independently and carries source tax information. |
| `app/services/dashboard.py` | Combines identity and quotes, performs decimal price calculations, and produces partial fallbacks. |
| `app/schemas/dashboard.py` | Defines the response contract shown in Swagger. |
| `mobile_app/lib/core/security/provider_url_validator.dart` | Rejects unauthorized, misleading or non-HTTPS redirect destinations. |
| `mobile_app/lib/core/navigation/safe_external_redirection.dart` | Shows the disclosure and launches only after explicit confirmation. |

## Booking link generator

```python
from app.services.booking_links import build_booking_links

links = build_booking_links(
    hotel_name="Hilton Kuala Lumpur",
    address="KL Sentral, Kuala Lumpur",
    adults=2,
    rooms=1,
    direct_property_urls={
        "booking": "https://www.booking.com/hotel/my/hilton-kuala-lumpur.html"
    },
)
```

The returned dictionary contains `booking`, `agoda`, and `trip`. Optional dates
must use `YYYY-MM-DD`. Check-in defaults to tomorrow in Asia/Kuala_Lumpur.
Checkout defaults to one day after the resolved check-in. Invalid dates,
zero guests, rooms exceeding adults, and stays over 90 nights are rejected.
The pure generator accepts up to 30 adults. The current offer adapters and
dashboard accept 1-4 adults, with at least one adult per room.

| Provider | Stay query parameters | Unmapped property fallback |
| --- | --- | --- |
| Booking.com | `checkin`, `checkout`, `group_adults`, `no_rooms` | `/searchresults.html?ss=<hotel name and address>` |
| Agoda | `checkIn`, `checkOut`, `adults`, `rooms` | `/search?textToSearch=<hotel name and address>` |
| Trip.com | `checkin`, `checkout`, `adult`, `crn` | `/hotels/list?keyword=<hotel name and address>` |

Supplied property URLs take priority. Existing affiliate parameters and
fragments are retained, while duplicate or stale values for the four stay
parameters are replaced. A safe live offer URL takes priority over a catalogue
link. Invalid server-configured property URLs fall back to an official search
page. No Google search or arbitrary subdomain is permitted in the mobile flow.

Search-page parameters are best-effort public website prefill conventions,
not a contracted availability API. Providers may ignore keyword or occupancy
prefills or change their public routes. Always verify the selected property,
dates, room count, guests and final charges on the provider. A mapped property
link is more reliable than an unmapped search link. Generating a URL alone does
not establish a live price or reserve a room.

## Dashboard endpoint

```text
GET /api/v1/hotels/{place_id}/dashboard
    ?checkin=YYYY-MM-DD&checkout=YYYY-MM-DD&adults=2&rooms=1
```

All query parameters are optional. The path accepts a Google Place ID, or a
known local hotel ID. A curated local ID needs a verified
`HEREWEGO_GOOGLE_HOTEL_PLACE_IDS` mapping for live Google details. Discovered
hotel records already retain their Google Place IDs. Hotel names are never
used to guess cross-provider identity.

The top-level fields are `status`, `hotel`, `stay`, `reviews`, `providers`,
`warnings`, and `booking_notice`. Each of the three provider rows includes its
status, detail, safe redirect URL, link kind and nullable normalized price.

- `hotel` identifies the source as `google_places` or `local_catalog`. Only a
  fresh Places response receives a retrieval timestamp and live coordinates.
- `reviews.items` preserves text, original text/language, rating, author name,
  author link, publication time and review link. The returned review count is
  separate from the place's total user rating count. It is not an ABSA score.
- `price.nightly_all_rooms` and `nightly_per_room` use a common MYR/night basis.
  `displayed_stay_amount` preserves the original stay total when supplied,
  avoiding errors from multiplying a rounded nightly value.
- `total_including_taxes` is null when taxes are excluded or their treatment
  is unknown. No tax percentage, discount, amenity or live price is invented.
  Different room categories, cancellation rules and tax bases still require
  confirmation, so the endpoint does not declare an absolute cheapest provider.
- `price.source` is always `live`. Every public price endpoint rejects sample
  requests and suppresses test/sandbox quotes. No stored or generated sample
  price is substituted when a live provider fails.
- Agoda and Trip multi-room quotes return `unverified`, with a dated external
  link. A single-room quote is never multiplied to claim multi-room availability.

Keep `HEREWEGO_PLACES_MODE=google` and valid Google credentials on the backend.
Configure approved OTA accounts using `.env.example`. Set
`HEREWEGO_PROVIDER_HOTEL_IDS` and optional `HEREWEGO_PROVIDER_PROPERTY_URLS`
using a verified local ID or Google Place ID as the outer key. Google Place
IDs and OTA property IDs are independent identifiers.

Google details are bounded by the configured timeout including authentication.
Provider calls run concurrently with independent eight-second deadlines and
HTTP timeouts. A provider failure preserves other providers' results. Google
failure uses known local identity with warnings and no invented reviews. If
identity cannot be resolved, `status=unavailable`, `hotel=null`, and the three
provider rows have no price or redirect. Invalid inputs return HTTP 422.
Partial availability is represented by the JSON status in an HTTP 200 response.

The endpoint sets `Cache-Control: no-store` and does not persist retrieved
reviews or quotes. Places review fields can incur a higher billing tier.
Display Google and review-author attributions when integrating this response
into a review screen. The endpoint itself does not add a new Flutter review UI.

## Android redirection

Each provider card calls `showSafeRedirectionDialog(context, providerName,
hotelName, redirectUrl)`. Cancel and system Back close the dialog without
launching anything. Open website calls `launchUrl` with
`LaunchMode.externalApplication`. Android decides whether a verified installed
provider app or the browser handles the HTTPS link. App installation alone does
not guarantee native handling; supported App Links and user defaults matter.
No custom `intent://` scheme, broad package visibility permission, or embedded
payment page is used. The manifest declares a browsable HTTPS VIEW query.

The exact allowed hosts are `agoda.com`, `www.agoda.com`, `booking.com`,
`www.booking.com`, `trip.com`, and `www.trip.com`. Credentials in URLs,
nonstandard ports, suffix lookalikes, encoded authorities, backslashes,
control characters and mismatched provider labels are rejected. This is a
specific defensive control, not a claim of full OWASP MASVS certification.
Once an external application opens, its subsequent navigation is outside the
prototype's control.

The mobile hotel screen also shows a **Provider websites** section before the
rate controls. These links are available immediately and remain usable when the
rate service fails. Booking.com, Agoda and Trip.com use a validated property URL
from the current response when available, or a client-generated search fallback
with the selected stay. Changing the stay clears old quotes and regenerates the
fallback URLs, without hiding website access.

The comparison, property-link lookup and mobile redirect allow-list support only
Booking.com, Agoda and Trip.com. The confirmation message explains that booking
and payment take place on the selected provider's platform.

## Verification and primary references

See [live-only pricing and CP1 alignment](live-only-pricing.md) for the current
policy and the approved-access requirements. Automated HTTP fixtures test
adapter logic only; they are never exposed as real customer offers.

Backend regression tests cover URL encoding/defaults, malicious hostnames,
duplicate query fields, Google/OTA contracts, unavailable credentials, timeouts,
local fallbacks, attributed reviews, decimal arithmetic and occupancy rules.
Flutter tests cover all eight mobile hosts, blocked links, consent, cancellation,
external-launch failures and provider-card integration. These are mocked API
tests and do not prove live partner account access or every provider site's
interpretation of public URL parameters.

- [Google Place Details fields and reviews](https://developers.google.com/maps/documentation/places/web-service/place-details)
- [Google Places attribution and storage policies](https://developers.google.com/maps/documentation/places/web-service/policies)
- [Flutter url_launcher setup and Android queries](https://pub.dev/packages/url_launcher)
- [Android App Links handling](https://developer.android.com/training/app-links)
