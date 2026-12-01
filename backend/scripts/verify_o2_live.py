"""Audit O2 on real Google Places reviews.

Fetches live reviews for one hotel, runs the trained O2 study model on them and
prints every extracted quote with its review ID, author and predicted label, so
a person can check whether each quote supports the predicted aspect/polarity.

Usage (from backend/):
    HEREWEGO_O2_BUNDLE=/path/to/o2-study-export \
        PYTHONPATH=. .venv/bin/python scripts/verify_o2_live.py "Sunway Resort Hotel"

It refuses to run on a demo bundle: demo labels are invented and cannot be used
as evidence in the CP2 report.
"""

import asyncio
import json
import sys
from pathlib import Path

from app.api.v1.router import get_place_search_adapter
from app.core.config import get_settings
from app.services.review_insights import analyse, classifier


def main(hotel: str) -> int:
    settings = get_settings()
    bundle = settings.o2_bundle
    if bundle and Path(bundle, "candidate.joblib").is_file():
        print("Frozen O2 candidate: development macro-F1 0.7592; independent test pending.")
    elif bundle is None or not Path(bundle, "metrics.json").is_file():
        print("HEREWEGO_O2_BUNDLE must point to the unzipped o2-study export.")
        return 2
    else:
        metrics = json.loads(Path(bundle, "metrics.json").read_text())
        if metrics.get("demo") is not False:
            print("This is a DEMO bundle. Retrain with DEMO = False on real labelled data.")
            return 2
        print(f"Model test macro-F1: {metrics['test_macro_f1']:.3f} "
              f"(target 0.75 met: {metrics['target_0.75_met']}), "
              f"test sentences: {metrics['test_sentences']}")

    adapter = get_place_search_adapter(settings)
    if adapter.source_name != "google_places":
        print("Set HEREWEGO_PLACES_MODE=google so real reviews are used.")
        return 2

    async def fetch():
        found = await adapter.search_text(hotel, 1)
        if not found:
            return None, None
        return found[0], await adapter.get_details(found[0].place_id)

    place, details = asyncio.run(fetch())
    if details is None:
        print("No Google Places details returned.")
        return 1
    print(f"\n{place.name} ({place.place_id}): {len(details.reviews)} real reviews")

    result = analyse(details.reviews, bundle)
    print("status:", result["status"])
    classifier(bundle)  # fail early if the model cannot load
    for group in sorted(result["groups"], key=lambda g: (g["polarity"], g["aspect"])):
        print(f"\n[{group['polarity'].upper()}] {group['aspect']} "
              f"- {group['count']} review(s)")
        for item in group["evidence"]:
            print(f"   review {item['review_id'][-8:]} | {item['author']}: "
                  f"\"{item['quote']}\"")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1] if len(sys.argv) > 1 else "Sunway Resort Hotel"))
