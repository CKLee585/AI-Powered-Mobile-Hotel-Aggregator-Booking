"""Infer geographic context from traceable Google Cloud Vision evidence."""

from __future__ import annotations

from dataclasses import dataclass
import re

from app.services.vision import VisionEvidence


@dataclass(frozen=True, slots=True)
class ImageLocationContext:
    region_code: str | None = None
    label: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    source: str = "not_detected"

    @property
    def has_signal(self) -> bool:
        return bool(
            self.region_code
            or self.label
            or (self.latitude is not None and self.longitude is not None)
        )

    def cache_key(self, query: str) -> str:
        if self.region_code:
            return f"{query} region {self.region_code}"
        if self.latitude is not None and self.longitude is not None:
            return f"{query} geo {self.latitude:.3f} {self.longitude:.3f}"
        return query


@dataclass(frozen=True, slots=True)
class _RegionRule:
    code: str
    label: str
    patterns: tuple[str, ...]
    bounds: tuple[tuple[float, float, float, float], ...]


_REGION_RULES = (
    _RegionRule(
        "CN",
        "China",
        (
            r"\bchina\b",
            r"\bshanghai\b(?!\s+(?:street|road)\b)",
            r"\bbeijing\b",
            r"\bshenzhen\b",
            r"\bguangzhou\b",
            r"\bchengdu\b",
            r"中国|中國|上海|北京|深圳|广州|廣州",
        ),
        # City bounds only: a country-sized rectangle overlaps other regions.
        ((30.7, 31.6, 120.8, 122.0), (39.5, 40.5, 115.5, 117.5)),
    ),
    _RegionRule(
        "HK",
        "Hong Kong",
        (
            r"\bhong\s+kong\b",
            r"\bkowloon\b",
            r"\btsim\s+sha\s+tsui\b",
            r"\bwan\s+chai\b",
            r"\bmong\s+kok\b",
            r"\bcauseway\s+bay\b",
            r"\+852\b",
            r"\bhkd\b",
            r"hk\$",
            r"香港",
            r"九龍|九龙",
        ),
        ((22.10, 22.60, 113.80, 114.50),),
    ),
    _RegionRule(
        "SG",
        "Singapore",
        (
            r"\bsingapore\b",
            r"\bmarina\s+bay\b",
            r"\bsentosa\b",
            r"\borchard\s+road\b",
            r"\+65\b",
            r"\bsgd\b",
        ),
        ((1.15, 1.50, 103.55, 104.10),),
    ),
    _RegionRule(
        "MY",
        "Malaysia",
        (
            r"\bmalaysia\b",
            r"\bkuala\s+lumpur\b",
            r"\bselangor\b",
            r"\bpenang\b",
            r"\bjohor\s+bahru\b",
            r"\bpetaling\s+jaya\b",
            r"\bputrajaya\b",
            r"\blangkawi\b",
            r"\+60\b",
            r"\bmyr\b",
        ),
        (
            (0.80, 7.60, 99.45, 104.70),
            (0.80, 7.60, 109.40, 119.50),
        ),
    ),
    _RegionRule(
        "JP",
        "Japan",
        (
            r"\bjapan\b",
            r"\btokyo\b",
            r"\bosaka\b",
            r"\bkyoto\b",
            r"\bshinjuku\b",
            r"\bshibuya\b",
            r"\+81\b",
            r"\bjpy\b",
            r"日本|東京|大阪|京都",
        ),
        ((24.0, 46.0, 122.0, 146.0),),
    ),
    _RegionRule(
        "TH",
        "Thailand",
        (
            r"\bthailand\b",
            r"\bbangkok\b",
            r"\bphuket\b",
            r"\bchiang\s+mai\b",
            r"\bsukhumvit\b",
            r"\+66\b",
            r"\bthb\b",
        ),
        ((5.50, 20.50, 97.00, 106.00),),
    ),
    _RegionRule(
        "TW",
        "Taiwan",
        (
            r"\btaiwan\b",
            r"\btaipei\b",
            r"\bkaohsiung\b",
            r"\+886\b",
            r"台灣|臺灣|台北|臺北|高雄",
        ),
        ((21.80, 25.50, 119.90, 122.10),),
    ),
    _RegionRule(
        "KR",
        "South Korea",
        (
            r"\bsouth\s+korea\b",
            r"\bseoul\b",
            r"\bbusan\b",
            r"\+82\b",
            r"대한민국|서울|부산",
        ),
        ((33.0, 39.0, 124.0, 132.0),),
    ),
    _RegionRule(
        "ID",
        "Indonesia",
        (
            r"\bindonesia\b",
            r"\bjakarta\b",
            r"\bbali\b",
            r"\bdenpasar\b",
            r"\+62\b",
            r"\bidr\b",
        ),
        ((-11.5, 6.5, 94.0, 141.5),),
    ),
)


