import re
import unicodedata
from typing import Sequence

from rapidfuzz import fuzz
from rapidfuzz.distance import Levenshtein

from app.schemas import HotelCandidate, HotelRecord
from app.services.catalog import CachedHotelMatch, HotelCatalog
from app.services.places import PlaceCandidate


class RankingService:
    """Deterministic Week 3 ranking that can later wrap live providers."""

    ranking_version = "week3-rapidfuzz-places-v3"

    def __init__(self, catalog: HotelCatalog) -> None:
        self._catalog = catalog

    def search_text(
        self,
        query: str,
        required_tags: set[str],
        limit: int,
        place_candidates: Sequence[PlaceCandidate] = (),
    ) -> list[HotelCandidate]:
        normalized_query = _normalize(query)
        ranked: list[HotelCandidate] = []

        for hotel in self._catalog.hotels:
            if required_tags and not required_tags.issubset(set(hotel.tags)):
                continue
            local_confidence = self._text_confidence(normalized_query, hotel)
            place_signal = self._place_signal(hotel, place_candidates)
            confidence = _combine_confidence(local_confidence, place_signal)
            ranked.append(_to_candidate(hotel, confidence))

        ranked.sort(
            key=lambda candidate: (candidate.match_confidence, candidate.rating),
            reverse=True,
        )
        return ranked[:limit]

    def rank_cached_text(
        self,
        query: str,
        required_tags: set[str],
        matches: Sequence[CachedHotelMatch],
        limit: int,
    ) -> list[HotelCandidate]:
        """Rank persisted Google Places matches without another network call."""
        normalized_query = _normalize(query)
        ranked: list[HotelCandidate] = []

        for match in matches:
            hotel = match.hotel
            if required_tags and not required_tags.issubset(set(hotel.tags)):
                continue
            local_confidence = self._text_confidence(normalized_query, hotel)
            provider_confidence = 0.76 + (0.22 * match.query_relevance)
            ranked.append(
                _to_candidate(
                    hotel,
                    max(local_confidence, provider_confidence),
                )
            )

        ranked.sort(
            key=lambda candidate: (candidate.match_confidence, candidate.rating),
            reverse=True,
        )
        return ranked[:limit]

    def is_reliable_text_match(
        self,
        query: str,
        candidate: HotelCandidate,
        confidence_threshold: float,
    ) -> bool:
        if candidate.match_confidence >= confidence_threshold:
            return True

        hotel = self._catalog.find(candidate.id)
        if hotel is None:
            return False
        normalized_query = _normalize(query)
        searchable_texts = [
            _normalize(hotel.name),
            _normalize(hotel.address),
            *map(_normalize, hotel.search_aliases),
        ]
        return any(
            normalized_query == text or normalized_query in text
            for text in searchable_texts
        )

    def rank_visual_candidates(
        self,
        visual_hints: list[str],
        limit: int,
        place_candidates: Sequence[PlaceCandidate] = (),
    ) -> list[HotelCandidate]:
        normalized_hints = tuple(
            dict.fromkeys(
                hint
                for hint in map(_normalize, visual_hints)
                if _is_informative_visual_hint(hint)
            )
        )
        if not normalized_hints:
            return []

        candidates: list[HotelCandidate] = []
        for hotel in self._catalog.hotels:
            hotel_texts = [
                _normalize(hotel.name),
                _normalize(hotel.address),
                *map(_normalize, hotel.search_aliases),
            ]
            hint_scores = sorted(
                (
                    max(
                        _visual_similarity(hint, hotel_text)
                        for hotel_text in hotel_texts
                    )
                    for hint in normalized_hints
                ),
                reverse=True,
            )
            weights = (0.70, 0.20, 0.10)
            selected_scores = hint_scores[: len(weights)]
            selected_weights = weights[: len(selected_scores)]
            similarity = sum(
                score * weight
                for score, weight in zip(selected_scores, selected_weights)
            ) / sum(selected_weights)
            local_confidence = min(0.22 + (0.74 * (similarity / 100)), 0.96)
            if not _has_primary_name_evidence(normalized_hints, hotel):
                local_confidence = min(local_confidence, 0.68)
            if _contains_non_hotel_landmark_clue(normalized_hints):
                local_confidence = min(local_confidence, 0.68)
            place_signal = self._place_signal(hotel, place_candidates)
            confidence = _combine_confidence(local_confidence, place_signal)
            candidates.append(_to_candidate(hotel, confidence))

        candidates.sort(
            key=lambda candidate: (candidate.match_confidence, candidate.rating),
            reverse=True,
        )
        return candidates[:limit]

    def _text_confidence(self, query: str, hotel: HotelRecord) -> float:
        name = _normalize(hotel.name)
        address = _normalize(hotel.address)
        aliases = [_normalize(alias) for alias in hotel.search_aliases]
        tags = [tag.replace("_", " ") for tag in hotel.tags]

        if query == name or query in aliases:
            return 0.99
        if name.startswith(query) or any(alias.startswith(query) for alias in aliases):
            return 0.95
        if query in name or any(query in alias for alias in aliases):
            return 0.91
        if query in address:
            return 0.84
        if any(query in tag for tag in tags):
            return 0.78

        candidate_texts = [name, address, *aliases]
        fuzzy_similarity = max(
            _rapidfuzz_similarity(query, candidate) for candidate in candidate_texts
        )
        token_overlap = _token_overlap(query, " ".join(candidate_texts))
        confidence = max(
            0.32 + (0.64 * (fuzzy_similarity / 100)),
            0.45 + (0.42 * token_overlap),
        )
        return round(min(max(confidence, 0.05), 0.89), 4)

    def _place_signal(
        self,
        hotel: HotelRecord,
        places: Sequence[PlaceCandidate],
    ) -> float:
        hotel_names = [_normalize(hotel.name), *map(_normalize, hotel.search_aliases)]
        hotel_address = _normalize(hotel.address)
        best_signal = 0.0

        for place in places:
            place_name = _normalize(place.name)
            place_address = _normalize(place.formatted_address)
            name_similarity = max(
                fuzz.WRatio(hotel_name, place_name) for hotel_name in hotel_names
            )
            address_similarity = (
                fuzz.token_set_ratio(hotel_address, place_address)
                if hotel_address and place_address
                else 0
            )
            identity_similarity = (
                (0.78 * name_similarity) + (0.22 * address_similarity)
            ) / 100
            if identity_similarity < 0.55:
                continue
            best_signal = max(
                best_signal,
                identity_similarity * place.query_relevance,
            )

        return min(max(best_signal, 0), 1)


