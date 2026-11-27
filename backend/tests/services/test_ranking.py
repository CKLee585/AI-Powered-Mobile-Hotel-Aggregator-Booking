from app.schemas import HotelRecord
from app.services.ranking import RankingService
from app.services.catalog import CachedHotelMatch


def test_cached_image_score_is_not_boosted_by_text_search():
    hotel = HotelRecord(
        id="hotel", name="Example Hotel", address="Shanghai, China", rating=4.0
    )
    ranking = RankingService(StaticCatalog([hotel]))
    results = ranking.rank_cached_visual([CachedHotelMatch(hotel, 0.61)], 3)
    assert results[0].match_confidence == 0.61


class StaticCatalog:
    def __init__(self, hotels: list[HotelRecord]) -> None:
        self.hotels = tuple(hotels)

    def find(self, hotel_id: str) -> HotelRecord | None:
        return next(
            (hotel for hotel in self.hotels if hotel.id == hotel_id),
            None,
        )


def test_visual_ranking_uses_location_to_disambiguate_same_brand_hotels() -> None:
    catalog = StaticCatalog(
        [
            HotelRecord(
                id="hilton-kl",
                name="Hilton Kuala Lumpur",
                address="Kuala Lumpur Sentral, Kuala Lumpur",
                rating=4.6,
            ),
            HotelRecord(
                id="hilton-petaling-jaya",
                name="Hilton Petaling Jaya",
                address="Petaling Jaya, Selangor",
                rating=4.5,
            ),
            HotelRecord(
                id="hilton-shah-alam",
                name="Hilton Shah Alam Glenmarie",
                address="Shah Alam, Selangor",
                rating=4.4,
            ),
        ]
    )
    ranking = RankingService(catalog)  # type: ignore[arg-type]

    candidates = ranking.rank_visual_candidates(
        ["HILTON", "KUALA LUMPUR"],
        limit=3,
    )

    assert candidates[0].id == "hilton-kl"
    assert candidates[0].match_confidence >= 0.82
    assert candidates[0].match_confidence - candidates[1].match_confidence >= 0.08


def test_visual_ranking_tolerates_a_split_and_misread_hotel_name() -> None:
    catalog = StaticCatalog(
        [
            HotelRecord(
                id="grand-hyatt-kl",
                name="Grand Hyatt Kuala Lumpur",
                address="Jalan Pinang, Kuala Lumpur City Centre",
                rating=4.7,
            ),
            HotelRecord(
                id="traders-kl",
                name="Traders Hotel Kuala Lumpur",
                address="Kuala Lumpur City Centre",
                rating=4.6,
            ),
        ]
    )
    ranking = RankingService(catalog)  # type: ignore[arg-type]

    candidates = ranking.rank_visual_candidates(
        ["GRANO", "HYATT", "KUALA LUMPUR"],
        limit=2,
    )

    assert candidates[0].id == "grand-hyatt-kl"
    assert candidates[0].match_confidence >= 0.82
