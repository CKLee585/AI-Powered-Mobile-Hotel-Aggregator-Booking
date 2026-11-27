# Graph Report - AI-Powered-Mobile-Hotel-Aggregator-Booking  (2026-11-25)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 1524 nodes · 3225 edges · 83 communities (61 shown, 22 thin omitted)
- Extraction: 91% EXTRACTED · 9% INFERRED · 0% AMBIGUOUS · INFERRED: 276 edges (avg confidence: 0.89)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `c0b2fd26`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- re
- HotelCatalog
- test_serpapi_hotels.py
- HotelRecord
- serpapi_hotels.py
- camera_search_page.dart
- provider_comparison.dart
- provider_repository.dart
- GeneratedPluginRegistrant.swift
- test_api.py
- Settings
- candidate_confirmation_page.dart
- package:flutter_test/flutter_test.dart
- my_application.cc
- GooglePlacesAdapter
- camera_lifecycle_test.dart
- test_dashboard.py
- hotel_photo_header_test.dart
- widget_test.dart
- router.py
- test_vision.py
- remote_cloud_vision_repository.dart
- app.dart
- asyncio
- pubspec.yaml
- hotel.py
- test_provider_property_links.py
- FlutterWindow
- hotel_candidate.dart
- PlaceCandidate
- image_location.py
- places.py
- remote_hotel_repository.dart
- win32_window.cpp
- discovery_page.dart
- PlacePhoto
- provider_offers.py
- discovery_responsiveness_test.dart
- hotel_photo_header.dart
- remote_cloud_vision_repository_test.dart
- google_provider_search.dart
- mock_hotel_repository.dart
- configure_serpapi_key.py
- Win32Window
- VisionEvidence
- visual_search_repository.dart
- utils.cpp
- config.py
- hotel_overview_page.dart
- PlaceDetails
- provider_website_links.dart
- FlutterWindow::OnCreate
- List
- manifest.json
- MainActivity.kt
- GoogleApplicationCredentialsTokenProvider
- provider_price_ranking.dart
- package:flutter/material.dart
- StatelessWidget
- State
- WindowClassRegistrar
- provider_url_validator.dart
- analysis_options.yaml
- Point
- Size
- kilo.json
- _CameraSearchPageState
- _processImage
- start_local_backend.sh
- stay_filters.dart
- herewego-backend

## God Nodes (most connected - your core abstractions)
1. `HotelCatalog` - 50 edges
2. `PlaceCandidate` - 47 edges
3. `Settings` - 45 edges
4. `GooglePlacesAdapter` - 34 edges
5. `HotelRecord` - 34 edges
6. `lookup()` - 31 edges
7. `StrictModel` - 29 edges
8. `details()` - 29 edges
9. `search_image()` - 28 edges
10. `Win32Window` - 27 edges

## Surprising Connections (you probably didn't know these)
- `get_place_search_adapter()` --uses--> `HotelCatalog`  [INFERRED]
  backend/app/api/v1/router.py → backend/app/services/catalog.py
- `get_ranking_service()` --uses--> `HotelCatalog`  [INFERRED]
  backend/app/api/v1/router.py → backend/app/services/catalog.py
- `search_image()` --uses--> `HotelCatalog`  [INFERRED]
  backend/app/api/v1/router.py → backend/app/services/catalog.py
- `HotelCatalog` --uses--> `PlaceCandidate`  [INFERRED]
  backend/app/services/catalog.py → backend/app/services/places.py
- `RankingService` --uses--> `HotelCatalog`  [INFERRED]
  backend/app/services/ranking.py → backend/app/services/catalog.py

## Import Cycles
- None detected.

## Communities (83 total, 22 thin omitted)

### Community 0 - "re"
Cohesion: 0.05
Nodes (45): get_place_search_adapter(), _normalize(), CountingGooglePlacesAdapter, main(), pass_summary(), percentile(), run_pass(), build_database() (+37 more)

### Community 1 - "HotelCatalog"
Cohesion: 0.06
Nodes (32): _catalog_for_path(), get_catalog(), hotel_dashboard(), hotel_photo(), _offers_for_hotel(), provider_offers(), provider_property_link(), search_provider_offers() (+24 more)

