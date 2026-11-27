# herewego Backend: Weeks 1-5

This FastAPI service is the credential-safe boundary between the Flutter app,
Google Cloud Vision, Google Places, and controlled prototype data. Text search
uses RapidFuzz and Levenshtein similarity. Image search uses Cloud Vision text,
landmark coordinates, logos, and Web Detection evidence to establish location
before choosing local catalogue or global Google Places candidates.

The local catalogue is stored in `app/data/herewego.db`. It contains the five
original controlled records and a 100-hotel Malaysian search fixture generated
from traceable OpenStreetMap data. Pandas prepares these records from CSV
sources rather than editing them inside an API route. Runtime discoveries and
query mappings remain in separate tables. See
`docs/data/catalogue-preparation.md` for the complete preparation and DB Browser
inspection process. See
`docs/search/text-search-and-places.md` for the matching formula, adapter flow,
test cases, and optional Google configuration.

## Folder guide

| Path | Why it is useful to a developer |
| --- | --- |
| `app/` | Runtime FastAPI source; see [`app/README.md`](app/README.md) for the layer map |
| `tests/` | API, data, and external-adapter regression tests grouped by concern |
| `docs/` | Detailed data, text-search, Places, and Cloud Vision implementation notes |
| `evaluation/` | Controlled Week 4 ranking evidence and the Week 5 Malaysian 100-hotel verification set |
| `scripts/` | Repeatable dataset preparation, startup, and ranking-evaluation utilities |
| `postman/` | Importable requests for testing the API separately from Flutter |
| `pyproject.toml` | Python package metadata, runtime dependencies, and pytest configuration |
| `.env.example` | Safe template for local runtime settings; never place a real secret in Git |

The developer indexes in `app/`, `tests/`, `docs/`, `evaluation/`, `scripts/`,
and `postman/` explain the purpose of the files in each area.

## Implemented routes

- `GET /health`: confirms service and data-mode status.
- `POST /api/v1/search/text`: validates a query, applies stay-quality filters,
  tolerates minor spelling mistakes, resolves aliases and location clues, and
  returns ranked hotel candidates with place-source metadata. A confident
  SQLite match is returned immediately. The 100-hotel Malaysian fixture is
  therefore searchable without a Google Places request. Other unresolved
  queries may use the configured Places adapter.
- `POST /api/v1/search/image`: validates a base64-encoded JPEG, PNG, or WebP
  image, calls Google Cloud Vision, resolves country or landmark context, and
  returns ranked hotel candidates with traceable recognition evidence. Foreign
  location evidence prevents Malaysia-only catalogue results.
- `POST /api/v1/candidates`: returns controlled top-three visual candidates for
  camera and gallery workflow testing.
- `GET /api/v1/provider-offers/{hotel_id}`: returns the strict `ProviderOffer`
  contract using clearly marked mock rows from SQLite.
- `POST /api/v1/provider-offers/{hotel_id}/search` compares partner offers for
  a dated stay for 1–4 adults in the Malaysia point of sale, in MYR. Booking.com
  supports the requested room count. The Agoda and Trip adapters suppress
  multi-room prices until their occupancy contracts are implemented.
  The Flutter overview passes the confirmed hotel ID and the selected preferences.
- `GET /api/v1/hotels/{place_id}/dashboard` returns Places identity, coordinates,
  rating, attributed reviews, dated provider links and normalized available rates.
  See [dashboard and safe links](docs/providers/dashboard-and-safe-links.md).
- `GET /docs`: FastAPI Swagger UI in development and test environments.

## Local setup

The machine has Python 3.13 at `/opt/anaconda3/bin/python3.13`, which satisfies
the project's Python 3.10 or newer requirement.

```bash
cd "/path/to/AI-Powered-Mobile-Hotel-Aggregator-Booking/backend"
/opt/anaconda3/bin/python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
python scripts/prepare_dataset.py
python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Open Swagger UI at `http://127.0.0.1:8000/docs`. The Android emulator reaches
the same server through `http://10.0.2.2:8000`.

After the first setup, the safer one-command startup checks Google Cloud
credentials before starting the server:

```bash
./scripts/start_local_backend.sh
```

## Flutter connection modes

