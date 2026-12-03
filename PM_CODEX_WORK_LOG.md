# herewego CP2 — Project Manager & ChatGPT (Codex) Work Log

- **Project:** `herewego` — Developing an AI-Powered Mobile Hotel Aggregator Using Computer Vision and Sentiment Analysis for Optimized Booking (`PRJ3213` / CP2)
- **Repository:** `/Users/leechunkit/Desktop/Codex AI Skill/CP2/AI-Powered-Mobile-Hotel-Aggregator-Booking`
- **Base Commit:** `e040c29` (`Apply Figma prototype UI: onboarding, auth, bottom nav, saved/history/settings, review evidence sheet`)
- **Project Manager / QA Lead:** Antigravity
- **Implementation Agent:** OpenAI Codex CLI (`codex-cli 0.172.0`, model `gpt-6.2-sol`)
- **Target Google Doc:** `https://docs.google.com/document/d/1qsdc0iqhzgXX--qRMELfk609112Z1SiVeXdeGNsfls8/edit?usp=sharing`

---

## Session 1 — 2026-12-02 (O1, O2, O3 Audit, Bug Fixes & Verification)

### 1. Initial Audit & Baseline Discovery (12:51 – 13:01 MYT)
- **Baseline Tests Checked:**
  - Backend (`pytest`): 202 passed (0 failed).
  - Flutter (`flutter analyze` + `flutter test`): 0 issues, 96 passed.
  - Controlled O1 Benchmarks:
    - `backend/scripts/evaluate_candidate_ranking.py`: Top-1 = 100.0%, Top-3 = 100.0%.
    - `backend/scripts/evaluate_malaysia_100_hotels.py`: 100/100 Top-1 on first & repeat passes, 0 external Google Places calls.
- **Live Endpoints Checked (`http://127.0.0.1:8000`, LaunchAgent `com.herewego.backend`):**
  - `GET /health` → HTTP 200 (`ok`)
  - `POST /api/v1/search/text` (plain & filtered `clean_rooms` + `non_smoking`) → HTTP 200
  - `GET /api/v1/hotel-photos/sunway-resort` → HTTP 200 (Google Places photo + attribution)
  - `POST /api/v1/provider-offers/sunway-resort/search` → HTTP 200 (live SerpApi Google Hotels matches for Booking.com, Agoda, Trip.com)
  - `GET /api/v1/hotels/sunway-resort/review-insights` → HTTP 200 (`status: ready`, 6 groups, 45 real Google Places quotes)
- **Issues & Gaps Identified by PM Audit:**
  1. **Critical O2 Bug:** `GET /api/v1/hotels/grand-hyatt-kl/review-insights` returned `status: source_unavailable` (0 groups) because `review_insights()` in `backend/app/api/v1/router.py` did not resolve missing Google Place IDs for local SQLite catalogue hotels.
  2. **O2 Traceability Gap:** `_showEvidenceSheet()` in `mobile_app/lib/features/hotel/presentation/review_insights_page.dart` displayed the quote and author, but omitted `Review ID`.
  3. **Flutter Hydration Risk:** `AppShell` did not call `UserLibrary.instance.load()` in `initState()` when mounted directly without `_EntryGate`.
  4. **Missing Test Coverage:** Commit `e040c29` added 1,917 lines of new UI/storage (`OnboardingPage`, `LoginPage`, `SignUpPage`, `AppShell`, `SavedHistoryPage`, `SettingsPage`, `AppSession`, `UserLibrary`, Review Evidence sheet) with 0 widget/unit tests.
  5. **Backend Deployment Drift:** `/Users/leechunkit/Library/Application Support/herewego/backend/app/services/{catalog.py,image_location.py}` were older Nov 12 copies differing from the Nov 25 Git repo versions.
  6. **Missing O1 Comparative & O3 Evaluation Deliverables:** No comparative O1 study scorer (vs. Booking.com, Agoda, Trip.com), no automated O3 functional/latency/OWASP MASVS evaluation runner, and no O3 SUS >= 70 usability pilot kit/scorer.