### Community 2 - "test_serpapi_hotels.py"
Cohesion: 0.09
Nodes (51): OfferProperty, cfg(), details(), lookup(), run(), stay(), test_address_verification_without_coordinates(), test_budget_and_wifi_filters_use_returned_evidence() (+43 more)

### Community 3 - "HotelRecord"
Cohesion: 0.09
Nodes (26): get_ranking_service(), HotelRecord, CachedHotelMatch, _is_cacheable_hotel(), _combine_confidence(), _contains_non_hotel_landmark_clue(), _has_primary_name_evidence(), _is_informative_visual_hint() (+18 more)

### Community 4 - "serpapi_hotels.py"
Cohesion: 0.07
Nodes (30): canonical_provider_url(), _matching_page(), _property_identity(), PropertyLinkResult, resolve_property_link(), result(), RateCache, _amount() (+22 more)

### Community 5 - "camera_search_page.dart"
Cohesion: 0.04
Nodes (40): _appActive, build, _cameraController, _cameraError, _cameraGeneration, _cameraIndex, _cameras, _cameraWork (+32 more)

### Community 6 - "provider_comparison.dart"
Cohesion: 0.05
Nodes (34): address, _adults, _amountLabel, _budget, build, _change, _checked, _compare (+26 more)

### Community 7 - "provider_repository.dart"
Cohesion: 0.05
Nodes (36): base, bookingLinkKind, bookingLinkNotice, breakdown, _client, close, conditions, currency (+28 more)

### Community 8 - "GeneratedPluginRegistrant.swift"
Cohesion: 0.07
Nodes (14): Cocoa, file_selector_macos, Flutter, FlutterMacOS, Foundation, AppDelegate, RunnerTests, RegisterGeneratedPlugins() (+6 more)

### Community 9 - "test_api.py"
Cohesion: 0.09
Nodes (16): get_cloud_vision_adapter(), _post_cloud_vision_image(), ShanghaiPlacesAdapter, StubConflictingLandmarkPlacesAdapter, test_ambiguous_known_ocr_returns_candidates_for_user_confirmation(), test_cloud_vision_evidence_does_not_invent_an_out_of_catalogue_match(), test_each_curated_hotel_signboard_name_resolves_to_itself(), test_generic_the_and_hotel_words_are_not_identity_evidence() (+8 more)

### Community 10 - "Settings"
Cohesion: 0.12
Nodes (19): get_settings(), Settings, isolated_route_settings(), run_search(), settings(), stay(), test_booking_sandbox_cannot_supply_a_live_price(), test_direct_search_reuses_property_offers_and_all_three_listing_links() (+11 more)

### Community 11 - "candidate_confirmation_page.dart"
Cohesion: 0.06
Nodes (30): arguments, build, candidate, CandidatePageArguments, candidates, createState, detectedClues, detectedLocation (+22 more)

### Community 12 - "package:flutter_test/flutter_test.dart"
Cohesion: 0.08
Nodes (13): binding, googleChannel, main, main, rate, main, binding, channel (+5 more)

### Community 13 - "my_application.cc"
Cohesion: 0.09
Nodes (13): fl_register_plugins(), main(), my_application_activate(), my_application_class_init(), my_application_dispose(), my_application_init(), my_application_local_command_line(), my_application_new() (+5 more)

### Community 14 - "GooglePlacesAdapter"
Cohesion: 0.15
Nodes (18): GooglePlacesAdapter, PlaceSearchContext, StubTokenProvider, test_exact_property_photo_metadata_is_fresh_and_identity_checked(), handler(), run(), test_google_places_adapter_can_use_backend_oauth_credentials(), run_search() (+10 more)

### Community 15 - "camera_lifecycle_test.dart"
Cohesion: 0.07
Nodes (24): active, availableCameras, binding, buildPreview, calls, camera, captures, close (+16 more)

### Community 16 - "test_dashboard.py"
Cohesion: 0.16
Nodes (18): ProviderOffer, resolve_stay_dates(), normalize_price(), OfferSearch, ProviderResult, unavailable(), connect(), google_details() (+10 more)

