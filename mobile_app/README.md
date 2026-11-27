# herewego CP2 Prototype

Android Flutter prototype for an AI-powered hotel aggregator and
decision-support tool. The app helps a user identify a hotel, confirm ranked
candidates, and later compare provider and review evidence before leaving for
an external booking platform.

The current implementation includes the Weeks 1-3 foundation and the Week 4
search and camera-identification continuation. See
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
Google Cloud Vision for text, landmark, logo, and Web Detection, then ranks the
returned evidence using geographic context before choosing
the local Malaysia catalogue or a location-aware Google Places search. The
candidate screen displays the detected location for user confirmation. The
backend does not save the image.
The complete flow is documented in
[`../backend/docs/vision/cloud-vision-image-search.md`](../backend/docs/vision/cloud-vision-image-search.md).

## Safe provider redirection

The home screen has one search field and one **Search hotels** action. Text and
camera search both lead through hotel confirmation to the overview and provider
comparison. The duplicate **Search providers** shortcut and unfinished Saved
hotels button are removed; backend provider-search support is retained.

Provider cards show a confirmation dialog before opening a trusted external
HTTPS link. It states that bookings and payments take place on the provider.
Each provider appears once: a clickable rate card when a current quote exists,
or a website link when no verified quote is available. These fallback links are
immediately available while loading and remain available if the backend is offline.
Only Booking.com, Agoda and Trip.com are supported in the comparison and redirect flow.
The selected dates, adult count and room count are passed to the backend link
generator. Android chooses an installed supported provider app or a browser.
Invalid domains are blocked and launch failures show a recoverable message.
See [dashboard and safe links](../backend/docs/providers/dashboard-and-safe-links.md)
for the exact host allow-list, endpoint contract, setup and test boundaries.

### Google app alternative on Android

When the Google app is enabled, the dialog also offers **Search with Google**.
The native `herewego/external_search` channel uses Android's documented
`ACTION_WEB_SEARCH` with the fixed Google app package and a query restricted
to the selected trusted provider's domain. This opens search results, not a
booking deep link: users must select the official result and enter stay details
again. **Open website** continues to use HTTPS app links via `url_launcher`.
Neither action bypasses browser/app onboarding, signs in, or accepts terms.
If Chrome shows first-time setup, the user must complete that setup themselves
or choose the Google alternative. Web/desktop keep the website action only.

### Lowest shown price

Hotel selection starts a rate check automatically. Returned MYR rates are
sorted by their displayed nightly amount for the requested room count; the
lowest is summarized above provider links. Ties are highlighted together.
Tax inclusion and source are displayed for each offer. This is **not a claim
of the cheapest final checkout price**: room types, taxes and cancellation
policies can differ, and unavailable providers are not compared.

Only responses with `status=match`, `rate_source=live` or `cached`, `is_mock=false`
and a retrieval timestamp can produce a price card. Cached and SerpApi rates
also require an unexpired expiry timestamp. Cards retain the original retrieval
time and identify **Google Hotels via SerpApi** rather than claiming direct
provider access. Room names and returned discount conditions are preserved.
Sample, sandbox, missing,
invalid, foreign-currency or unverified-source amounts are not displayed.
There is no sample-rate switch or generated-price fallback. Legacy sample
payloads are rejected defensively by the mobile parser as well as the backend.
See [live-only pricing](../backend/docs/providers/live-only-pricing.md) for
the CP1 requirements, outstanding access dependency and setup checklist.
Multi-room comparisons require an explicit all-rooms quote, not a multiplied
single-room price. SerpApi currently supports one-room comparisons here.
Configure either the SerpApi backend key or approved direct partner access;
without a working source, provider links remain available without invented amounts.
See [SerpApi setup](../backend/docs/providers/serpapi-google-hotels.md).

References: [Android web search intent](https://developer.android.com/guide/components/intents-common#SearchWeb),
[Google app web-page settings](https://support.google.com/websearch/answer/7013866).
