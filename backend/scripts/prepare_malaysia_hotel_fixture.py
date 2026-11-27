"""Build a traceable 100-hotel Malaysia catalogue from OpenStreetMap data."""

from __future__ import annotations

import csv
import json
import math
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any


BACKEND_ROOT = Path(__file__).resolve().parents[1]
OSM_SOURCE = (
    BACKEND_ROOT / "evaluation" / "fixtures" / "malaysia_hotels_osm_raw.json"
)
BASE_HOTELS_SOURCE = BACKEND_ROOT / "app" / "data" / "raw" / "hotels_raw.csv"
OUTPUT_CSV = (
    BACKEND_ROOT / "app" / "data" / "raw" / "malaysia_hotels_100.csv"
)
OUTPUT_CASES = (
    BACKEND_ROOT / "evaluation" / "fixtures" / "malaysia_100_hotel_cases.json"
)

TARGET_BY_REGION = {
    "Peninsular Malaysia": 70,
    "Sarawak": 15,
    "Sabah and Labuan": 15,
}
MAX_PER_NEAREST_CITY = 8


@dataclass(frozen=True, slots=True)
class CityReference:
    name: str
    state: str
    latitude: float
    longitude: float


CITY_REFERENCES = (
    CityReference("Kuala Lumpur", "Kuala Lumpur", 3.1390, 101.6869),
    CityReference("Petaling Jaya", "Selangor", 3.1073, 101.6067),
    CityReference("Shah Alam", "Selangor", 3.0738, 101.5183),
    CityReference("Putrajaya", "Putrajaya", 2.9264, 101.6964),
    CityReference("Cyberjaya", "Selangor", 2.9213, 101.6559),
    CityReference("Kuala Selangor", "Selangor", 3.3370, 101.2520),
    CityReference("Port Dickson", "Negeri Sembilan", 2.5225, 101.7963),
    CityReference("Seremban", "Negeri Sembilan", 2.7297, 101.9381),
    CityReference("Melaka", "Melaka", 2.1896, 102.2501),
    CityReference("Johor Bahru", "Johor", 1.4927, 103.7414),
    CityReference("Desaru", "Johor", 1.5400, 104.2700),
    CityReference("Muar", "Johor", 2.0442, 102.5689),
    CityReference("Batu Pahat", "Johor", 1.8548, 102.9325),
    CityReference("Kuantan", "Pahang", 3.8077, 103.3260),
    CityReference("Cameron Highlands", "Pahang", 4.4721, 101.3760),
    CityReference("Genting Highlands", "Pahang", 3.4230, 101.7930),
    CityReference("Tioman Island", "Pahang", 2.8060, 104.1700),
    CityReference("Kuala Terengganu", "Terengganu", 5.3296, 103.1370),
    CityReference("Perhentian Islands", "Terengganu", 5.9000, 102.7400),
    CityReference("Kota Bharu", "Kelantan", 6.1254, 102.2381),
    CityReference("Ipoh", "Perak", 4.5975, 101.0901),
    CityReference("Taiping", "Perak", 4.8520, 100.7410),
    CityReference("Pangkor Island", "Perak", 4.2275, 100.5577),
    CityReference("George Town", "Penang", 5.4141, 100.3288),
    CityReference("Batu Ferringhi", "Penang", 5.4690, 100.2450),
    CityReference("Alor Setar", "Kedah", 6.1248, 100.3678),
    CityReference("Langkawi", "Kedah", 6.3500, 99.8000),
    CityReference("Kuching", "Sarawak", 1.5533, 110.3592),
    CityReference("Sri Aman", "Sarawak", 1.2376, 111.4621),
    CityReference("Sibu", "Sarawak", 2.2873, 111.8305),
    CityReference("Mukah", "Sarawak", 2.8990, 112.0910),
    CityReference("Bintulu", "Sarawak", 3.1713, 113.0419),
    CityReference("Miri", "Sarawak", 4.3995, 113.9914),
    CityReference("Limbang", "Sarawak", 4.7500, 115.0000),
    CityReference("Labuan", "Labuan", 5.2830, 115.2300),
    CityReference("Kota Kinabalu", "Sabah", 5.9804, 116.0735),
    CityReference("Keningau", "Sabah", 5.3370, 116.1600),
    CityReference("Kundasang", "Sabah", 6.0170, 116.5940),
    CityReference("Kudat", "Sabah", 6.8900, 116.8400),
    CityReference("Sandakan", "Sabah", 5.8400, 118.1179),
    CityReference("Lahad Datu", "Sabah", 5.0220, 118.3280),
    CityReference("Semporna", "Sabah", 4.4818, 118.6112),
    CityReference("Tawau", "Sabah", 4.2498, 117.8871),
)