---

### 2. Sprint 1 — Directed to Codex (13:01 – 13:09 MYT)
- **Codex Session ID:** `01a23521-8f19-7312-9416-84b624e69a7a` (124,544 tokens)
- **Changes Made by Codex:**
  - `backend/app/api/v1/router.py` — Extracted shared `_resolve_google_place_id()` helper with `place_id` regex validation and timeout handling; wired into both `_offers_for_hotel()` and `review_insights()`.
  - `backend/tests/api/test_api.py` — Added 4 backend regression tests for Place ID auto-resolution, caching, ambiguous/missing matches, and timeout fallback to `source_unavailable`.
  - `mobile_app/lib/features/hotel/presentation/review_insights_page.dart` — Added `Review ID: ${e['review_id']}` to every card in `_showEvidenceSheet()`.
  - `mobile_app/lib/app/app_shell.dart` — Added `UserLibrary.instance.load()` in `initState()`.
  - `mobile_app/test/hotel/review_insights_test.dart` — Added tests for aspect filter chips and `_showEvidenceSheet()` showing raw quote, author, and `Review ID`.
  - `mobile_app/test/app/app_shell_test.dart` *(new)* — Tests 4-tab navigation (Home, Saved, History, Settings), notices, and Clear History confirmation.
  - `mobile_app/test/app/auth_flow_test.dart` *(new)* — Tests onboarding Skip/Get Started, Login/Sign-Up validation, Guest entry, Sign Out, and privacy invariant (passwords never stored in `SharedPreferences`).
  - `mobile_app/test/app/user_library_test.dart` *(new)* — Tests saving/unsaving hotels, recent comparisons, scan history, Clear History preserving saved hotels, and invariant confirming prices are never stored.
- **PM QA & Deployment Actions (13:09 – 13:11 MYT):**
  - Reviewed full `git diff` across all modified files.
  - Removed temporary Flutter SDK copy `/private/tmp/herewego-sdk.oDLCs6` created by Codex during sandbox testing.
  - Independently verified **206/206 backend tests PASS** and **106/106 Flutter tests PASS** (`flutter analyze`: 0 issues).
  - Synced `router.py`, `catalog.py`, and `image_location.py` to `/Users/leechunkit/Library/Application Support/herewego/backend/app/` and restarted LaunchAgent `com.herewego.backend`.
  - Verified live fix across 3 real hotels:
    - `sunway-resort` → `status=ready` (6 groups, 45 quotes)
    - `grand-hyatt-kl` → `status=ready` (6 groups, 51 quotes) — **fixed from `source_unavailable`**
    - `hilton-kl` → `status=ready` (4 groups, 46 quotes)

---

### 3. Sprint 2 — Directed to Codex (13:12 – 13:18 MYT)
- **Codex Session ID:** `01a2352b-7d96-71d3-8aa2-494e38eb07f1` (110,545 tokens)
- **Files Created by Codex:**
  - **O1 Comparative Evaluation:**
    - `backend/evaluation/O1_EVALUATION_PROTOCOL.md` — Controlled protocol comparing `herewego` vs. Booking.com, Agoda, and Trip.com on 12 frozen text queries (`T01–T12`) for the >= +3.0 percentage-point target.
    - `backend/evaluation/o1_comparative_template.csv` — Blank baseline comparison sheet pre-populated with `T01–T12`.
    - `backend/scripts/score_o1_comparative.py` — Automated `herewego` filler (`--fill-herewego`) and strict comparative scorer (refuses blank/invalid baseline cells).
  - **O3 Automated Technical Evaluation:**
    - `backend/scripts/run_o3_evaluation.py` — Runs functional verification matrix (8 checks), response-time latency benchmark, and OWASP MASVS security/privacy checks (5 controls) in either in-process or `--live-url` mode.
    - `backend/evaluation/results/O3_TECHNICAL_EVALUATION_REPORT.md` & `o3_technical_evaluation.json` — Generated structured reports.
  - **O3 Usability Pilot Kit & SUS >= 70 Scorer:**
    - `backend/evaluation/o3_usability_sus_kit/USABILITY_PILOT_PROTOCOL.md` — 5-task facilitator protocol & ethics/privacy disclosures.
    - `backend/evaluation/o3_usability_sus_kit/sus_responses_template.csv` — Header-only Brooke (1996) 10-item SUS CSV.
    - `backend/evaluation/o3_usability_sus_kit/score_sus.py` — Exact Brooke (1996) SUS scorer with sample SD, 95% Student-t CI, and strict blank/range validation.
  - **Evaluation Unit Tests (+14 tests):**
    - `backend/tests/evaluation/test_o1_comparative.py`
    - `backend/tests/evaluation/test_o3_evaluation.py`
    - `backend/tests/evaluation/test_score_sus.py`