def detect_image_location(evidence: VisionEvidence) -> ImageLocationContext:
    textual_location, textual_score = _detect_textual_location(evidence)
    for landmark in evidence.landmark_locations:
        region_code = _region_for_coordinates(
            landmark.latitude,
            landmark.longitude,
        )
        has_conflict = (
            textual_location.region_code is not None
            and textual_location.region_code != region_code
        )
        if has_conflict and (region_code is None or textual_score >= 7):
            return ImageLocationContext(
                region_code=textual_location.region_code,
                label=textual_location.label,
                source=f"{textual_location.source}_over_landmark_conflict",
            )
        return ImageLocationContext(
            region_code=region_code,
            label=_label_for_region(region_code) or landmark.description or None,
            latitude=landmark.latitude,
            longitude=landmark.longitude,
            source="landmark_coordinates",
        )

    return textual_location


def _detect_textual_location(
    evidence: VisionEvidence,
) -> tuple[ImageLocationContext, int]:

    weighted_sources = (
        (evidence.landmark_clues, 5, "landmark_name"),
        (evidence.web_clues, 4, "web_detection"),
        (evidence.matching_page_titles, 3, "matching_web_page"),
        (evidence.text_clues, 2, "ocr_text"),
        (evidence.logo_clues, 1, "logo_text"),
    )
    scores = {rule.code: 0 for rule in _REGION_RULES}
    strongest_source: dict[str, tuple[int, str]] = {}
    for clues, weight, source_name in weighted_sources:
        source_text = " ".join(clues).casefold()
        if not source_text:
            continue
        for rule in _REGION_RULES:
            matched_patterns = sum(
                bool(re.search(pattern, source_text, re.IGNORECASE))
                for pattern in rule.patterns
            )
            if not matched_patterns:
                continue
            scores[rule.code] += weight * matched_patterns
            previous = strongest_source.get(rule.code)
            if previous is None or weight > previous[0]:
                strongest_source[rule.code] = (weight, source_name)

    ranked = sorted(scores.items(), key=lambda item: item[1], reverse=True)
    if not ranked or ranked[0][1] < 3:
        return ImageLocationContext(), 0
    if len(ranked) > 1 and ranked[0][1] == ranked[1][1]:
        return ImageLocationContext(), 0

    region_code = ranked[0][0]
    score = ranked[0][1]
    source = strongest_source.get(region_code, (0, "not_detected"))[1]
    return (
        ImageLocationContext(
            region_code=region_code,
            label=_label_for_region(region_code),
            source=source,
        ),
        score,
    )


def address_region(address: str) -> str | None:
    """Use address text for conflict checks, not fuzzy hotel-name similarity."""
    location, _ = _detect_textual_location(VisionEvidence(web_clues=(address,)))
    return location.region_code


def _region_for_coordinates(latitude: float, longitude: float) -> str | None:
    for rule in _REGION_RULES:
        if any(
            min_lat <= latitude <= max_lat and min_lon <= longitude <= max_lon
            for min_lat, max_lat, min_lon, max_lon in rule.bounds
        ):
            return rule.code
    return None


def _label_for_region(region_code: str | None) -> str | None:
    return next(
        (rule.label for rule in _REGION_RULES if rule.code == region_code),
        None,
    )
