# Backend Application Map

The backend is organized by responsibility so API transport code, validation,
business logic, and stored data do not become mixed together.

| Path | Responsibility | Why it is useful |
| --- | --- | --- |
| `main.py` | Creates and configures the FastAPI application | One entry point for Uvicorn, middleware, and route registration |
| `api/v1/router.py` | Defines versioned HTTP endpoints | Keeps request handling separate from ranking and provider logic |
| `core/config.py` | Reads environment-based settings | Centralizes mock/live modes, limits, and secret references |
| `schemas/hotel.py` | Defines validated Pydantic contracts | Keeps Flutter, Postman, tests, and live adapters on one data shape |
| `services/catalog.py` | Reads hotel and offer records | Prevents database access from being duplicated inside routes |
| `services/ranking.py` | Scores, filters, and ranks hotel candidates | Provides one testable implementation for text and image results |
| `services/places.py` | Wraps mock or Google Places search | Allows providers to change without changing API endpoints |
| `services/vision.py` | Wraps Google Cloud Vision analysis | Keeps credentials and cloud-specific code outside Flutter |
| `data/` | Stores raw fixtures and generated catalogue outputs | Makes prototype data reproducible and auditable |

Dependencies should point inward: the API may call services and schemas, but a
service should not import the API router.
