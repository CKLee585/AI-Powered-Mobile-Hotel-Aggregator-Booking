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
            r"\bgeorge\s*town\b",
            r"\bjohor(?:\s+bahru)?\b",
            r"\bpetaling\s+jaya\b",
            r"\bsubang(?:\s+jaya)?\b",
            r"\bshah\s+alam\b",
            r"\bbandar\s+sunway\b",
            r"\bputrajaya\b",
            r"\bcyberjaya\b",
            r"\bsepang\b",
            r"\blangkawi\b",
            r"\bpahang\b",
            r"\bgenting(?:\s+highlands?)?\b",
            r"\bbentong\b",
            r"\bcameron\s+highlands?\b",
            r"\btanah\s+rata\b",
            r"\bbrinchang\b",
            r"\bringlet\b",
            r"\bkuantan\b",
            r"\bcherating\b",
            r"\btioman\b",
            r"\bsabah\b",
            r"\bkota\s+kinabalu\b",
            r"\bsandakan\b",
            r"\bsarawak\b",
            r"\bkuching\b",
            r"\bmiri\b",
            r"\bmelaka\b",
            r"\bmalacca\b",
            r"\bperak\b",
            r"\bipoh\b",
            r"\btaiping\b",
            r"\bpangkor\b",
            r"\bkedah\b",
            r"\bkelantan\b",
            r"\bkota\s+bharu\b",
            r"\bterengganu\b",
            r"\bredang\b",
            r"\bperhentian\b",
            r"\bnegeri\s+sembilan\b",
            r"\bport\s+dickson\b",
            r"\bseremban\b",
            r"\bperlis\b",
            r"\blabuan\b",
            r"\bdesaru\b",
            r"\+60\b",
            r"\bmyr\b",
        ),
        (
            (0.80, 7.60, 99.45, 104.70),
            (0.80, 7.60, 109.40, 119.50),
        ),
    ),
    _RegionRule(
        "MO",
        "Macau",
        (
            r"\bmacau\b",
            r"\bmacao\b",
            r"\bcotai\b",
            r"\+853\b",
            r"澳門|澳门",
        ),
        ((22.10, 22.22, 113.52, 113.60),),
    ),
    _RegionRule(
        "AU",
        "Australia",
        (
            r"\baustralia\b",
            r"\bsydney\b",
            r"\bmelbourne\b",
            r"\bbrisbane\b",
            r"\bperth\b",
            r"\bgold\s+coast\b",
            r"\bsurfers\s+paradise\b",
            r"\+61\b",
            r"\baud\b",
        ),
        ((-44.0, -10.0, 112.0, 154.0),),
    ),
    _RegionRule(
        "VN",
        "Vietnam",
        (
            r"\bvietnam\b",
            r"\bhanoi\b",
            r"\bho\s+chi\s+minh\b",
            r"\bda\s+nang\b",
            r"\bnha\s+trang\b",
            r"\bphu\s+quoc\b",
            r"\+84\b",
            r"\bvnd\b",
        ),
        ((8.2, 23.4, 102.1, 109.6),),
    ),
    _RegionRule(
        "GB",
        "United Kingdom",
        (
            r"\bunited\s+kingdom\b",
            r"\blondon\b",
            r"\bmanchester\b",
            r"\bedinburgh\b",
            r"\+44\b",
            r"\bgbp\b",
        ),
        ((49.8, 60.9, -8.2, 1.8),),
    ),
    _RegionRule(
        "AE",
        "United Arab Emirates",
        (
            r"\bunited\s+arab\s+emirates\b",
            r"\bdubai\b",
            r"\babu\s+dhabi\b",
            r"\+971\b",
            r"\baed\b",
        ),
        ((22.5, 26.2, 51.4, 56.5),),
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


_GENERIC_LISTICLE_PATTERN = re.compile(
    r"(?:\b(?:top|best)\s+\d+\b|\b\d+\s+best\b|\b5[\s-]?star\s+hotels\b|"
    r"\bfive[\s-]?star\s+hotels\b|\b(?:china|luxury|best)\s+5[\s-]?star\s+hotel\b|"
    r"\bhow\s+to\b|\bideas\s*[-|]\s*pinterest\b|\bwill\s+leave\s+you\b|"
    r"\bshocked\s+by\b|\bwhat\s+\$\d+\s+gets\b|"
    r"\bcommercial\s+(?:metal\s+)?building\b)",
    re.IGNORECASE,
)

_BRAND_STOP_WORDS = {
    "the",
    "and",
    "for",
    "hotel",
    "hotels",
    "resort",
    "resorts",
    "inn",
    "lodge",
    "motel",
    "suite",
    "suites",
    "hostel",
    "building",
    "tower",
    "plaza",
    "china",
    "hong",
    "kong",
    "malaysia",
    "singapore",
    "japan",
    "thailand",
    "taiwan",
    "korea",
    "indonesia",
    "macau",
    "australia",
    "vietnam",
}


def _ocr_logo_anchor_tokens(evidence: VisionEvidence) -> set[str]:
    tokens: set[str] = set()
    for clue in (*evidence.logo_clues, *evidence.text_clues):
        for token in re.findall(r"[a-z0-9]+", clue.casefold()):
            if len(token) >= 3 and token not in _BRAND_STOP_WORDS:
                tokens.add(token)
    return tokens


def _detect_textual_location(
    evidence: VisionEvidence,
) -> tuple[ImageLocationContext, int]:
    anchor_tokens = _ocr_logo_anchor_tokens(evidence)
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
        if not clues:
            continue
        if source_name in ("web_detection", "matching_web_page"):
            for clue in clues:
                clue_text = clue.casefold()
                if not clue_text:
                    continue
                is_listicle = bool(_GENERIC_LISTICLE_PATTERN.search(clue_text))
                clue_tokens = set(re.findall(r"[a-z0-9]+", clue_text))
                matches_brand = bool(anchor_tokens and anchor_tokens.intersection(clue_tokens))
                effective_weight = weight
                if is_listicle and not matches_brand:
                    effective_weight = 1
                elif matches_brand:
                    effective_weight = weight + 3
                for rule in _REGION_RULES:
                    matched_patterns = sum(
                        bool(re.search(pattern, clue_text, re.IGNORECASE))
                        for pattern in rule.patterns
                    )
                    if not matched_patterns:
                        continue
                    scores[rule.code] += effective_weight * min(matched_patterns, 2)
                    previous = strongest_source.get(rule.code)
                    if previous is None or effective_weight > previous[0]:
                        strongest_source[rule.code] = (effective_weight, source_name)
        else:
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


def coordinates_region(latitude: float, longitude: float) -> str | None:
    """Infer region code from verified coordinates when address lacks country text."""
    return _region_for_coordinates(latitude, longitude)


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
