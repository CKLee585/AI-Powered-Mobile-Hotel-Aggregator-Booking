"""Generate the controlled Week 4 candidate-ranking evidence report."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Callable, Sequence

from app.schemas import HotelCandidate, HotelRecord
from app.services.ranking import RankingService


BACKEND_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CASES_PATH = (
    BACKEND_ROOT / "evaluation" / "fixtures" / "week4_candidate_cases.json"
)
DEFAULT_OUTPUT_PATH = (
    BACKEND_ROOT / "evaluation" / "results" / "week4_candidate_ranking.json"
)
CURATED_HOTELS_PATH = BACKEND_ROOT / "app" / "data" / "hotels.json"


class ControlledCatalog:
    """Read-only catalogue used only for deterministic evaluation."""

    def __init__(self, hotels: Sequence[HotelRecord]) -> None:
        self.hotels = tuple(hotels)

    def find(self, hotel_id: str) -> HotelRecord | None:
        return next(
            (hotel for hotel in self.hotels if hotel.id == hotel_id),
            None,
        )


def evaluate(
    cases_path: Path = DEFAULT_CASES_PATH,
) -> dict[str, object]:
    fixture = json.loads(cases_path.read_text(encoding="utf-8"))
    curated_rows = json.loads(CURATED_HOTELS_PATH.read_text(encoding="utf-8"))
    hotel_rows = [*curated_rows, *fixture.get("catalog_extensions", [])]
    catalog = ControlledCatalog(
        [HotelRecord.model_validate(row) for row in hotel_rows]
    )
    ranking = RankingService(catalog)  # type: ignore[arg-type]

    text_results = _evaluate_group(
        fixture["text_cases"],
        lambda case: ranking.search_text(
            case["query"],
            set(case.get("required_tags", [])),
            limit=3,
        ),
        input_key="query",
    )
    visual_results = _evaluate_group(
        fixture["visual_cases"],
        lambda case: ranking.rank_visual_candidates(
            case["clues"],
            limit=3,
        ),
        input_key="clues",
    )
    all_results = [*text_results, *visual_results]

    return {
        "dataset": fixture["dataset"],
        "dataset_version": fixture["version"],
        "ranking_version": ranking.ranking_version,
        "scope": (
            "Controlled local readiness evidence only. This report does not "
            "claim the Objective 1 comparison against existing platforms."
        ),
        "comparison_to_existing_platforms": "not_evaluated_in_week_4",
        "catalogue": {
            "curated_hotels": len(curated_rows),
            "controlled_disambiguation_distractors": len(
                fixture.get("catalog_extensions", [])
            ),
        },
        "metrics": {
            "text": _metrics(text_results),
            "visual_clues": _metrics(visual_results),
            "combined": _metrics(all_results),
        },
        "cases": {
            "text": text_results,
            "visual_clues": visual_results,
        },
    }


def _evaluate_group(
    cases: list[dict[str, object]],
    rank: Callable[[dict[str, object]], list[HotelCandidate]],
    *,
    input_key: str,
) -> list[dict[str, object]]:
    results: list[dict[str, object]] = []
    for case in cases:
        candidates = rank(case)
        expected_id = str(case["expected_hotel_id"])
        rank_position = next(
            (
                index
                for index, candidate in enumerate(candidates, start=1)
                if candidate.id == expected_id
            ),
            None,
        )
        results.append(
            {
                "case_id": case["id"],
                "input": case[input_key],
                "required_tags": case.get("required_tags", []),
                "expected_hotel_id": expected_id,
                "expected_rank": rank_position,
                "top_1_correct": rank_position == 1,
                "top_3_correct": rank_position is not None and rank_position <= 3,
                "ranked_candidates": [
                    {
                        "rank": index,
                        "hotel_id": candidate.id,
                        "name": candidate.name,
                        "match_confidence": candidate.match_confidence,
                    }
                    for index, candidate in enumerate(candidates, start=1)
                ],
            }
        )
    return results


def _metrics(results: list[dict[str, object]]) -> dict[str, object]:
    case_count = len(results)
    top_1_hits = sum(result["top_1_correct"] is True for result in results)
    top_3_hits = sum(result["top_3_correct"] is True for result in results)
    reciprocal_rank_sum = sum(
        1 / int(result["expected_rank"])
        for result in results
        if result["expected_rank"] is not None
    )
    return {
        "case_count": case_count,
        "top_1_hits": top_1_hits,
        "top_1_accuracy": round(top_1_hits / case_count, 4),
        "top_3_hits": top_3_hits,
        "top_3_accuracy": round(top_3_hits / case_count, 4),
        "mean_reciprocal_rank": round(reciprocal_rank_sum / case_count, 4),
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Evaluate controlled Week 4 text and visual ranking cases."
    )
    parser.add_argument(
        "--cases",
        type=Path,
        default=DEFAULT_CASES_PATH,
        help="Path to the controlled evaluation fixture.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT_PATH,
        help="Path for the generated JSON evidence report.",
    )
    arguments = parser.parse_args()

    report = evaluate(arguments.cases)
    arguments.output.parent.mkdir(parents=True, exist_ok=True)
    arguments.output.write_text(
        json.dumps(report, indent=2) + "\n",
        encoding="utf-8",
    )

    combined = report["metrics"]["combined"]  # type: ignore[index]
    print(f"Week 4 ranking report: {arguments.output}")
    print(
        "Combined controlled accuracy: "
        f"top-1={combined['top_1_accuracy']:.1%}, "
        f"top-3={combined['top_3_accuracy']:.1%}."
    )


if __name__ == "__main__":
    main()
