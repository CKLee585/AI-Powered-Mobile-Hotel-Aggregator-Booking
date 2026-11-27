# Search and Candidate-Ranking Evaluation

This folder contains the controlled evidence set for the Week 4 overlap between
text-search ranking and camera-assisted hotel identification.

## Files

| Path | Developer purpose |
| --- | --- |
| `fixtures/week4_candidate_cases.json` | Human-readable text queries and simulated Google Cloud Vision clues with the expected hotel identity |
| `results/week4_candidate_ranking.json` | Generated top-1, top-3 and mean reciprocal rank evidence, including every candidate order and confidence value |
| `../scripts/evaluate_candidate_ranking.py` | Re-runs the cases against the current ranking algorithm without calling Google or consuming API quota |
| `fixtures/malaysia_hotels_osm_raw.json` | Retained OpenStreetMap source records and attribution metadata for the Malaysian fixture |
| `fixtures/malaysia_100_hotel_cases.json` | Exactly 100 expected local hotel identities, including region and source URLs |
| `results/week5_malaysia_100_hotels.json` | Generated first-pass and repeat-pass accuracy, latency, result-source, and cloud-fallback evidence |
| `../scripts/evaluate_malaysia_100_hotels.py` | Sends all 100 cases through the real FastAPI text-search route twice and fails if any Places fallback is attempted |

The fixture loads the five curated hotels from `app/data/hotels.json` and adds
two controlled same-brand Hilton distractors. These distractors verify that a
brand clue such as `HILTON` is not enough by itself and that supporting OCR
location evidence such as `KUALA LUMPUR` changes the ranking correctly.

Run the evaluation from `backend/`:

```bash
source .venv/bin/activate
python scripts/evaluate_candidate_ranking.py
```

The generated percentages describe only this disclosed, controlled case set.
They are development evidence, not a claim that Objective 1 has already been
met. The final Objective 1 study must run the same curated search inputs on the
prototype and the three selected existing platforms, record each correct hotel
position, and then determine whether the prototype's search accuracy is at
least three percentage points higher than the comparison result.

## Week 5 local-storage and repeat-search verification

Run from `backend/`:

```bash
source .venv/bin/activate
python scripts/prepare_malaysia_hotel_fixture.py
python scripts/prepare_dataset.py
python scripts/evaluate_malaysia_100_hotels.py
```

The selection is geographically balanced across 70 Peninsular Malaysia, 15
Sarawak, and 15 Sabah and Labuan records. Hotel identities come from
OpenStreetMap under the Open Database Licence. The evaluator overrides the
external Places adapter with a counter that cannot make a network request. It
then confirms that every exact hotel name is returned at rank one from SQLite
on both passes and that the fallback counter remains zero.

This is a controlled local-catalogue regression test. It proves that these 100
known text searches can be answered from persistent local storage without
Google Places cost. It does not measure unknown-hotel discovery, Google Cloud
Vision image recognition, or the final Objective 1 comparison against existing
search platforms.