### Community 17 - "hotel_photo_header_test.dart"
Cohesion: 0.08
Nodes (17): bytes, close, compressionState, contentLength, findPhoto, getUrl, ids, ImageClient (+9 more)

### Community 18 - "widget_test.dart"
Cohesion: 0.08
Nodes (15): RemoteHotelPhotoRepository, findPhoto, HotelPhotoRepository, CandidateConfirmationPage, findPhoto, ids, main, _PhotoRepository (+7 more)

### Community 19 - "router.py"
Cohesion: 0.14
Nodes (14): _build_place_query(), _candidate_identity_support(), _clues_share_identity(), _decode_image(), _identity_tokens(), _is_reliable_visual_result(), search_image(), visual_candidates() (+6 more)

### Community 20 - "test_vision.py"
Cohesion: 0.12
Nodes (15): GoogleCloudVisionAdapter, Annotation, ErrorStatus, FullTextAnnotation, LatLng, Location, RecordingVisionClient, RecoveringVisionClient (+7 more)

### Community 21 - "remote_cloud_vision_repository.dart"
Cohesion: 0.09
Nodes (18): apiMode, AppConfig, _configuredApiBaseUrl, usesRemoteApi, _baseUrl, bytes, _client, _encodeImageRequest (+10 more)

### Community 22 - "app.dart"
Cohesion: 0.09
Nodes (10): AppRoutes, build, cameraSearch, candidates, discovery, hotelOverview, hotelPhotoRepository, _invalidRoute (+2 more)

### Community 23 - "asyncio"
Cohesion: 0.19
Nodes (10): current_offer_identity(), PlaceSearchError, Catalog, Places, test_current_mapped_name_address_and_coordinates_replace_stale_lookup_identity(), run(), test_identity_failure_keeps_existing_catalogue_lookup_without_faking_a_match(), get_identity() (+2 more)

### Community 24 - "pubspec.yaml"
Cohesion: 0.09
Nodes (21): dependencies, camera, cupertino_icons, flutter, http, image_picker, url_launcher, description (+13 more)

### Community 25 - "hotel.py"
Cohesion: 0.16
Nodes (9): CandidateRequest, CandidateSource, HealthResponse, HotelCandidate, HotelPhotoResponse, PhotoAttribution, SearchQuery, StayQualityFilter (+1 more)

### Community 26 - "test_provider_property_links.py"
Cohesion: 0.21
Nodes (9): build_booking_links(), trusted_provider_url(), PropertyLinkRequest, test_default_dates_names_and_address_are_url_encoded(), test_direct_property_queries_replaced_once_and_affiliate_fields_preserved(), test_direct_urls_reject_untrusted_or_mismatched_hosts(), test_invalid_inputs_are_rejected(), test_removed_provider_is_not_allowed() (+1 more)

### Community 27 - "FlutterWindow"
Cohesion: 0.11
Nodes (6): FlutterWindow::OnDestroy(), FlutterWindow, flutter_controller_, FlutterWindow::FlutterWindow(), project_, Win32Window::OnDestroy()

### Community 28 - "hotel_candidate.dart"
Cohesion: 0.10
Nodes (17): address, CandidateSource, _displayTag, fromJson, gallery, HotelCandidate, id, label (+9 more)

### Community 29 - "PlaceCandidate"
Cohesion: 0.15
Nodes (14): _best_photo_candidate(), PlaceCandidate, NoResultsPlaceAdapter, StubGooglePlacesAdapter, StubHongKongPlacesAdapter, test_hong_kong_image_does_not_return_malaysia_catalogue_results(), test_local_osm_hotel_can_load_a_verified_google_photo(), search_text() (+6 more)

### Community 30 - "image_location.py"
Cohesion: 0.16
Nodes (12): identity_score(), _haversine_km(), _place_location_score(), _rank_visual_place_candidates(), _visual_location_matches(), address_region(), _coordinates_in_region(), _detect_textual_location() (+4 more)

