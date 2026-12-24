from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Environment-backed settings kept outside the Flutter application."""

    app_name: str = "herewego API"
    o2_bundle: Path | None = None
    environment: Literal["development", "test", "production"] = "development"
    data_mode: Literal["mock", "live"] = "mock"
    places_mode: Literal["mock", "google"] = "mock"
    hotel_rates_source: Literal["partner", "serpapi"] = "partner"
    serpapi_api_key: SecretStr | None = None
    serpapi_timeout_seconds: float = Field(default=15, gt=0, le=30)
    serpapi_cache_seconds: int = Field(default=900, ge=0, le=3600)
    booking_affiliate_id: str = ""
    booking_token: SecretStr | None = None
    booking_sandbox: bool = False
    agoda_site_id: str = ""
    agoda_key: SecretStr | None = None
    agoda_endpoint: str = ""
    trip_aid: int | None = None
    trip_sid: int | None = None
    trip_icode: SecretStr | None = None
    trip_user_key: SecretStr | None = None
    # The three providers use independent numeric property identifiers.
    provider_hotel_ids: dict[str, dict[str, int]] = Field(default_factory=dict)
    provider_property_urls: dict[str, dict[str, str]] = Field(default_factory=dict)
    google_hotel_place_ids: dict[str, str] = Field(default_factory=dict)
    booking_family_rooms_facility_id: int | None = Field(default=None, gt=0)
    booking_non_smoking_facility_id: int | None = Field(default=None, gt=0)
    booking_free_wifi_facility_id: int | None = Field(default=None, gt=0)
    database_path: Path = (
        Path(__file__).resolve().parents[1] / "data" / "herewego.db"
    )
    accounts_database_path: Path = (
        Path(__file__).resolve().parents[1] / "data" / "user_accounts.db"
    )
    allowed_origins: str = "http://localhost,http://127.0.0.1"
    google_places_api_key: SecretStr | None = None
    google_places_endpoint: str = (
        "https://places.googleapis.com/v1/places:searchText"
    )
    google_places_region_code: str = Field(default="MY", min_length=2, max_length=2)
    google_places_language_code: str = Field(default="en", min_length=2, max_length=8)
    google_places_timeout_seconds: float = Field(default=4.0, gt=0, le=15)
    local_search_confidence_threshold: float = Field(
        default=0.88,
        ge=0.75,
        le=0.99,
    )
    google_cloud_vision_timeout_seconds: float = Field(default=15.0, gt=0, le=30)
    google_cloud_vision_max_image_bytes: int = Field(
        default=6 * 1024 * 1024,
        ge=1024,
        le=10 * 1024 * 1024,
    )

    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="HEREWEGO_",
        case_sensitive=False,
        extra="ignore",
    )

    @property
    def cors_origins(self) -> list[str]:
        return [
            origin.strip()
            for origin in self.allowed_origins.split(",")
            if origin.strip()
        ]

    @property
    def cors_origin_regex(self) -> str | None:
        if self.environment == "production":
            return None
        return r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$"

    @property
    def docs_url(self) -> str | None:
        return None if self.environment == "production" else "/docs"

    @property
    def redoc_url(self) -> str | None:
        return None if self.environment == "production" else "/redoc"


@lru_cache
def get_settings() -> Settings:
    return Settings()