- **PM Live O3 Execution (13:18 – 13:19 MYT):**
  - Ran `run_o3_evaluation.py --live-url http://127.0.0.1:8000` → **OVERALL PASS**:
    - Functional Verification: **8/8 PASS**
    - Live Latency (p50): Health `1.01 ms`, Text Search `6.92 ms`, Filtered Search `1.86 ms`, Hotel Photo `474.47 ms`, Provider Offers `24.74 ms` (cache hit), Live O2 Review Insights `2,031.38 ms`.
    - OWASP MASVS Checks: **5/5 PASS** (`MASVS-STORAGE-1`, `MASVS-STORAGE-2`, `MASVS-NETWORK-1`, `MASVS-PLATFORM-1`, `MASVS-API-BOUNDARY`).

---

### 4. PM QA Hotfix — Directed Back to Codex (13:20 – 13:22 MYT)
- **Bug Caught by PM QA:** Running `backend/.venv/bin/python -m pytest backend/tests -q` from repo root without `PYTHONPATH=.` caused 2 errors and 2 failures (`ModuleNotFoundError: No module named 'scripts'`) in `score_o1_comparative.py` and `run_o3_evaluation.py`.
- **Codex Session ID:** `01a23533-43ae-7c43-ac9d-75d22c465043` (28,467 tokens)
- **Fix Made by Codex:**
  - Added `BACKEND_ROOT = Path(__file__).resolve().parents[1]` `sys.path` bootstrap in both `backend/scripts/score_o1_comparative.py` and `backend/scripts/run_o3_evaluation.py`.
  - Updated `backend/tests/evaluation/test_o3_evaluation.py` to assert `completed.returncode == 0` before reading output JSON so stderr surfaces immediately on any failure.
- **Final Independent PM Verification (13:22 MYT):**
  - `backend/.venv/bin/python -m pytest backend/tests -q` (with `PYTHONPATH` unset) → **220 passed, 0 failed, 0 errors**.
  - `flutter analyze` + `flutter test` → **0 issues, 106 passed, 0 failed**.

---

### 5. Complete Working-Tree Change Inventory (Ready for Git Commit)
- **Modified (8 files):**
  - `backend/app/api/v1/router.py`
  - `backend/app/services/review_insights.py` *(from prior Nov 30 O2 session)*
  - `backend/evaluation/results/week4_candidate_ranking.json`
  - `backend/evaluation/results/week5_malaysia_100_hotels.json`
  - `backend/tests/api/test_api.py`
  - `mobile_app/lib/app/app_shell.dart`
  - `mobile_app/lib/features/hotel/presentation/review_insights_page.dart`
  - `mobile_app/test/hotel/review_insights_test.dart`