### Community 31 - "places.py"
Cohesion: 0.22
Nodes (10): DashboardHotel, DashboardProvider, DashboardReviews, DashboardStay, HotelDashboard, NormalizedPrice, PlaceReview, ReviewAuthor (+2 more)

### Community 32 - "remote_hotel_repository.dart"
Cohesion: 0.11
Nodes (11): _baseUrl, _client, findPhoto, timeout, _baseUrl, _client, _errorMessage, _parseCandidates (+3 more)

### Community 33 - "win32_window.cpp"
Cohesion: 0.20
Nodes (4): EnableFullDpiSupportIfAvailable(), EnableNonClientDpiScaling, Scale(), Win32Window::Win32Window()

### Community 34 - "discovery_page.dart"
Cohesion: 0.12
Nodes (11): build, createState, DiscoveryPage, _DiscoveryPageState, dispose, _isSearching, _openCameraSearch, repository (+3 more)

### Community 35 - "PlacePhoto"
Cohesion: 0.19
Nodes (10): PlacePhoto, PlacePhotoAttribution, _read_first_photo(), ResolvedPlacePhoto, StubGooglePhotoAdapter, test_hotel_photo_returns_google_image_and_attribution(), test_photo_lookup_uses_exact_stored_place_id(), get_photo() (+2 more)

### Community 36 - "provider_offers.py"
Cohesion: 0.23
Nodes (14): _agoda(), _attach_link(), _booking(), compare_offers(), search(), DirectOfferResults, _offer(), _price() (+6 more)

### Community 37 - "discovery_responsiveness_test.dart"
Cohesion: 0.11
Nodes (12): MockHotelRepository, RemoteHotelRepository, HotelRepository, HotelRepositoryException, searchHotels, toString, userMessage, calls (+4 more)

### Community 38 - "hotel_photo_header.dart"
Cohesion: 0.12
Nodes (13): build, createState, didUpdateWidget, hotelId, hotelName, initState, _loading, _loadPhoto (+5 more)

### Community 39 - "remote_cloud_vision_repository_test.dart"
Cohesion: 0.15
Nodes (4): VisualSearchException, main, main, main

### Community 40 - "google_provider_search.dart"
Cohesion: 0.12
Nodes (12): canSearchWithGoogleApp, _channel, https, name, providerGoogleSearchUri, query, searchProviderWithGoogleApp, uri (+4 more)

### Community 41 - "mock_hotel_repository.dart"
Cohesion: 0.12
Nodes (16): _aliases, candidateTokens, distance, _hotels, intersection, _levenshteinDistance, longestLength, _normalize (+8 more)

### Community 42 - "configure_serpapi_key.py"
Cohesion: 0.17
Nodes (6): browser_setup(), do_GET(), do_POST(), respond(), install(), main()

### Community 43 - "Win32Window"
Cohesion: 0.13
Nodes (8): Win32Window::Destroy(), Win32Window::GetClientArea(), Win32Window::GetHandle(), Win32Window::Show(), Win32Window, child_content_, quit_on_close_, window_handle_

### Community 44 - "VisionEvidence"
Cohesion: 0.33
Nodes (11): detect_image_location(), VisionEvidence, VisionLandmarkLocation, StubCloudVisionAdapter, test_hong_kong_web_evidence_overrides_malaysia_catalogue_scope(), test_hotel_identity_overrides_an_unknown_conflicting_landmark(), test_landmark_coordinates_have_highest_location_priority(), test_shanghai_street_in_hong_kong_is_not_china_location() (+3 more)

### Community 45 - "visual_search_repository.dart"
Cohesion: 0.13
Nodes (13): RemoteCloudVisionRepository, candidates, detectedClues, detectedLocation, detectedRegionCode, locationEvidenceSource, recognitionSource, searchImage (+5 more)

### Community 46 - "utils.cpp"
Cohesion: 0.18
Nodes (4): wWinMain(), CreateAndAttachConsole(), GetCommandLineArguments(), Utf8FromUtf16()

### Community 48 - "hotel_overview_page.dart"
Cohesion: 0.15
Nodes (7): arguments, build, filters, hotel, HotelOverviewArguments, photoRepository, source

