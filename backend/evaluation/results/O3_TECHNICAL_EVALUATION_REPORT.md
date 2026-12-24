# O3 technical evaluation

Mode **live** · PASS · 2026-12-07T10:22:12.470117+00:00

The Week 4 ranking and SQLite repeat checks use local fixtures in either mode.

## Functional verification matrix

| Check | Result | Measured detail |
| --- | --- | --- |
| Health endpoint | PASS | HTTP 200, status=ok |
| Text search and typo tolerance | PASS | 'Sunway' HTTP 200, ranks ['sunway-resort', 'google-the-lakehouse-cameron-highlands-62a278bf85', 'osm-node-2609399589']. 'Sunwey Resor Hotel' HTTP 200, ranks ['sunway-resort', 'osm-node-2746692720', 'osm-node-2647234990'] |
| Stay-quality filter enforcement | PASS | HTTP 200/200, excluded ['osm-node-1812003919'], kept ['grand-hyatt-kl', 'hilton-kl', 'sunway-resort'] |
| Week 4 controlled candidate ranking | PASS | text top-1 12/12, top-3 12/12, visual_clues top-1 12/12, top-3 12/12 |
| Malaysia 100-hotel repeat search (in-process) | PASS | Rank-1 hits 100/100 first and 100/100 repeat, SQLite hits 100/100, Places fallbacks 0 |
| Image input validation | PASS | /api/v1/search/image/filename HTTP 422 (value_error). /api/v1/search/image/unexpected HTTP 422 (extra_forbidden). /api/v1/candidates/image_reference HTTP 422 (value_error) |
| Dynamic endpoint cache control | PASS | offers HTTP 200, Cache-Control='no-store', review-insights HTTP 200, Cache-Control='no-store', dashboard HTTP 200, Cache-Control='no-store' |
| Review insights traceability | PASS | HTTP 200, status=ready, 11 groups, 51 evidence rows, live response fields, contract matched=True |

## Response-time latency benchmark

Times cover successful HTTP 200 responses. p50 is the median and p95 uses nearest rank. Requests run serially with no warm-up. The live run can include service and provider caches. PASS requires all requests to return HTTP 200. The benchmark records latency without a time threshold.

| Request | Result | HTTP outcomes | Min ms | p50 ms | p95 ms | Max ms |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| GET /health | PASS | 200, 200, 200, 200, 200 | 1.144 | 1.301 | 1.748 | 1.748 |
| POST text search (plain) | PASS | 200, 200, 200, 200, 200 | 6.881 | 7.137 | 9.946 | 9.946 |
| POST text search (filtered) | PASS | 200, 200, 200, 200, 200 | 2.016 | 2.037 | 2.135 | 2.135 |
| GET Sunway Resort photos | PASS | 200, 200 | 5.715 | 230.701 | 455.687 | 455.687 |
| POST Sunway Resort offers | PASS | 200, 200 | 18.499 | 21.348 | 24.197 | 24.197 |
| GET Sunway Resort review insights | PASS | 200, 200 | 2093.046 | 2102.171 | 2111.297 | 2111.297 |

## OWASP MASVS security and privacy checks

These project-specific checks cover selected source and API controls. MASVS-API-BOUNDARY is a project label. Full MASVS conformance requires broader verification. [OWASP MASVS control guidance](https://mas.owasp.org/MASVS/03-Using_the_MASVS/).

| Check | Result | Measured detail |
| --- | --- | --- |
| MASVS-STORAGE-1 | PASS | 57 mobile text files scanned, 0 credential pattern findings, backend/.env ignored=True |
| MASVS-STORAGE-2 | PASS | Session key allowlist matched=True, library field allowlist matched=True (keys ['session.email', 'session.name', 'session.onboarded'], fields ['address', 'id', 'label', 'matches', 'name', 'rating', 'scannedAt', 'source']) |
| MASVS-NETWORK-1 | PASS | Exact provider allowlist matched=True, hosts ['agoda.com', 'booking.com', 'trip.com', 'www.agoda.com', 'www.booking.com', 'www.trip.com'], HTTPS and exact-host guards=True, validated redirect wiring=True, direct launcher or Trivago references=False |
| MASVS-PLATFORM-1 | PASS | Scoped Android queries=True, payment SDK declarations=[] |
| MASVS-API-BOUNDARY | PASS | 6 request schemas checked for extra=forbid, all strict=True. /api/v1/search/text/unexpected HTTP 422 (extra_forbidden). Image path and schema validation PASS, dynamic no-store PASS |