- **Created (20 files, including prior uncommitted Nov 28–30 O2 scripts):**
  - `backend/app/services/frozen_o2_worker.py`
  - `backend/evaluation/O1_EVALUATION_PROTOCOL.md`
  - `backend/evaluation/o1_comparative_template.csv`
  - `backend/evaluation/o2_study_template.csv`
  - `backend/evaluation/o3_usability_sus_kit/USABILITY_PILOT_PROTOCOL.md`
  - `backend/evaluation/o3_usability_sus_kit/score_sus.py`
  - `backend/evaluation/o3_usability_sus_kit/sus_responses_template.csv`
  - `backend/evaluation/results/O3_TECHNICAL_EVALUATION_REPORT.md`
  - `backend/evaluation/results/o3_technical_evaluation.json`
  - `backend/scripts/prepare_hamos_o2.py`
  - `backend/scripts/prepare_o2_pilot.py`
  - `backend/scripts/run_o3_evaluation.py`
  - `backend/scripts/score_o1_comparative.py`
  - `backend/scripts/train_o2_silver.py`
  - `backend/tests/evaluation/test_o1_comparative.py`
  - `backend/tests/evaluation/test_o3_evaluation.py`
  - `backend/tests/evaluation/test_score_sus.py`
  - `mobile_app/test/app/app_shell_test.dart`
  - `mobile_app/test/app/auth_flow_test.dart`
  - `mobile_app/test/app/user_library_test.dart`
  - `PM_CODEX_WORK_LOG.md` *(this log)*

---

### 6. Open Operational & Human-Study Items
1. **Mac Disk Space (~286 MB free on `/System/Volumes/Data`):** Free 2–3 GB before rebuilding the updated Flutter APK and launching `Pixel_3a_API_34`.
2. **O1 Comparative Study:** Record manual top-3 observations from Booking.com, Agoda, and Trip.com into `o1_comparative_template.csv` and score with `score_o1_comparative.py`.
3. **O2 Independent Blind Test:** Obtain genuinely independent human labels on `O2-HAMOS/final_blind_03/fresh_reviewer_1.csv` and `fresh_reviewer_2.csv`, then run `final_blind_study.py`.
4. **O3 Usability Pilot (SUS >= 70):** Run the 5-task pilot with adult travelers, record responses in `sus_responses_template.csv`, and run `score_sus.py`.

---

## Session 2 — 2026-12-02 (16:00 MYT · Auth UI Cleanup: Remove Google Sign-In)

- **User Request:** Remove Google sign-in from the login page because Google sign-in is not implemented in this prototype.
- **Changes Made:**
  - `mobile_app/lib/features/auth/presentation/auth_pages.dart` — Removed `_googleNotice()`, the `'Or continue with'` divider + `'Login with Google'` button from `LoginPage`, and the matching `'OR'` divider + `'Sign up with Google'` button from `SignUpPage`. Email sign-in, Sign Up, and **Continue as guest** remain unchanged.
  - `mobile_app/test/app/auth_flow_test.dart` — Added regression assertions verifying `'Login with Google'`, `'Or continue with'`, and `'Sign up with Google'` are no longer rendered on `LoginPage` / `SignUpPage`.
- **Verification:** `flutter analyze` (0 issues), `auth_flow_test.dart` (5/5 passed), rebuilt `android-arm64` debug APK (`build/app/outputs/flutter-apk/app-debug.apk`), installed onto `Pixel_3a_API_34_extension_level_7_arm64-v8a` with `adb install -r` (app data preserved), and visually verified on the live emulator screenshot that **Login with Google** and **Or continue with** are gone.

---

## Session 3 — 2026-12-02 (16:34 MYT · Fix Missing Hotel Photos in Recent Comparisons & Saved Hotels)