Backend mode is the Flutter default because search caching and Cloud Vision
both use FastAPI:

```bash
flutter run
```

Camera and gallery search always require this FastAPI service because the image
must pass through the protected backend before Google Cloud Vision analyzes it.
The app shows a clear configuration or connection error when that service is
not available.

To exercise the FastAPI boundary, start this service and run Flutter with:

```bash
flutter run \
  --dart-define=HEREWEGO_API_MODE=remote
```

The Android emulator reaches FastAPI through the default
`http://10.0.2.2:8000`. Use `HEREWEGO_API_BASE_URL` to override it for a
physical device, macOS, or web target.

## Mock and live boundaries

`HEREWEGO_DATA_MODE=mock` identifies the controlled catalogue/testing mode;
it never enables sample prices in public offer endpoints.
`HEREWEGO_PLACES_MODE=mock` uses the deterministic local place-search adapter.
These independent settings prevent a place lookup from being confused with
live price or availability data.

To use Google Places Text Search (New), enable `places.googleapis.com`, create
a local `.env` file and set:

```dotenv
HEREWEGO_PLACES_MODE=google
```

The backend uses Application Default Credentials when the API-key setting is
empty. A restricted server-side API key can instead be supplied through
`HEREWEGO_GOOGLE_PLACES_API_KEY`; it is never compiled into Flutter. Places is
a pay-as-you-go Google Maps Platform service. The local-first lookup and
persistent query cache avoid repeating the same external search.

### Live availability and filters

For cross-platform prices without direct OTA partner credentials, use
`HEREWEGO_HOTEL_RATES_SOURCE=serpapi` and set `HEREWEGO_SERPAPI_API_KEY` on the
backend. This reads real Google Hotels quotes for Agoda, Booking.com and Trip.com
when returned, verifies the property/stay, and caches them in SQLite for 15 minutes.
The app labels the source and cached status. No generated rates are substituted.
See [SerpApi setup, cache rules and limitations](docs/providers/serpapi-google-hotels.md).
One room is supported; unsupported stay-quality preferences are disclosed, not
silently treated as satisfied. A missing key still means no in-app prices.

The hotel overview automatically checks live rates. Change the stay dates,
adults, rooms or filters, then tap **Check offers** to refresh. There is no sample
price mode or generated-price fallback. Missing live access produces an
unavailable message and a provider website link, never a substitute amount.
From Discovery, type a hotel name and tap **Search providers** to check all three
at once. The app calls `POST /api/v1/provider-search` with `query`, `checkin`,
`checkout`, `adults`, `rooms`, `filters` and `source=live`. A unique name or
short name such as "Hilton KL" resolves to a catalogue hotel. Ambiguous names and
unknown properties return search links without quoting a rate.
Sunway Resort, Grand Hyatt KL, Traders KL, Hilton KL and Aloft KL have direct
property links on all three sites. Allowed live partner-issued URLs take priority.
All links carry dates, adults and rooms. An unmapped property gets an official
provider search page with encoded hotel name/address. Public search pages may
ignore prefills and do not verify availability or stay filters. The user confirms
the destination in a disclosure dialog before Android opens the provider app or
browser. Non-allow-listed URLs fall back to a safe property/search link.

With `HEREWEGO_HOTEL_RATES_SOURCE=partner`, the source contacts only partners with credentials and a verified numeric
ID for the confirmed hotel. Enter those independently in the serving backend's
private `.env` using the settings in `.env.example`, then restart FastAPI.
Map local IDs to each partner's approved inventory in
`HEREWEGO_PROVIDER_HOTEL_IDS`. An unmapped property, an unconfigured account,
a provider error, and a search with no qualifying offer have distinct responses.
Live prices are retrieved on demand. Each card identifies its fee basis.