def _normalize(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value)
    ascii_value = "".join(
        character for character in decomposed if not unicodedata.combining(character)
    )
    return re.sub(r"[^a-z0-9]+", " ", ascii_value.lower()).strip()


def _token_overlap(query: str, candidate: str) -> float:
    query_tokens = set(query.split())
    if not query_tokens:
        return 0
    return len(query_tokens.intersection(candidate.split())) / len(query_tokens)


def _rapidfuzz_similarity(query: str, candidate: str) -> float:
    weighted_ratio = fuzz.WRatio(query, candidate)
    token_set_ratio = fuzz.token_set_ratio(query, candidate)
    partial_ratio = fuzz.partial_ratio(query, candidate)
    levenshtein_ratio = Levenshtein.normalized_similarity(query, candidate) * 100
    blended_score = (
        (0.45 * weighted_ratio)
        + (0.25 * token_set_ratio)
        + (0.20 * partial_ratio)
        + (0.10 * levenshtein_ratio)
    )
    return max(blended_score, token_set_ratio, partial_ratio * 0.97)


def _is_informative_visual_hint(hint: str) -> bool:
    distinctive_hint = _strip_visual_generic_tokens(hint)
    return len(distinctive_hint) >= 3 and not distinctive_hint.isdigit()


def _visual_similarity(hint: str, candidate: str) -> float:
    distinctive_hint = _strip_visual_generic_tokens(hint)
    distinctive_candidate = _strip_visual_generic_tokens(candidate)
    if not distinctive_hint or not distinctive_candidate:
        return 0
    return max(
        fuzz.ratio(distinctive_hint, distinctive_candidate),
        fuzz.WRatio(distinctive_hint, distinctive_candidate),
        fuzz.token_set_ratio(distinctive_hint, distinctive_candidate),
        Levenshtein.normalized_similarity(
            distinctive_hint,
            distinctive_candidate,
        )
        * 100,
    )


def _strip_visual_generic_tokens(value: str) -> str:
    generic_tokens = {
        "bandar",
        "building",
        "centre",
        "city",
        "entrance",
        "hotel",
        "jalan",
        "kl",
        "klcc",
        "kuala",
        "lobby",
        "lumpur",
        "malaysia",
        "parking",
        "persiaran",
        "resort",
        "restaurant",
        "selangor",
        "sentral",
        "stesen",
        "welcome",
    }
    return " ".join(
        token for token in value.split() if token not in generic_tokens
    )


def _has_primary_name_evidence(
    normalized_hints: Sequence[str],
    hotel: HotelRecord,
) -> bool:
    name_tokens = [
        token
        for token in _strip_visual_generic_tokens(_normalize(hotel.name)).split()
        if len(token) >= 3
    ]
    clue_tokens = [
        token
        for hint in normalized_hints
        for token in _strip_visual_generic_tokens(hint).split()
        if len(token) >= 3
    ]
    if not name_tokens or not clue_tokens:
        return False

    return any(
        max(
            fuzz.ratio(name_token, clue_token),
            Levenshtein.normalized_similarity(name_token, clue_token) * 100,
        )
        >= 78
        for name_token in name_tokens
        for clue_token in clue_tokens
    )


def _contains_non_hotel_landmark_clue(normalized_hints: Sequence[str]) -> bool:
    tokens = {
        token
        for hint in normalized_hints
        for token in hint.split()
    }
    hotel_type_tokens = {
        "hostel",
        "hotel",
        "inn",
        "lodge",
        "motel",
        "resort",
        "suite",
        "suites",
    }
    landmark_tokens = {
        "airport",
        "lagoon",
        "mall",
        "park",
        "pyramid",
        "shopping",
        "station",
        "terminal",
        "tower",
    }
    return bool(tokens.intersection(landmark_tokens)) and not bool(
        tokens.intersection(hotel_type_tokens)
    )


def _combine_confidence(local_confidence: float, place_signal: float) -> float:
    if place_signal <= 0:
        return local_confidence
    corroboration = (1 - local_confidence) * 0.30 * place_signal
    return round(min(local_confidence + corroboration, 0.99), 4)


def _to_candidate(hotel: HotelRecord, confidence: float) -> HotelCandidate:
    return HotelCandidate(
        id=hotel.id,
        name=hotel.name,
        address=hotel.address,
        rating=hotel.rating,
        match_confidence=round(confidence, 4),
        tags=hotel.tags,
    )