def normalize(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value)
    ascii_value = "".join(
        character
        for character in decomposed
        if not unicodedata.combining(character)
    )
    return re.sub(r"[^a-z0-9]+", " ", ascii_value.lower()).strip()


def clean(value: object) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def element_coordinates(element: dict[str, Any]) -> tuple[float, float] | None:
    latitude = element.get("lat")
    longitude = element.get("lon")
    center = element.get("center", {})
    if latitude is None and isinstance(center, dict):
        latitude = center.get("lat")
    if longitude is None and isinstance(center, dict):
        longitude = center.get("lon")
    if not isinstance(latitude, (int, float)) or not isinstance(
        longitude, (int, float)
    ):
        return None
    return float(latitude), float(longitude)


def region_for(longitude: float) -> str:
    if longitude < 109:
        return "Peninsular Malaysia"
    if longitude < 115.1:
        return "Sarawak"
    return "Sabah and Labuan"


def nearest_city(latitude: float, longitude: float) -> CityReference:
    return min(
        CITY_REFERENCES,
        key=lambda city: _haversine_km(
            latitude,
            longitude,
            city.latitude,
            city.longitude,
        ),
    )


def _haversine_km(
    latitude_a: float,
    longitude_a: float,
    latitude_b: float,
    longitude_b: float,
) -> float:
    radius_km = 6371.0
    phi_a = math.radians(latitude_a)
    phi_b = math.radians(latitude_b)
    delta_phi = math.radians(latitude_b - latitude_a)
    delta_lambda = math.radians(longitude_b - longitude_a)
    haversine = (
        math.sin(delta_phi / 2) ** 2
        + math.cos(phi_a)
        * math.cos(phi_b)
        * math.sin(delta_lambda / 2) ** 2
    )
    return 2 * radius_km * math.asin(math.sqrt(haversine))


def quality_score(tags: dict[str, Any]) -> int:
    score = 0
    if tags.get("addr:city"):
        score += 8
    if tags.get("addr:street"):
        score += 6
    if tags.get("addr:state"):
        score += 4
    if tags.get("website") or tags.get("contact:website"):
        score += 4
    if tags.get("phone") or tags.get("contact:phone"):
        score += 2
    if tags.get("brand") or tags.get("operator"):
        score += 2
    if tags.get("stars"):
        score += 1
    return score


def existing_names() -> set[str]:
    with BASE_HOTELS_SOURCE.open(newline="", encoding="utf-8") as source:
        return {
            normalize(row["name"])
            for row in csv.DictReader(source)
            if normalize(row.get("name", ""))
        }


def build_candidates(elements: list[dict[str, Any]]) -> list[dict[str, Any]]:
    excluded_names = existing_names()
    seen_names: set[str] = set()
    candidates: list[dict[str, Any]] = []

    for element in elements:
        tags = element.get("tags", {})
        if not isinstance(tags, dict):
            continue
        name = clean(tags.get("name"))
        normalized_name = normalize(name)
        coordinates = element_coordinates(element)
        if (
            len(name) < 4
            or not re.search(r"[A-Za-z]", name)
            or normalized_name in {"hotel", "resort", "motel", "inn"}
            or normalized_name in excluded_names
            or normalized_name in seen_names
            or coordinates is None
        ):
            continue

        latitude, longitude = coordinates
        city_reference = nearest_city(latitude, longitude)
        city = clean(
            tags.get("addr:city")
            or tags.get("addr:town")
            or tags.get("addr:village")
            or city_reference.name
        )
        state = clean(tags.get("addr:state") or city_reference.state)
        address_parts = [
            clean(tags.get("addr:housenumber")),
            clean(tags.get("addr:street")),
            clean(tags.get("addr:postcode")),
        ]
        street_address = ", ".join(part for part in address_parts if part)
        if not street_address:
            street_address = f"Hotel location near {city}"

        osm_type = clean(element.get("type"))
        osm_id = int(element["id"])
        region = region_for(longitude)
        seen_names.add(normalized_name)
        candidates.append(
            {
                "hotel_id": f"osm-{osm_type}-{osm_id}",
                "name": name,
                "street_address": street_address,
                "city": city,
                "state": state,
                "latitude": latitude,
                "longitude": longitude,
                "rating": 0.0,
                "tags": "",
                "aliases": f"{name} {city}|{name} Malaysia",
                "nearest_city": city_reference.name,
                "region": region,
                "quality_score": quality_score(tags),
                "osm_type": osm_type,
                "osm_id": osm_id,
            }
        )

    return candidates