- **User Issue:** Recent Comparisons cards (Home) and Saved Hotels cards (`Saved & History`) showed blue building icon placeholders instead of real hotel photos.
- **Root Cause:** `DiscoveryPage` (`_RecentComparisons`) and `SavedHistoryPage` (`_savedList`) hardcoded `Icons.apartment` placeholders and never received `HotelPhotoRepository` from `HereWeGoApp` / `AppShell`, even though `GET /api/v1/hotel-photos/{hotel_id}` returned live Google Places photos for both `Sunway Resort Hotel` and `Hotel De'la Ferns Cameron Highlands`.
- **Changes Made:**
  - `mobile_app/lib/features/library/presentation/saved_history_page.dart` — Added reusable `HotelPhotoThumbnail` widget with per-repository in-memory caching and graceful placeholder fallback; wired `SavedHistoryPage` saved-hotel cards to use it.
  - `mobile_app/lib/features/search/presentation/discovery_page.dart` — Wired `DiscoveryPage` and `_RecentComparisons` cards to render `HotelPhotoThumbnail` (height 84 px; card strip height 196 px).
  - `mobile_app/lib/app/app_shell.dart` & `mobile_app/lib/app/app.dart` — Threaded `photoRepository` through `_EntryGate` and `AppShell` into `DiscoveryPage` and `SavedHistoryPage`.
  - `mobile_app/test/app/app_shell_test.dart` — Added regression test confirming both Recent Comparisons and Saved Hotels request hotel photos and reuse the in-memory cache across tabs.
- **Verification:** `flutter analyze` (0 issues), `app_shell_test.dart` (3/3 passed), rebuilt `android-arm64` debug APK (`45.6s`), and installed/relaunched onto `Pixel_3a_API_34_extension_level_7_arm64-v8a` (`adb install -r`, app data preserved).

---

## Session 4 — 2026-12-02 (16:46 MYT · Show Hotel Photos in Scan History)

- **User Issue:** Scan History cards still displayed the camera icon placeholder instead of the matched hotel photo.
- **Changes Made:**
  - `mobile_app/lib/core/storage/user_library.dart` — Added optional `hotelId` on `ScanRecord`, serialized under the existing allowlisted `'id'` field when non-null (preserving `MASVS-STORAGE-2` compliance).
  - `mobile_app/lib/features/camera/presentation/camera_search_page.dart` — Saved `result.candidates.first.id` as `hotelId` on new camera/gallery scans.
  - `mobile_app/lib/features/library/presentation/saved_history_page.dart` — Updated `_scanList` to resolve `scan.hotelId` (with case-insensitive fallback match against saved/recent hotels for legacy scans) and render `HotelPhotoThumbnail` with `fallbackIcon: Icons.photo_camera_outlined`.
  - `mobile_app/test/app/app_shell_test.dart` — Extended photo caching test to verify Recent Comparisons, Saved Hotels, and Scan History all render `Image` and reuse cached photo lookups.
- **Verification:** `test_o3_evaluation.py` (`MASVS-STORAGE-2` PASS), `flutter analyze` (0 issues), `app_shell_test.dart` + `user_library_test.dart` (5/5 passed), rebuilt `android-arm64` debug APK (`47.2s`), and installed onto `Pixel_3a_API_34_extension_level_7_arm64-v8a`.

---

## Session 5 — 2026-12-02 (16:55 – 17:04 MYT · Sprint 3 via Codex: Fix Price Accuracy, Quote-Link Preservation & Tax Breakdown)

- **User Issue:** Price shown in `herewego` (e.g., RM678) differed from the price shown after clicking the hotel platform link.
- **Root Causes Identified by PM Live Audit:**
  1. `canonical_provider_url()` in `booking_links.py` only accepted 6 regional Trip.com subdomains (`mx, my, uk, us, hk, sg`), dropping valid quote links on other regional subdomains (e.g. `br.trip.com/hotels/redirect?...`) to generic property links without `roomid`/deal tokens.
  2. Fallback links in `build_booking_links()` omitted MYR currency query parameters (`selected_currency`, `currencyCode`, `curr`).
  3. Direct Google Hotels quote links carried exact MYR base & tax fields (`ext_price_total`/`ext_price_tax`, `PriceTotal`/`PriceTax`, `br`/`tf`), which `serpapi_hotels.py` ignored — showing `Tax inclusion not confirmed` even when the OTA website headlined the before-tax base price.
