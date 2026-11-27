from datetime import datetime, timezone

import pytest

from app.schemas.hotel import ProviderOffer
from app.services.booking_links import resolve_stay_dates
from app.services.dashboard import normalize_price
from app.services.provider_offers import OfferSearch, ProviderResult


@pytest.mark.parametrize(
    "source,mock,retrieved,status",
    [
        ("sample", True, True, "match"),
        ("sandbox", False, True, "match"),
        (None, False, True, "match"),
        ("live", True, True, "match"),
        ("live", False, False, "match"),
        ("live", False, True, "error"),
    ],
)
def test_unverified_rates_are_removed_from_public_response(
    source, mock, retrieved, status
):
    offer = ProviderOffer(
        id="quote",
        hotel_id="hotel",
        provider="Agoda",
        price_per_night=321,
        currency="MYR",
        fee_note="Taxes excluded",
        retrieved_at=datetime.now(timezone.utc) if retrieved else None,
        is_mock=mock,
        external_url="https://www.agoda.com/hotel/test",
    )
    row = ProviderResult(
        provider="Agoda", status=status, detail="Rate", offer=offer, rate_source=source
    )
    assert row.offer is None and row.rate_source is None
    assert row.status == "unverified"
    start, end = resolve_stay_dates()
    assert normalize_price(row, OfferSearch(checkin=start, checkout=end)) is None
