# Live-only prices and CP1 alignment

Reviewed against `LEECHUNKIT_22070593_proposal-2.pdf`, especially Table 1.1,
Sections 1.3, 3.6.2 and 3.7, and Figure 3.20. The user's current live-only
requirement overrides the proposal's optional controlled-price testing mode
for the running application. The proposal PDF was not edited.

## What the application must do

- Identify and confirm the hotel before comparing offers for that property.
- Compare provider-specific quotes for the same dates and occupancy, either from
  the direct partner adapters or Google Hotels via SerpApi.
- Display the returned currency, nightly price basis, fee note, source and
  retrieval timestamp. Preserve a returned full-stay amount to avoid rounding loss.
- Keep unknown fees unknown. Do not invent taxes, discounts or platform prices.
- Sort genuine MYR offers by their displayed nightly amount. Tied prices stay
  tied. A provider is never forced to win or forced to have a different amount.
- Explain that different room categories, tax treatment, meal plans and
  cancellation terms prevent a claim of the cheapest equivalent final booking.
- Let the user open the selected provider through the existing confirmation
  dialog and HTTPS allow-list. Booking and payment remain external.

## Price-source setup

The requested SerpApi integration now provides an alternative to direct OTA
accounts. Configure `HEREWEGO_HOTEL_RATES_SOURCE=serpapi` and a private
`HEREWEGO_SERPAPI_API_KEY`. See [setup and validation](serpapi-google-hotels.md).
It returns only observed quotes, with hotel/stay checks, original retrieval times
and a short SQLite cache. Cached observations are not labelled newly fetched.
A successful live lookup still needs a configured SerpApi key; fixture tests do
not establish live account access. The SerpApi endpoint URL is not a credential.

### Direct partner option

On 10 November 2026, inspection of the serving backend found no configured
Booking.com, Agoda or Trip.com credentials, and zero verified provider hotel-ID
mappings. No successful live OTA price retrieval has therefore been demonstrated.
The adapter tests use intercepted HTTP fixtures, not partner accounts.

A Google Cloud Vision/Places account identifies properties and provides place
information; it does not authorize access to these OTA hotel-rate APIs.
Website/deep links also do not return an in-app price feed. Only Agoda,
Booking.com and Trip.com are supported providers.

To use the alternative direct-partner mode, obtain approved live access and
permission for the intended comparison use. Configure the serving backend:

| Provider | Required access/settings |
| --- | --- |
| Booking.com | Live Demand API token, affiliate ID, `HEREWEGO_BOOKING_SANDBOX=false` |
| Agoda | Approved affiliate API endpoint, site ID and key |
| Trip.com | Approved availability service, alliance ID, SID, iCode and user key |
| All three | Verified numeric inventory IDs in `HEREWEGO_PROVIDER_HOTEL_IDS` for the same confirmed hotel; optional trusted property URLs |

Use `.env.example` for exact setting names. Keep credentials on the backend and
out of source control. Do not substitute guessed IDs or repurpose Google IDs.
Restart the backend, request the same stay from all providers, and check actual
prices, taxes, occupancy and property identity against the authorized response.
Provider approval and live-response validation cannot be replaced by unit tests.

## Failure policy

Public searches accept only `source=live` (also the default). The old undated
GET offer route returns 410 for known hotels with directions to the dated POST
route. Catalogue mock mode does not enable prices. Sandbox configuration,
missing credentials, unmapped hotels, unsupported filters, API timeouts and
no availability yield a null offer with a specific explanation and safe link.
All successful price-search responses use `Cache-Control: no-store`.

The mobile parser also hides offers without genuine provenance or a retrieval
timestamp, including sample payloads from an older server. Saved development
datasets remain on disk for reproducible tests; public routes do not serve their
prices. The synthetic price-generation service has been removed.
SerpApi cache entries additionally require an unexpired expiry timestamp and
retain the original source time; neither cache hits nor failed refreshes invent prices.

## Remaining CP1 implementation gaps

This pricing change is not a claim that all CP1 objectives are complete:

- O1 text/image search and candidate confirmation exist, but the required
  three-percentage-point comparison against three external platforms still needs
  its defined evaluation evidence.
- O2's fine-tuned DistilBERT classifier, evidence-validated summarizer and Flutter
  review intelligence/evidence interface are not implemented in this checkout.
  The Places reviews endpoint alone is not aspect-based sentiment analysis and
  does not establish macro-F1 >= 0.75.
- O3 still requires the planned integrated response-time, selected MASVS and
  adult-traveler SUS evaluations. Unit/widget tests do not establish SUS >= 70.
- Cleanliness, quietness and safety filters do not yet have verified OTA
  evidence in these adapters. They must not be silently claimed as satisfied.
- The overview still needs the proposal's full review, saved/history and
  verified sustainability experiences; never fabricate badges or review metrics.

## Primary API references

- [Booking.com access prerequisites](https://developers.booking.com/demand/docs/getting-started/prerequisites)
- [Agoda Affiliate Lite contract](https://partners.agoda.com/Content/Documents/AffiliateLiteApi/Affiliate_Lite_API_V2.0.pdf)
- [Trip.com API documentation](https://apidoc.trip.com/apidoc)
- [Google Places response fields](https://developers.google.com/maps/documentation/places/web-service/reference/rest/v1/places)