- **Codex Session ID:** `01a235fa-d1a4-7ca2-a45b-ca24b5cc6d1c` (65,089 tokens)
- **Changes Made by Codex:**
  - `backend/app/services/booking_links.py` — Generalized regional Trip.com `/hotels/` normalization to `[a-z]{2}.trip.com -> www.trip.com`; added MYR currency parameters (`selected_currency=MYR`, `currencyCode=MYR`, `curr=MYR`) to generated fallback links.
  - `backend/app/services/serpapi_hotels.py` — Added strict `_quote_link_breakdown()` parsing verified MYR total + taxes/fees from Booking.com, Agoda, and Trip.com direct quote links (only when matching reported stay total within RM 2.00) and bumped cache key `version` from `4` to `5`.
  - `backend/tests/services/test_booking_links.py` & `backend/tests/services/test_serpapi_quote_breakdown.py` *(new)* — Added 32 new unit tests covering regional Trip.com normalization, host rejection, MYR params, and tax breakdown validation.
- **PM QA & Live Verification:**
  - Independently verified **252/252 backend tests PASS** (from repo root, `PYTHONPATH` unset).
  - Deployed `booking_links.py` and `serpapi_hotels.py` to `/Users/leechunkit/Library/Application Support/herewego/backend/app/services/` and restarted `com.herewego.backend`.
  - Verified live on `sunway-resort`: Booking.com (`link_kind=quote`, `tax=included`, Base MYR 860.62 + Tax MYR 86.50 = Total MYR 947.12) and Trip.com (`link_kind=quote`, `tax=included`, Base MYR 737.55 + Tax MYR 76.02 = Total MYR 813.57).

---

## Session 6 — 2026-12-02 (17:12 MYT · Add Clear Live Price-Update Notice in App UI)

- **User Request:** Inform users inside the app that hotel prices can update on the provider website.
- **Changes Made:**
  - `mobile_app/lib/features/hotel/presentation/provider_comparison.dart` — Replaced the plain disclaimer text with a highlighted info banner (`Prices may update on the provider website`) explaining that shown rates are snapshots and live prices can update on Booking.com, Agoda, or Trip.com based on real-time room availability, taxes, room types, and cancellation terms.
  - `mobile_app/lib/core/navigation/safe_external_redirection.dart` — Updated the external redirect confirmation dialog to explicitly remind users that prices update in real time on the provider website and may differ from the snapshot shown.
- **Verification:** `flutter analyze` (0 issues), `flutter test test/hotel/` (72/72 passed), rebuilt `android-arm64` debug APK (`48.7s`), and installed/relaunched onto `Pixel_3a_API_34_extension_level_7_arm64-v8a`.

---

## Session 7 — 2026-12-02 (17:34 MYT · Clean Up AI Review Insights UI — Guest Name & Real Comment Only)

- **User Request:** Show guest name and guest comment in AI Review Insights without displaying the long raw `Review ID` string in the UI, and verify comments are real.
- **Changes Made:**
  - `mobile_app/lib/features/hotel/presentation/review_insights_page.dart` — Updated both the expandable aspect cards and `_showEvidenceSheet()` to show the guest's name (`Author · Google Places`, styled clearly) followed by their verbatim quote, omitting the raw `Review ID:` text in the UI while keeping `review_id` in the backend API payload and internal distinct-review count.
  - `mobile_app/test/hotel/review_insights_test.dart` — Updated assertions to verify guest name and verbatim comment appear while `Review ID:` is hidden in both views.
- **Authenticity Confirmed:** `backend/app/api/v1/router.py` strictly enforces `places.source_name == "google_places"`, so every displayed comment is pulled live from real Google Places guest reviews (zero generated or mock comments).
- **Verification:** `flutter analyze` (0 issues), `review_insights_test.dart` (2/2 passed), rebuilt `android-arm64` debug APK (`47.4s`), and installed/relaunched onto `Pixel_3a_API_34_extension_level_7_arm64-v8a`.