| Provider | Setup | Filters checked by this integration |
| --- | --- | --- |
| [Booking.com Demand 3.2](https://developers.booking.com/demand/docs/accommodations/v3.2/filter-sorting) | Approved live managed-affiliate ID and token. Sandbox prices are suppressed. | Price limit, plus property-level non-smoking rooms, family rooms and free Wi-Fi when their facility IDs are configured from the partner constants feed. A property facility does not guarantee allocation of a specific room. |
| [Agoda Affiliate Lite](https://partners.agoda.com/Content/Documents/AffiliateLiteApi/Affiliate_Lite_API_V2.0.pdf) | Site ID, key and the approved HTTPS endpoint. | Free Wi-Fi on the returned offer and a cap on the returned daily rate excluding taxes and fees. |
| [Trip.com Hotel Availability](https://apidoc.trip.com/apidoc) | Alliance ID, SID, iCode and user key. | Room-specific non-smoking status, free Wi-Fi and a cap on the nightly rate including taxes and fees. |

The price limit applies to each provider's displayed average nightly rate.
Cleanliness, quietness and safety currently have no verified filter in these
connectors. Selecting an unsupported preference labels that provider unverified
and suppresses its price. Test fixtures remain usable by automated tests but
are not served by the app. See [live-only pricing and CP1 alignment](docs/providers/live-only-pricing.md).

Camera identification uses Google Cloud Vision through Application Default
Credentials (ADC). Enable the Vision API in the selected Google Cloud project,
then authenticate locally with:

```bash
gcloud auth application-default login
gcloud services enable vision.googleapis.com places.googleapis.com
```

Alternatively, set `GOOGLE_APPLICATION_CREDENTIALS` to a service-account JSON
file stored outside the repository. A deployed Google Cloud service should use
an attached service account instead of a downloaded key file. Images are
processed in memory and are not written to the herewego database or filesystem.
The app and pilot-study privacy notice must still disclose that selected images
are transmitted to Google Cloud Vision.

Secrets belong in a local `.env` file based on `.env.example`, or in a managed
secret store. The `.env` file is ignored by Git. API responses, Swagger, and
Flutter models never include third-party credentials.

The complete camera flow and its limitations are documented in
`docs/vision/cloud-vision-image-search.md`.

## Reproducible local data preparation

Run `python scripts/prepare_dataset.py` after changing a raw CSV file. The
script standardizes text, merges repeated hotel IDs, removes repeated provider
rows, validates numeric and URL fields, writes SQLite and JSON outputs, and
records its counts in `app/data/cleaning_report.json`. Existing valid runtime
discovery and query-cache rows are migrated into the rebuilt database. Do not
manually correct the generated catalogue; update the raw fixture and rerun the
script instead.

## Controlled Week 4 ranking evidence

Run the disclosed text and simulated Cloud Vision clue cases with:

```bash
python scripts/evaluate_candidate_ranking.py
```

The command writes `evaluation/results/week4_candidate_ranking.json`. It tests
canonical names, aliases, misspellings, filter combinations, OCR character
errors, split signboard lines, and same-brand location disambiguation without a
live Google request. See `evaluation/README.md` for the file map and the
important distinction between this internal readiness evidence and the later
Objective 1 comparison against three existing platforms.

## Week 5 Malaysian 100-hotel verification

Generate the persistent local fixture, rebuild SQLite, and run every hotel
through the real FastAPI text-search route twice:

```bash
python scripts/prepare_malaysia_hotel_fixture.py
python scripts/prepare_dataset.py
python scripts/evaluate_malaysia_100_hotels.py
```

The fixture contains 70 hotels from Peninsular Malaysia, 15 from Sarawak, and
15 from Sabah and Labuan. Its source records are retained in
`evaluation/fixtures/malaysia_hotels_osm_raw.json`, and the generated result is
written to `evaluation/results/week5_malaysia_100_hotels.json`. The evaluation
must produce the correct hotel at rank one on both passes and zero Google
Places fallback calls. These exact-name controlled results verify local storage
and repeated-search efficiency; they are not the final cross-platform Objective
1 accuracy comparison.

The 100 records are derived from OpenStreetMap under the ODbL. They deliberately
use neutral image placeholders because no licensed local hotel photos are
included. Google Places content must not be copied into this permanent fixture;
long-term integrations should retain cache-exempt place IDs and follow the
current Google Maps Platform storage and attribution requirements.

## Postman and tests

Import `postman/herewego_Weeks_1_3.postman_collection.json` and
`postman/herewego_Local.postman_environment.json` into Postman.

Run the automated API checks with:

```bash
pytest
```
