"""Run the Week 5 100-hotel search and local-reuse evaluation."""

from __future__ import annotations

import json
import math
from pathlib import Path
from time import perf_counter

from fastapi.testclient import TestClient

from app.api.v1.router import get_place_search_adapter
from app.main import app


BACKEND_ROOT = Path(__file__).resolve().parents[1]
CASES_PATH = (
    BACKEND_ROOT / "evaluation" / "fixtures" / "malaysia_100_hotel_cases.json"
)
RESULTS_PATH = (
    BACKEND_ROOT / "evaluation" / "results" / "week5_malaysia_100_hotels.json"
)


class CountingGooglePlacesAdapter:
    """Records accidental external fallbacks without making a network request."""

    source_name = "google_places"

    def __init__(self) -> None:
        self.call_count = 0

    async def search_text(
        self,
        query: str,
        limit: int,
        *,
        context: object | None = None,
    ) -> list[object]:
        self.call_count += 1
        return []


def percentile(values: list[float], percentage: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = max(0, math.ceil((percentage / 100) * len(ordered)) - 1)
    return ordered[index]


def run_pass(
    client: TestClient,
    cases: list[dict[str, object]],
    label: str,
) -> tuple[list[dict[str, object]], list[float]]:
    results: list[dict[str, object]] = []
    latencies_ms: list[float] = []
    for case in cases:
        started = perf_counter()
        response = client.post(
            "/api/v1/search/text",
            json={"query": case["query"], "limit": 3},
        )
        latency_ms = (perf_counter() - started) * 1000
        latencies_ms.append(latency_ms)
        payload = response.json()
        candidates = payload.get("candidates", []) if response.status_code == 200 else []
        returned_ids = [candidate["id"] for candidate in candidates]
        expected_hotel_id = case["expected_hotel_id"]
        results.append(
            {
                "case_id": case["case_id"],
                "query": case["query"],
                "expected_hotel_id": expected_hotel_id,
                "status_code": response.status_code,
                "result_source": payload.get("result_source"),
                "top_1_correct": bool(returned_ids)
                and returned_ids[0] == expected_hotel_id,
                "top_3_correct": expected_hotel_id in returned_ids,
                "returned_ids": returned_ids,
                "top_match_confidence": (
                    candidates[0]["match_confidence"] if candidates else None
                ),
                "latency_ms": round(latency_ms, 3),
                "pass": label,
            }
        )
    return results, latencies_ms


def pass_summary(
    results: list[dict[str, object]],
    latencies_ms: list[float],
) -> dict[str, object]:
    case_count = len(results)
    top_1_count = sum(bool(result["top_1_correct"]) for result in results)
    top_3_count = sum(bool(result["top_3_correct"]) for result in results)
    return {
        "cases": case_count,
        "top_1_correct": top_1_count,
        "top_1_accuracy": round(top_1_count / case_count, 4),
        "top_3_correct": top_3_count,
        "top_3_accuracy": round(top_3_count / case_count, 4),
        "average_latency_ms": round(sum(latencies_ms) / case_count, 3),
        "p95_latency_ms": round(percentile(latencies_ms, 95), 3),
        "local_result_count": sum(
            result["result_source"] == "local_catalog" for result in results
        ),
    }


def main() -> None:
    fixture = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    cases = fixture["cases"]
    if len(cases) != 100:
        raise RuntimeError(f"Expected 100 cases, found {len(cases)}.")

    places = CountingGooglePlacesAdapter()
    app.dependency_overrides[get_place_search_adapter] = lambda: places
    try:
        with TestClient(app) as client:
            first_results, first_latencies = run_pass(client, cases, "first")
            repeat_results, repeat_latencies = run_pass(client, cases, "repeat")
    finally:
        app.dependency_overrides.pop(get_place_search_adapter, None)

    first_summary = pass_summary(first_results, first_latencies)
    repeat_summary = pass_summary(repeat_results, repeat_latencies)
    payload = {
        "title": "Week 5 Malaysia 100-hotel local search evaluation results",
        "fixture": str(CASES_PATH.relative_to(BACKEND_ROOT)),
        "database": "app/data/herewego.db",
        "method": (
            "Each exact hotel-name query was sent through the FastAPI text-search "
            "route twice. A counting Google Places adapter made no network calls "
            "and recorded any attempted fallback."
        ),
        "first_pass": first_summary,
        "repeat_pass": repeat_summary,
        "external_place_search_calls": places.call_count,
        "api_saving_check_passed": places.call_count == 0,
        "all_cases_passed": (
            first_summary["top_1_correct"] == 100
            and repeat_summary["top_1_correct"] == 100
            and places.call_count == 0
        ),
        "cases": first_results,
        "repeat_cases": repeat_results,
    }
    RESULTS_PATH.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    print(
        "Evaluated 100 Malaysian hotels twice: "
        f"first-pass top-1={first_summary['top_1_accuracy']:.0%}, "
        f"repeat top-1={repeat_summary['top_1_accuracy']:.0%}, "
        f"external Places calls={places.call_count}."
    )
    if not payload["all_cases_passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
