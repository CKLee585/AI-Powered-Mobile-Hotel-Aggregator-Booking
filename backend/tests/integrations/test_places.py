import asyncio
import json

import httpx

from app.services.places import GooglePlacesAdapter


class StubTokenProvider:
    async def get_headers(self) -> dict[str, str]:
        return {
            "Authorization": "Bearer server-oauth-token",
            "X-Goog-User-Project": "test-project",
        }


def test_google_places_adapter_uses_new_text_search_contract() -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["method"] = request.method
        captured["url"] = str(request.url)
        captured["headers"] = request.headers
        captured["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "places": [
                    {
                        "id": "google-place-1",
                        "displayName": {"text": "Sunway Resort Hotel"},
                        "formattedAddress": "Bandar Sunway, Selangor, Malaysia",
                        "rating": 4.8,
                        "types": ["hotel", "lodging"],
                    }
                ]
            },
        )

    async def run_search() -> list[object]:
        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(transport=transport) as client:
            adapter = GooglePlacesAdapter(
                api_key="server-only-test-key",
                endpoint="https://places.googleapis.com/v1/places:searchText",
                region_code="MY",
                language_code="en",
                timeout_seconds=4,
                client=client,
            )
            return await adapter.search_text("Sunway Resort", 3)

    candidates = asyncio.run(run_search())
    headers = captured["headers"]
    body = captured["body"]

    assert captured["method"] == "POST"
    assert captured["url"] == (
        "https://places.googleapis.com/v1/places:searchText"
    )
    assert isinstance(headers, httpx.Headers)
    assert headers["X-Goog-Api-Key"] == "server-only-test-key"
    assert headers["X-Goog-FieldMask"] == GooglePlacesAdapter.field_mask
    assert isinstance(body, dict)
    assert body == {
        "textQuery": "Sunway Resort",
        "pageSize": 3,
        "includedType": "hotel",
        "strictTypeFiltering": False,
        "languageCode": "en",
        "regionCode": "MY",
    }
    assert "server-only-test-key" not in json.dumps(body)
    assert len(candidates) == 1
    assert candidates[0].place_id == "google-place-1"
    assert candidates[0].name == "Sunway Resort Hotel"
    assert candidates[0].types == ("hotel", "lodging")


def test_google_places_adapter_can_use_backend_oauth_credentials() -> None:
    captured_headers: httpx.Headers | None = None

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal captured_headers
        captured_headers = request.headers
        return httpx.Response(200, json={"places": []})

    async def run_search() -> None:
        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(transport=transport) as client:
            adapter = GooglePlacesAdapter(
                api_key=None,
                endpoint="https://places.googleapis.com/v1/places:searchText",
                region_code="MY",
                language_code="en",
                timeout_seconds=4,
                client=client,
                token_provider=StubTokenProvider(),
            )
            await adapter.search_text("Mandarin Oriental Kuala Lumpur", 3)

    asyncio.run(run_search())

    assert captured_headers is not None
    assert captured_headers["Authorization"] == "Bearer server-oauth-token"
    assert captured_headers["X-Goog-User-Project"] == "test-project"
    assert "X-Goog-Api-Key" not in captured_headers
