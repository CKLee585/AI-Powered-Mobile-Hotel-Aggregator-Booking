# Week 4: Google Cloud Vision Hotel Image Search

## Purpose

Camera-assisted search sends a selected hotel image from Flutter to the
credential-safe FastAPI boundary. FastAPI invokes Google Cloud Vision and asks
for text, landmark, logo, and Web Detection evidence in one annotate request.
The backend determines geographic context before choosing between the local
Malaysia catalogue and a location-aware Google Places search. This prevents an
overseas image from being forced into the Malaysian result set.

## Process

1. The user captures a photograph or selects one from the Android gallery.
2. Flutter limits the image dimensions and quality through `image_picker`.
3. Flutter base64-encodes the bytes and sends them to
   `POST /api/v1/search/image` with a safe filename and source value.
4. FastAPI rejects invalid base64, unsupported formats, device paths, empty
   images, and payloads above the configured six-megabyte limit.
5. FastAPI calls Google Cloud Vision using Application Default Credentials.
6. Vision returns OCR text, landmark names and coordinates, logos, best-guess
   Web labels, Web entities, and titles of pages containing matching images.
7. The location resolver gives exact landmark coordinates first priority, then
   checks landmark names, Web evidence, matching-page titles and finally OCR
   regional clues. Weak OCR-only country words are not treated as certain.
8. If the evidence identifies an overseas region such as Hong Kong, FastAPI
   blocks the Malaysia-only catalogue from returning a candidate. The detected
   location is appended to a short hotel query and supplied to Places as the
   request region. Landmark coordinates are also supplied as a circular search
   bias when available.
9. Every local catalogue candidate is individually checked against the location
   evidence, and at least 75% of the candidate's meaningful
   name tokens are supported by Vision evidence. A generic chain logo such as
   `Hilton` therefore cannot silently become `Hilton Kuala Lumpur`.
10. Google Places candidates are reranked using hotel-name evidence, Web and
    landmark similarity, geographic agreement and provider relevance. The
    location-aware query has a separate cache key, so an earlier Malaysian
    search cannot be reused for a Hong Kong image.
11. FastAPI returns the possible location, evidence source and up to three
    supported candidates, without unrelated filler. Flutter displays the location above the list so the user can
    confirm both the country and hotel identity.

## Credential Boundary

No Google credential is compiled into Flutter. For local development, use
`gcloud auth application-default login` or set `GOOGLE_APPLICATION_CREDENTIALS`
to a service-account JSON file stored outside the repository. On Google Cloud,
attach a service account with permission to call Cloud Vision. Do not commit
credential files or place them in Android resources.

## Privacy and Limitations

The backend processes the image in memory and does not write it to the project
database or filesystem. The image is transmitted to Google Cloud Vision, so the
pilot study and privacy notice must disclose this processing. Web Detection is
evidence rather than proof and may return no useful match for an original or
poor-quality photograph. When Google Places mode is enabled, a clearly
identified out-of-catalogue property may be validated and stored as a
discovered hotel; otherwise, generic logos and unclear images return a retry
message instead of a fabricated result.

## Week 4 controlled evidence

`backend/evaluation/fixtures/week4_candidate_cases.json` contains disclosed OCR
clue cases for exact signboards, split text lines and common character errors.
It also adds controlled same-brand Hilton distractors to verify that `KUALA
LUMPUR` affects the result rather than every Hilton property receiving the same
confidence. Re-run the evidence with:

```bash
python scripts/evaluate_candidate_ranking.py
```

The output reports top-1, top-3 and mean reciprocal rank for the controlled
cases. Automated regression tests also simulate a Hong Kong Web Detection match
and verify that no Malaysian candidate is returned. These tests do not replace
later testing with real photographs or the final Objective 1 comparison against
existing platforms.

## Scan and photo correction, 12 November 2026

- Added China/Shanghai location clues; "Shanghai Street, Hong Kong" remains a
  Hong Kong address. Location hints are not presented as verified facts.
- Removed generic identity tokens such as "the" and raised the token comparison
  threshold so "Shanghai" does not count as "Shangri". Each returned candidate
  must pass identity and location checks, not just the first result.
- Scan cache keys include the evidence and ranking version. Cached scan scores
  are not boosted by text-search scoring. Old v5 scan cache entries are not used.
- Flutter labels the number of available matches, similarity scores out of 100,
  and absent ratings as "Not rated". It still requires hotel confirmation.
- Photo retrieval no longer excludes local OSM records. It verifies the property
  before displaying a Google photo, uses the exact stored place ID when known,
  and requests fresh photo metadata from Place Details when Text Search omits it.
  A missing photo on the correct hotel never authorizes another hotel's image.
- Only the place ID is retained for these photo lookups. Photo names and URLs
  are fetched on demand; photographer attribution remains visible. See
  [Google Place Photos guidance](https://developers.google.com/maps/documentation/places/web-service/place-photos).
- Photo loading has one bounded retry for temporary service/network failures,
  plus a manual retry control. A property with no available photo still uses an
  honest placeholder. Photos do not block candidate confirmation.

The screenshot's OCR/Web clues were replayed in regression tests. A live Places
lookup using those clues ranked J Hotel, Shanghai Tower and rejected the
Malaysian candidates. Text Search omitted its photo, while an exact-ID Place
Details lookup returned a JPEG successfully (HTTP 200). The original uploaded
hotel photograph was not available, so this is not a fresh end-to-end Vision
accuracy measurement.

The local "Shangri-La Hotel" record was also verified against Google's
"Shangri-La Kuala Lumpur" listing using the matching address. Its deployed photo
endpoint and JPEG download both returned HTTP 200. Name variations are accepted
only with address or coordinate support; known coordinates more than 2 km apart
reject a photo candidate.

Verification: 173 backend tests, 81 Flutter tests, clean Flutter analysis, and a
successful Android ARM64 debug build. The backend source was updated without
overwriting its credentials or database, and the APK was installed over the
existing app on emulator-5554 without wiping app data.

Text search, stay-quality filters, camera/gallery input, hotel confirmation,
live provider pricing, review screens and external booking links remain in
place. This change does not add mock prices or replace Google Cloud Vision.
