# Backend Tests

Tests are grouped by the behavior they protect:

| Folder | Coverage |
| --- | --- |
| `api/` | HTTP routes, validation, headers, and complete request flows |
| `data/` | SQLite integrity, generated records, and catalogue relationships |
| `integrations/` | Google Places and Cloud Vision adapters with controlled stubs |

Run all backend tests from `backend/` with `pytest`. Cloud tests use controlled
adapters and do not spend Google Cloud quota.
