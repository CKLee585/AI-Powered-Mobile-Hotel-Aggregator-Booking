# herewego Developer Guide

`herewego` is an Android hotel decision-support prototype. It helps a user
search for a hotel, identify a hotel from an image, review ranked candidates,
and inspect evidence before leaving for an external booking provider. It does
not process bookings, payments, cancellations, or refunds.

## System flow

```text
Flutter Android app
  -> FastAPI security and orchestration boundary
     -> local SQLite catalogue and RapidFuzz ranking
     -> Google Places adapter for optional place enrichment
     -> Google Cloud Vision for text, landmark, logo, and Web evidence
```

The Flutter app never stores Google credentials. Image recognition is sent to
the FastAPI backend, which calls Google Cloud Vision and returns only the
recognition evidence and ranked hotel candidates needed by the app.

## Repository map

| Folder | Why it exists | Start here |
| --- | --- | --- |
| `mobile_app/` | Flutter mobile client, Android configuration, UI, and client tests | [`mobile_app/README.md`](mobile_app/README.md) |
| `backend/` | FastAPI endpoints, ranking logic, Google adapters, datasets, and API tests | [`backend/README.md`](backend/README.md) |
| `artifacts/` | Screenshots kept as visual development and verification evidence | [`artifacts/README.md`](artifacts/README.md) |
| `releases/` | Installable APK outputs, separated into current and archived versions | [`releases/README.md`](releases/README.md) |
| `.vscode/` | Shared editor settings that hide generated files from the Explorer | `.vscode/settings.json` |

## Where a developer should make a change

| Development task | Main location |
| --- | --- |
| Change a Flutter screen or interaction | `mobile_app/lib/features/<feature>/presentation/` |
| Change a Flutter data source or HTTP call | `mobile_app/lib/features/<feature>/data/` |
| Change a shared model or repository contract | `mobile_app/lib/features/<feature>/domain/` |
| Change API address or mock/remote mode | `mobile_app/lib/core/config/app_config.dart` |
| Change API request or response validation | `backend/app/schemas/` |
| Add or modify an API endpoint | `backend/app/api/v1/router.py` |
| Change hotel ranking or matching | `backend/app/services/ranking.py` |
| Change Google Cloud Vision handling | `backend/app/services/vision.py` |
| Change Google Places handling | `backend/app/services/places.py` |
| Change curated hotel or offer records | `backend/app/data/raw/`, then run `backend/scripts/prepare_dataset.py` |
| Regenerate and test the Malaysian 100-hotel local fixture | `backend/scripts/prepare_malaysia_hotel_fixture.py`, then `backend/scripts/evaluate_malaysia_100_hotels.py` |
| Add a Flutter regression test | `mobile_app/test/<feature>/` |
| Add a backend regression test | `backend/tests/<area>/` |

## Quick start

Start the backend first when testing camera or gallery recognition:

```bash
./backend/scripts/start_local_backend.sh
```

In a second terminal, start the Flutter app:

```bash
cd mobile_app
flutter pub get
flutter run
```

Text search uses the controlled local catalogue by default. Camera and gallery
search always use the backend because Google Cloud credentials must remain
outside the mobile application. Detailed setup is provided in the two module
READMEs linked above.

The local catalogue includes a traceable 100-hotel Malaysian fixture for
repeat-search testing. Running
`backend/scripts/evaluate_malaysia_100_hotels.py` verifies all records twice
through the FastAPI route and confirms that this controlled test does not call
Google Places. Google Cloud Vision is still used, and may incur cost, when a
user submits a new camera or gallery image.

## Oxion AI coding assistant

Oxion AI is configured for Kilo Code through [`.kilo/kilo.json`](.kilo/kilo.json).
It is a development assistant for reading and editing this repository; it does
not replace Google Cloud Vision in the app's camera and gallery search flow.

To finish the private setup:

1. Revoke any Oxion key that was previously displayed in terminal history, and
   create a replacement key with only `models:read` and `inference` access.
2. Open Kilo Code in VS Code, select **Settings**, then **Providers**.
3. Open **Oxion AI** and enter the replacement API key. Never paste the key into
   this repository, a committed `.env` file, a screenshot, or a chat message.
4. Confirm that the selected model is `Oxion AI / DeepSeek V4 Flash`.
5. Test the connection with a read-only prompt such as: "Read the README and
   summarize the herewego architecture without changing any files."

The project configuration contains only the public Oxion endpoint and model
identifier. Kilo stores the API credential separately from the Git repository.

## Source and generated files

- Edit the CSV files in `backend/app/data/raw/`; do not hand-edit
  `herewego.db`, `hotels.json`, or `cleaning_report.json`.
- Keep API keys and service-account files outside Git. Use `backend/.env` only
  for local non-committed configuration.
- Treat `mobile_app/build/`, `.dart_tool/`, `.venv/`, `__pycache__/`, and test
  caches as generated output. The shared VS Code settings hide them from normal
  browsing.
- Put only demonstrable APK builds in `releases/`; intermediate Flutter build
  output remains under the ignored `mobile_app/build/` folder.
