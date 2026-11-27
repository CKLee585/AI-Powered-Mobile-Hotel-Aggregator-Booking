from datetime import date, datetime
from typing import Literal

from pydantic import Field

from app.schemas.hotel import OfferPriceBreakdown, StrictModel


class ReviewAuthor(StrictModel):
    display_name: str
    uri: str | None = None
    photo_uri: str | None = None


class PlaceReview(StrictModel):
    id: str
    text: str = ""
    language_code: str | None = None
    original_text: str | None = None
    original_language_code: str | None = None
    rating: float | None = Field(default=None, ge=0, le=5)
    published_at: datetime | None = None
    author: ReviewAuthor
    google_maps_uri: str | None = None


class PlaceDetails(StrictModel):
    place_id: str
    name: str = Field(min_length=1)
    address: str = Field(min_length=1)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    rating: float | None = Field(default=None, ge=0, le=5)
    user_rating_count: int | None = Field(default=None, ge=0)
    google_maps_uri: str | None = None
    business_status: str | None = None
    reviews: list[PlaceReview] = Field(default_factory=list)
    attributions: list[dict[str, str]] = Field(default_factory=list)


class DashboardHotel(StrictModel):
    place_id: str | None
    local_hotel_id: str | None
    name: str
    address: str
    latitude: float | None = None
    longitude: float | None = None
    rating: float | None = None
    user_rating_count: int | None = None
    google_maps_uri: str | None = None
    business_status: str | None = None
    source: Literal["google_places", "local_catalog"]
    retrieved_at: datetime | None = None
    attributions: list[dict[str, str]] = Field(default_factory=list)


class DashboardStay(StrictModel):
    checkin: date
    checkout: date
    nights: int
    adults: int
    rooms: int
    currency: Literal["MYR"] = "MYR"


class NormalizedPrice(StrictModel):
    currency: str
    nightly_all_rooms: float
    nightly_per_room: float
    displayed_stay_amount: float
    total_including_taxes: float | None
    tax_inclusion: Literal["included", "excluded", "unknown"]
    fee_note: str
    source: Literal["live", "cached"]
    retrieved_at: datetime
    expires_at: datetime | None = None
    data_source: Literal["provider_api", "google_hotels_serpapi"] = "provider_api"
    source_reference: str | None = None
    room_name: str | None = None
    conditions: list[str] = Field(default_factory=list)
    has_discount: bool = False
    booking_link_kind: Literal["quote", "property", "provider_search"] = "property"
    price_breakdown: OfferPriceBreakdown | None = None


class DashboardProvider(StrictModel):
    provider: str
    status: str
    detail: str
    redirect_url: str | None = None
    link_kind: Literal["property", "provider_search"] | None = None
    link_notice: str = (
        "Confirm the hotel, dates, guests and final charges on the provider."
    )
    price: NormalizedPrice | None = None
    unverified_filters: list[str] = Field(default_factory=list)


class DashboardReviews(StrictModel):
    status: Literal["live", "empty", "unavailable"]
    source: Literal["Google Places"] = "Google Places"
    items: list[PlaceReview] = Field(default_factory=list)
    retrieved_at: datetime | None = None
    returned_count: int = 0
    notice: str = (
        "Google Places returns up to five reviews, not the complete review history."
    )


class HotelDashboard(StrictModel):
    status: Literal["ok", "partial", "unavailable"]
    hotel: DashboardHotel | None
    stay: DashboardStay
    reviews: DashboardReviews
    providers: list[DashboardProvider]
    warnings: list[str] = Field(default_factory=list)
    booking_notice: str = "Bookings and payments take place on the external provider."