---

## Session 8 — 2026-12-02 (17:43 MYT · Add Safe Booking.com, Agoda & Trip.com Review Links to AI Review Insights)

- **User Request:** Add links inside AI Review Insights so users can read real guest comments on Booking.com, Agoda, and Trip.com while keeping AI Pros/Cons powered by real Google Places reviews (zero extra SerpApi quota cost).
- **Changes Made:**
  - `mobile_app/lib/features/hotel/presentation/hotel_overview_page.dart` — Passed `address: hotel.address` into `ReviewInsightsContent`.
  - `mobile_app/lib/features/hotel/presentation/review_insights_page.dart` — Added a `"Read more guest reviews"` section with Booking.com, Agoda, and Trip.com cards (available in both ready and empty/error states). Tapping any platform resolves the hotel's direct property URL via `ProviderRepository.resolvePropertyLink()` (with safe hotel-name fallback) and opens `showSafeRedirectionDialog()` using the strict HTTPS allowlist.
  - `mobile_app/test/hotel/review_insights_test.dart` — Added widget test verifying all 3 platform review links appear and open the safe redirect confirmation dialog (`Continue to Booking.com?`).
- **Verification:** `test_o3_evaluation.py` (`MASVS-NETWORK-1` PASS), `flutter analyze` (0 issues), `review_insights_test.dart` (3/3 passed), rebuilt `android-arm64` debug APK (`46.8s`), and installed/relaunched onto `Pixel_3a_API_34_extension_level_7_arm64-v8a`.







---

## Session 9 — 2026-12-02 (18:45 MYT · Full Test Regression Fix & Complete Real CP2 Final Report Generation)

- **User Request:** Review 4 Sunway University example CP2 Final Reports (`OneDrive_1_23-11-2026`, all supervised by Prof. Ts. Lee Yun Li), preserve exact CP1 Objectives (O1–O3) unchanged, and generate the complete, clear, 100%-real CP2 Final Report in Word (`.docx`) and Markdown (`.md`) formats with fresh live Pixel 3a screenshots and clean `[PENDING REAL DATA]` boxes for the 3 uncollected human studies.
- **Test Fix Made:**
  - `mobile_app/test/app/widget_test.dart` (line 65) — Updated expected `grand-hyatt-kl` photo lookup count from `2` to `3` to reflect the Session 3 addition of `HotelPhotoThumbnail` on Home's Recent Comparisons strip.
  - Re-verified full suites: **252/252 backend `pytest` tests PASS** and **108/108 Flutter widget/unit tests PASS** (`flutter analyze`: 0 issues).
- **CP2 Final Report Deliverables Created (`/Users/leechunkit/Desktop/Codex AI Skill/CP2/CP2_Final_Report/`):**
  - `CP2_Final_Report.md` — Complete Markdown source (Front Matter, Chapters 1–5, IEEE References `[1]–[38]`, Appendices A–D).
  - `Lee_Chun_Kit_22070593_CP2_Final_Report.docx` — Formatted Sunway University CP2 Word document (3 sections: Cover Page, Roman-numeral front matter `ii+`, Arabic-numeral body `1+`; 12 Heading 1 sections, 36 Heading 2 subsections, 18 styled tables, 9 numbered figures with 15 embedded high-DPI PNGs, and 3 highlighted `[PENDING REAL DATA]` callout boxes for O1 platform baseline, O2 `final_blind_03`, and O3 SUS pilot).
  - `figures/` — 12 fresh live Pixel 3a emulator screenshots (`1080×2220`) covering Home, Top-3 Candidates, Hotel Overview, Live MYR Offers + Base/Tax Breakdown + Price-Update Banner, Safe External Redirect Dialog, AI Review Insights, Expanded Real Google Places Quotes, Booking.com/Agoda/Trip.com Review Links, Saved Hotels, Scan History, and Settings, plus 3 matplotlib charts generated directly from verified JSON evaluation results.
