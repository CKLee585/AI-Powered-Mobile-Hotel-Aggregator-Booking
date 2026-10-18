# herewego CP2 Prototype

Android Flutter prototype for an AI-powered hotel aggregator and
decision-support tool. The app helps a user identify a hotel, confirm ranked
candidates, and later compare provider and review evidence before leaving for
an external booking platform.

The current implementation is the Weeks 1-3 foundation. See
[`docs/setup/flutter-foundation.md`](docs/setup/flutter-foundation.md) for the
implemented workflow, project structure, permissions, and verification steps.
See [`lib/README.md`](lib/README.md) for the source-code map and
[`test/README.md`](test/README.md) for the test organization.

## Folder guide

| Path | Why it is useful to a developer |
| --- | --- |
| `lib/` | Contains the app source, separated into shared core code and feature modules |
| `test/` | Contains automated checks grouped by app, camera, and search behavior |
| `docs/` | Contains setup and implementation notes that do not belong in source comments |
| `android/` | Contains the Android build, manifest, permissions, and native launcher configuration |
| `ios/`, `macos/`, `web/`, `linux/`, `windows/` | Flutter-generated platform scaffolds; Android is the current project target |
| `pubspec.yaml` | Defines the Dart package, app version, dependencies, and Flutter assets |
| `analysis_options.yaml` | Defines static-analysis and lint rules used by `flutter analyze` |

Most product behavior belongs under `lib/features/`. Only place code in a
platform folder when it is genuinely platform-specific, such as an Android
permission or build setting.

## Getting Started

Backend mode is the default because text search, Google Places discovery,
SQLite caching, and camera identification all require FastAPI:

```bash
flutter run
```

Camera and gallery identification now use Google Cloud Vision through FastAPI.
Start the backend and configure Google Cloud Application Default Credentials
before testing image search. The Flutter application never contains a Google
credential.

The equivalent explicit command is:

```bash
flutter run --dart-define=HEREWEGO_API_MODE=remote
```

Remote mode selects the local API address for its runtime automatically:

- Android emulator: `http://10.0.2.2:8000`
- Flutter web or desktop on this Mac: `http://127.0.0.1:8000`

Override the address only when testing on a physical phone or another host:

```bash
flutter run \
  --dart-define=HEREWEGO_API_BASE_URL=http://192.168.1.10:8000
```

Use the standalone mock catalogue only for offline UI development or tests:

```bash
flutter run --dart-define=HEREWEGO_API_MODE=mock
```

Start the API first by following
[`../backend/README.md`](../backend/README.md). Third-party credentials remain
on the backend. The selected camera or gallery image is sent to FastAPI as a
size-limited, base64-encoded JPEG, PNG, or WebP image. FastAPI submits it to
Google Cloud Vision for text, landmark, and logo detection, then ranks the
returned evidence against the controlled hotel catalogue. The backend does not
save the image.
The complete flow is documented in
[`../backend/docs/vision/cloud-vision-image-search.md`](../backend/docs/vision/cloud-vision-image-search.md).
