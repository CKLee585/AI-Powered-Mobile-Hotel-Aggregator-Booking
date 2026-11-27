"""Do not let local pricing credentials turn route tests into paid API calls."""

import pytest

from app.core.config import Settings, get_settings
from app.main import app


@pytest.fixture(autouse=True)
def isolated_route_settings(monkeypatch):
    settings = Settings(
        _env_file=None,
        hotel_rates_source="partner",
        serpapi_api_key=None,
        booking_token=None,
        agoda_key=None,
        trip_user_key=None,
    )
    monkeypatch.setitem(app.dependency_overrides, get_settings, lambda: settings)
