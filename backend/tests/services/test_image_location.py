from app.api.v1.router import _visual_location_matches
from app.services.image_location import detect_image_location
from app.services.vision import VisionEvidence, VisionLandmarkLocation


def _matches_local_malaysian_hotel(location) -> bool:
    return _visual_location_matches(
        "Jalan Sultan Ismail, Kuala Lumpur, Malaysia",
        location,
        coordinates=(3.1478, 101.7130),
    )


def test_shanghai_web_clues_are_not_treated_as_local_malaysia():
    location = detect_image_location(
        VisionEvidence(web_clues=("J Hotel, Shanghai Tower",))
    )
    assert location.region_code == "CN"
    assert not _matches_local_malaysian_hotel(location)


def test_shanghai_street_in_hong_kong_is_not_china_location():
    location = detect_image_location(
        VisionEvidence(web_clues=("555 Shanghai Street, Hong Kong",))
    )
    assert location.region_code == "HK"


def test_hong_kong_web_evidence_overrides_malaysia_catalogue_scope() -> None:
    location = detect_image_location(
        VisionEvidence(
            text_clues=("CORDIS",),
            web_clues=("Cordis, Hong Kong", "Mong Kok"),
            matching_page_titles=("Cordis Hong Kong hotel",),
        )
    )

    assert location.region_code == "HK"
    assert location.label == "Hong Kong"
    assert location.source == "web_detection"
    assert not _matches_local_malaysian_hotel(location)


def test_landmark_coordinates_have_highest_location_priority() -> None:
    location = detect_image_location(
        VisionEvidence(
            text_clues=("Malaysia",),
            landmark_locations=(
                VisionLandmarkLocation(
                    description="Victoria Harbour",
                    latitude=22.2933,
                    longitude=114.1696,
                ),
            ),
        )
    )

    assert location.region_code == "HK"
    assert location.label == "Hong Kong"
    assert location.source == "landmark_coordinates"
    assert location.latitude == 22.2933


def test_hotel_identity_overrides_an_unknown_conflicting_landmark() -> None:
    location = detect_image_location(
        VisionEvidence(
            text_clues=("Shangri-La", "香格里拉"),
            web_clues=("hong kong shangri la",),
            matching_page_titles=("Kowloon Shangri-La, Hong Kong | Official Site",),
            landmark_locations=(
                VisionLandmarkLocation(
                    description="Harpa Concert Hall And Conference Centre",
                    latitude=64.1500,
                    longitude=-21.9326,
                ),
            ),
        )
    )

    assert location.region_code == "HK"
    assert location.label == "Hong Kong"
    assert location.source == "web_detection_over_landmark_conflict"
    assert location.latitude is None
    assert location.longitude is None


def test_single_ocr_location_word_is_not_treated_as_certain_country() -> None:
    location = detect_image_location(VisionEvidence(text_clues=("Hong Kong Hotel",)))

    assert location.region_code is None
    assert location.source == "not_detected"


def test_unknown_foreign_landmark_coordinates_still_block_local_results() -> None:
    location = detect_image_location(
        VisionEvidence(
            landmark_locations=(
                VisionLandmarkLocation(
                    description="Overseas landmark",
                    latitude=40.7580,
                    longitude=-73.9855,
                ),
            ),
        )
    )

    assert location.region_code is None
    assert location.source == "landmark_coordinates"
    assert not _matches_local_malaysian_hotel(location)


def test_malaysian_pahang_and_highland_addresses_match_malaysia() -> None:
    genting_loc = detect_image_location(
        VisionEvidence(
            web_clues=("genting skyworlds hotel", "Resorts World Genting"),
            landmark_locations=(
                VisionLandmarkLocation("Genting Highlands", 3.4233, 101.7928),
            ),
        )
    )
    assert genting_loc.region_code == "MY"
    assert _visual_location_matches(
        "Genting Highlands, 69000 Genting Highlands, Pahang",
        genting_loc,
        coordinates=(3.4218, 101.7936),
    )
    assert _visual_location_matches(
        "Batu 39, Jalan Besar, Tanah Rata, 39000 Tanah Rata, Pahang",
        genting_loc,
        coordinates=(4.4813, 101.3771),
    )


def test_coordinate_fallback_matches_region_when_address_has_no_country() -> None:
    my_loc = detect_image_location(
        VisionEvidence(web_clues=("Cameron Highlands Resort",))
    )
    assert my_loc.region_code == "MY"
    assert _visual_location_matches(
        "Lot 12, Rural Hilltop Road",
        my_loc,
        coordinates=(4.4813, 101.3771),
    )
    assert not _visual_location_matches(
        "Lot 12, Rural Hilltop Road",
        my_loc,
        coordinates=None,
    )


def test_brand_anchored_hong_kong_entity_beats_china_listicle_titles() -> None:
    location = detect_image_location(
        VisionEvidence(
            text_clues=("Shangri-La", "香格里拉"),
            logo_clues=("Shangri-La Hotels and Resorts",),
            web_clues=(
                "china 5 star hotel",
                "Kowloon Shangri-La, Hong Kong",
                "The Peninsula Hong Kong",
                "Hotel",
                "Nadaman at Kowloon Shangri-La, Hong Kong",
                "Sheraton Grand Shanghai Pudong Hotel & Residences",
            ),
            matching_page_titles=(
                "China's 5-Star Hotels Will Leave You Speechless! - YouTube",
                "What $100 Gets You in a Chinese 5-Star Hotel - YouTube",
                "The 65 Best China 5-Star and Luxury Hotels",
            ),
        )
    )
    assert location.region_code == "HK"
    assert location.label == "Hong Kong"
