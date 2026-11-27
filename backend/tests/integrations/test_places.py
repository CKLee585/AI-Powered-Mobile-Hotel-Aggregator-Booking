import asyncio
import json

import httpx

from app.services.places import (
    GooglePlacesAdapter,
    PlacePhoto,
    PlacePhotoAttribution,
    PlaceSearchContext,
    PlaceSearchError,
)
import pytest


def test_exact_property_photo_metadata_is_fresh_and_identity_checked():
    requests = []

    def handler(request):
        requests.append(request)
        return httpx.Response(
            200,
            json={
                "id": "exact-hotel",
                "photos": [
                    {
                        "name": "places/exact-hotel/photos/fresh-name",
                        "authorAttributions": [{"displayName": "Photo Author"}],
                    }
                ],
            },
        )

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            adapter = GooglePlacesAdapter(
                api_key="test",
                endpoint="https://places.googleapis.com/v1/places:searchText",
                region_code="MY",
                language_code="en",
                timeout_seconds=4,
                client=client,
            )
            return await adapter.get_photo("exact-hotel")

    photo = asyncio.run(run())
    assert str(requests[0].url) == "https://places.googleapis.com/v1/places/exact-hotel"
    assert requests[0].headers["X-Goog-FieldMask"] == "id,photos"
    assert photo.name == "places/exact-hotel/photos/fresh-name"
    assert photo.author_attributions[0].display_name == "Photo Author"


@pytest.mark.parametrize(
    "payload",
    [
        {"id": "wrong-hotel", "photos": []},
        {"id": "exact-hotel", "photos": [{"name": "places/wrong-hotel/photos/photo"}]},
    ],
)
def test_photo_metadata_rejects_different_place_identity(payload):
    async def run():
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(lambda _: httpx.Response(200, json=payload))
        ) as client:
            adapter = GooglePlacesAdapter(
                api_key="test",
                endpoint="https://places.googleapis.com/v1/places:searchText",
                region_code="MY",
                language_code="en",
                timeout_seconds=4,
                client=client,
            )
            return await adapter.get_photo("exact-hotel")

    with pytest.raises(PlaceSearchError):
        asyncio.run(run())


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
                        "location": {
                            "latitude": 3.0738,
                            "longitude": 101.6078,
                        },
                        "photos": [
                            {
                                "name": "places/google-place-1/photos/photo-1",
                                "authorAttributions": [
                                    {
                                        "displayName": "Example Photographer",
                                        "uri": "https://example.com/author",
                                    }
                                ],
                            }
                        ],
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
    assert captured["url"] == ("https://places.googleapis.com/v1/places:searchText")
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
    assert candidates[0].latitude == 3.0738
    assert candidates[0].longitude == 101.6078
    assert candidates[0].photo is not None
    assert candidates[0].photo.name == "places/google-place-1/photos/photo-1"
    assert candidates[0].photo.author_attributions[0].display_name == (
        "Example Photographer"
    )


def test_google_places_adapter_resolves_short_lived_photo_uri() -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["method"] = request.method
        captured["url"] = str(request.url)
        captured["headers"] = request.headers
        return httpx.Response(
            200,
            json={"photoUri": "https://lh3.googleusercontent.com/hotel-photo"},
        )

    async def run_resolve():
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
            return await adapter.resolve_photo(
                PlacePhoto(
                    name="places/google-place-1/photos/photo-1",
                    author_attributions=(
                        PlacePhotoAttribution("Example Photographer"),
                    ),
                ),
                max_width=720,
            )

    resolved = asyncio.run(run_resolve())
    headers = captured["headers"]

    assert captured["method"] == "GET"
    assert captured["url"] == (
        "https://places.googleapis.com/v1/places/google-place-1/photos/"
        "photo-1/media?maxWidthPx=720&skipHttpRedirect=true"
    )
    assert isinstance(headers, httpx.Headers)
    assert headers["X-Goog-Api-Key"] == "server-only-test-key"
    assert resolved is not None
    assert resolved.photo_uri == "https://lh3.googleusercontent.com/hotel-photo"
    assert resolved.author_attributions[0].display_name == "Example Photographer"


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


def test_google_places_adapter_uses_detected_foreign_location_context() -> None:
    captured_body: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured_body.update(json.loads(request.content))
        return httpx.Response(200, json={"places": []})

    async def run_search() -> None:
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
            await adapter.search_text(
                "Cordis Hong Kong hotel",
                5,
                context=PlaceSearchContext(
                    region_code="HK",
                    latitude=22.3193,
                    longitude=114.1694,
                    radius_meters=8_000,
                ),
            )

    asyncio.run(run_search())

    assert captured_body["regionCode"] == "HK"
    assert captured_body["textQuery"] == "Cordis Hong Kong hotel"
    assert captured_body["locationBias"] == {
        "circle": {
            "center": {
                "latitude": 22.3193,
                "longitude": 114.1694,
            },
            "radius": 8000,
        }
    }


def test_image_context_without_known_region_does_not_default_to_malaysia() -> None:
    captured_body: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured_body.update(json.loads(request.content))
        return httpx.Response(200, json={"places": []})

    async def run_search() -> None:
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
            await adapter.search_text(
                "Example Hotel Paris",
                5,
                context=PlaceSearchContext(),
            )

    asyncio.run(run_search())

    assert captured_body["textQuery"] == "Example Hotel Paris"
    assert "regionCode" not in captured_body


def test_price_identity_refresh_requests_only_current_identity_fields():
    def handler(request):
        assert (
            request.headers["X-Goog-FieldMask"]
            == "id,displayName,formattedAddress,location,businessStatus"
        )
        return httpx.Response(
            200,
            json={
                "id": "mapped-property",
                "displayName": {"text": "Current Hotel Name"},
                "formattedAddress": "Current Address, Malaysia",
                "location": {"latitude": 4.48, "longitude": 101.37},
                "businessStatus": "OPERATIONAL",
            },
        )

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            adapter = GooglePlacesAdapter(
                api_key="test-only-key",
                endpoint="https://places.googleapis.com/v1/places:searchText",
                region_code="MY",
                language_code="en",
                timeout_seconds=4,
                client=client,
            )
            result = await adapter.get_identity("mapped-property")
            assert result.name == "Current Hotel Name"
            assert result.latitude == 4.48 and not result.reviews

    asyncio.run(run())