def select_balanced(candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
    selected: list[dict[str, Any]] = []
    for region, target in TARGET_BY_REGION.items():
        region_candidates = sorted(
            (candidate for candidate in candidates if candidate["region"] == region),
            key=lambda candidate: (
                -candidate["quality_score"],
                normalize(candidate["name"]),
                candidate["osm_id"],
            ),
        )
        city_counts: Counter[str] = Counter()
        region_selection: list[dict[str, Any]] = []
        deferred: list[dict[str, Any]] = []
        for candidate in region_candidates:
            city = candidate["nearest_city"]
            if city_counts[city] >= MAX_PER_NEAREST_CITY:
                deferred.append(candidate)
                continue
            region_selection.append(candidate)
            city_counts[city] += 1
            if len(region_selection) == target:
                break

        if len(region_selection) < target:
            selected_ids = {candidate["hotel_id"] for candidate in region_selection}
            for candidate in deferred:
                if candidate["hotel_id"] in selected_ids:
                    continue
                region_selection.append(candidate)
                if len(region_selection) == target:
                    break

        if len(region_selection) != target:
            raise RuntimeError(
                f"Only {len(region_selection)} usable records found for {region}; "
                f"{target} are required."
            )
        selected.extend(region_selection)

    return sorted(selected, key=lambda candidate: normalize(candidate["name"]))


def write_csv(selected: list[dict[str, Any]]) -> None:
    fieldnames = [
        "hotel_id",
        "name",
        "street_address",
        "city",
        "state",
        "latitude",
        "longitude",
        "rating",
        "tags",
        "aliases",
    ]
    with OUTPUT_CSV.open("w", newline="", encoding="utf-8") as target:
        writer = csv.DictWriter(target, fieldnames=fieldnames)
        writer.writeheader()
        for candidate in selected:
            writer.writerow({field: candidate[field] for field in fieldnames})


def write_cases(
    selected: list[dict[str, Any]],
    source_payload: dict[str, Any],
) -> None:
    osm_metadata = source_payload.get("osm3s", {})
    payload = {
        "title": "Week 5 Malaysia 100-hotel local search evaluation",
        "purpose": (
            "Verify that 100 Malaysian hotel names resolve from SQLite without "
            "calling Google Places, then repeat the same cases to prove stable "
            "local reuse."
        ),
        "hotel_count": len(selected),
        "source": {
            "provider": "OpenStreetMap contributors",
            "licence": "ODbL 1.0",
            "copyright_url": "https://www.openstreetmap.org/copyright",
            "malaysia_relation_id": 2108121,
            "osm_data_timestamp": osm_metadata.get("timestamp_osm_base"),
        },
        "region_counts": dict(Counter(item["region"] for item in selected)),
        "cases": [
            {
                "case_id": f"MY-{index:03d}",
                "query": candidate["name"],
                "expected_hotel_id": candidate["hotel_id"],
                "expected_name": candidate["name"],
                "city": candidate["city"],
                "state": candidate["state"],
                "region": candidate["region"],
                "osm_url": (
                    f"https://www.openstreetmap.org/{candidate['osm_type']}/"
                    f"{candidate['osm_id']}"
                ),
            }
            for index, candidate in enumerate(selected, start=1)
        ],
    }
    OUTPUT_CASES.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def main() -> None:
    source_payload = json.loads(OSM_SOURCE.read_text(encoding="utf-8"))
    elements = source_payload.get("elements", [])
    if not isinstance(elements, list):
        raise RuntimeError("The OpenStreetMap source does not contain an element list.")

    selected = select_balanced(build_candidates(elements))
    if len(selected) != 100:
        raise RuntimeError(f"Expected 100 hotels, selected {len(selected)}.")

    write_csv(selected)
    write_cases(selected, source_payload)
    region_counts = Counter(item["region"] for item in selected)
    print(
        f"Prepared {len(selected)} Malaysian hotel fixtures at {OUTPUT_CSV}. "
        f"Regions: {dict(region_counts)}"
    )


if __name__ == "__main__":
    main()