### Community 50 - "provider_website_links.dart"
Cohesion: 0.17
Nodes (9): address, buildProviderWebsiteLinks, date, label, links, provider, ProviderWebsiteLink, query (+1 more)

### Community 52 - "FlutterWindow::OnCreate"
Cohesion: 0.20
Nodes (3): RegisterPlugins(), FlutterWindow::OnCreate(), Win32Window::OnCreate()

### Community 53 - "List"
Cohesion: 0.18
Nodes (6): attributions, fromJson, HotelPhoto, imageUrl, source, ImageResponse

### Community 54 - "manifest.json"
Cohesion: 0.18
Nodes (10): background_color, description, display, icons, name, orientation, prefer_related_applications, short_name (+2 more)

### Community 57 - "provider_price_ranking.dart"
Cohesion: 0.22
Nodes (7): cents, comparable, isLowest, nights, ordered, ProviderPriceRanking, rooms

### Community 58 - "package:flutter/material.dart"
Cohesion: 0.22
Nodes (7): AppTheme, blue, coral, green, light, navy, surface

### Community 59 - "StatelessWidget"
Cohesion: 0.25
Nodes (7): HereWeGoApp, _CameraSurface, _CircleControl, _LabeledControl, _ViewfinderOverlay, _CandidateCard, HotelOverviewPage

### Community 60 - "State"
Cohesion: 0.32
Nodes (6): _HotelThumbnail, _HotelThumbnailState, HotelPhotoHeader, _HotelPhotoHeaderState, ProviderComparison, _ProviderComparisonState

### Community 61 - "WindowClassRegistrar"
Cohesion: 0.25
Nodes (3): WindowClassRegistrar, class_registered_, instance_

### Community 62 - "provider_url_validator.dart"
Cohesion: 0.33
Nodes (4): hosts, trustedProviderHosts, uri, validateProviderRedirectUrl

### Community 63 - "analysis_options.yaml"
Cohesion: 0.50
Nodes (3): include, linter, rules

### Community 64 - "Point"
Cohesion: 0.50
Nodes (3): Point, x, y

### Community 65 - "Size"
Cohesion: 0.50
Nodes (3): Size, height, width

## Knowledge Gaps
- **379 isolated node(s):** `arguments`, `candidate`, `CandidatePageArguments`, `candidates`, `createState` (+374 more)
  These have ≤1 connection - possible missing edges. (Counts symbols only; 716 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **22 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `PlaceCandidate` connect `PlaceCandidate` to `re`, `HotelCatalog`, `HotelRecord`, `PlacePhoto`, `test_api.py`, `GooglePlacesAdapter`, `test_dashboard.py`, `PlaceDetails`, `router.py`, `image_location.py`, `places.py`?**
  _High betweenness centrality (0.054) - this node is a cross-community bridge._
- **Are the 15 inferred relationships involving `HotelCatalog` (e.g. with `get_catalog()` and `get_place_search_adapter()`) actually correct?**
  _`HotelCatalog` has 15 INFERRED edges - model-reasoned connections that need verification._
- **What connects `arguments`, `candidate`, `CandidatePageArguments` to the rest of the system?**
  _379 weakly-connected nodes found - possible missing edges._
- **Should `re` be split into smaller, more focused modules?**
  _Cohesion score 0.05221518987341772 - nodes in this community are weakly interconnected._
- **Why does `Win32Window` connect `Win32Window` to `Point`, `win32_window.cpp`, `Size`, `flutter_window.h`, `FlutterWindow::OnCreate`, `FlutterWindow`?**
  _High betweenness centrality (0.047) - this node is a cross-community bridge._
- **Are the 13 inferred relationships involving `PlaceCandidate` (e.g. with `_best_photo_candidate()` and `_place_location_score()`) actually correct?**
  _`PlaceCandidate` has 13 INFERRED edges - model-reasoned connections that need verification._
- **Should `HotelCatalog` be split into smaller, more focused modules?**
  _Cohesion score 0.0590990990990991 - nodes in this community are weakly interconnected._