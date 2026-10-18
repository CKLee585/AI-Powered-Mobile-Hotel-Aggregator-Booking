# herewego Backend: Weeks 1-3

This FastAPI service is the credential-safe boundary between the Flutter app,
Google Cloud Vision, Google Places, and controlled prototype data. Text search
uses RapidFuzz and Levenshtein similarity. Image search uses Cloud Vision text,
landmark, and logo evidence before applying the same catalogue ranking and
disambiguation rules.

The Week 2 catalogue is stored in `app/data/herewego.db`. It is generated from
controlled CSV fixtures by a Pandas cleaning script, rather than edited inside
the API route. See `docs/data/catalogue-preparation.md` for the complete
preparation and DB Browser inspection process. See
`docs/search/text-search-and-places.md` for the matching formula, adapter flow,
test cases, and optional Google configuration.

## Folder guide

| Path | Why it is useful to a developer |
| --- | --- |
| `app/` | Runtime FastAPI source; see [`app/README.md`](app/README.md) for the layer map |
| `tests/` | API, data, and external-adapter regression tests grouped by concern |
| `docs/` | Detailed data, text-search, Places, and Cloud Vision implementation notes |
| `scripts/` | Repeatable project utilities, currently the dataset preparation pipeline |
| `postman/` | Importable requests for testing the API separately from Flutter |
| `pyproject.toml` | Python package metadata, runtime dependencies, and pytest configuration |
| `.env.example` | Safe template for local runtime settings; never place a real secret in Git |

The developer indexes in `app/`, `tests/`, `docs/`, `scripts/`, and `postman/`
explain the purpose of the files in each area.

## Implemented routes

- `GET /health`: confirms service and data-mode status.
- `POST /api/v1/search/text`: validates a query, applies stay-quality filters,
  tolerates minor spelling mistakes, resolves aliases and location clues, and
  returns ranked hotel candidates with place-source metadata. A confident
  SQLite match is returned immediately. Otherwise, live Google Places results
  are saved to the discovery cache and reused by later identical searches.
- `POST /api/v1/search/image`: validates a base64-encoded JPEG, PNG, or WebP
  image, calls Google Cloud Vision, and returns ranked hotel candidates with
  traceable recognition evidence.
- `POST /api/v1/candidates`: returns controlled top-three visual candidates for
  camera and gallery workflow testing.
- `GET /api/v1/provider-offers/{hotel_id}`: returns the strict `ProviderOffer`
  contract using clearly marked mock rows from SQLite.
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

Standalone catalogue mode remains the Flutter default for text search:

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

`HEREWEGO_DATA_MODE=mock` loads controlled provider offers from SQLite.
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
persistent query cache avoid repeating the same external search. Provider
offers remain mock until a separate, authorized provider integration is
implemented.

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

## Reproducible Week 2 data preparation

Run `python scripts/prepare_dataset.py` after changing either raw CSV file. The
script standardizes text, merges repeated hotel IDs, removes repeated provider
rows, validates numeric and URL fields, writes SQLite and JSON outputs, and
records its counts in `app/data/cleaning_report.json`. Do not manually correct
the generated database; update the raw fixture and rerun the script instead.

## Postman and tests

Import `postman/herewego_Weeks_1_3.postman_collection.json` and
`postman/herewego_Local.postman_environment.json` into Postman.

Run the automated API checks with:

```bash
pytest
```
