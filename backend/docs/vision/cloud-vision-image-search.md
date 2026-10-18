# Week 3: Google Cloud Vision Hotel Image Search

## Purpose

Camera-assisted search sends a selected hotel image from Flutter to the
credential-safe FastAPI boundary. FastAPI invokes Google Cloud Vision and asks
for text, landmark, and logo detection. The returned evidence is normalized and
ranked against the controlled hotel catalogue using the same disambiguation
rules used by the prototype.

## Process

1. The user captures a photograph or selects one from the Android gallery.
2. Flutter limits the image dimensions and quality through `image_picker`.
3. Flutter base64-encodes the bytes and sends them to
   `POST /api/v1/search/image` with a safe filename and source value.
4. FastAPI rejects invalid base64, unsupported formats, device paths, empty
   images, and payloads above the configured six-megabyte limit.
5. FastAPI calls Google Cloud Vision using Application Default Credentials.
6. Vision returns OCR text, landmark annotations, and logo annotations.
7. FastAPI removes duplicate clues and passes at most 30 items to the hotel
   ranking service.
8. The response is rejected when the leading match is below 0.82 confidence or
   is too close to the second-ranked candidate.
9. Flutter shows the returned evidence and asks the user to confirm one of the
   top three candidates.

## Credential Boundary

No Google credential is compiled into Flutter. For local development, use
`gcloud auth application-default login` or set `GOOGLE_APPLICATION_CREDENTIALS`
to a service-account JSON file stored outside the repository. On Google Cloud,
attach a service account with permission to call Cloud Vision. Do not commit
credential files or place them in Android resources.

## Privacy and Limitations

The backend processes the image in memory and does not write it to the project
database or filesystem. The image is transmitted to Google Cloud Vision, so the
pilot study and privacy notice must disclose this processing. Identification is
limited to the five hotels in the controlled catalogue. Generic landmarks,
unclear images, and out-of-catalogue properties must return a retry message
instead of a fabricated hotel result.
