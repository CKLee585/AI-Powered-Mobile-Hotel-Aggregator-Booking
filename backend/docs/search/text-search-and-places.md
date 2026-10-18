# Week 3: Text Search, Matching and Disambiguation

## Purpose

The Week 3 search service converts a hotel name, alias, destination, landmark,
address clue or slightly misspelled phrase into a ranked list of hotel
candidates. It supports Objective 1 by making the candidate-ranking process
repeatable and measurable while keeping third-party credentials outside the
Android application.

## Search process

1. FastAPI validates the query length, allowed fields, requested filters and
   result limit through the `SearchQuery` schema.
2. The service normalizes case, accents, punctuation and repeated separators.
3. Exact canonical names and known aliases receive the strongest local score.
4. Prefix, contained-name, address and stay-quality matches receive explicit,
   lower scores so their ranking remains interpretable.
5. Other inputs are compared with RapidFuzz `WRatio`, `token_set_ratio`,
   `partial_ratio` and normalized Levenshtein similarity. This handles typos,
   partial names and changed word order more reliably than raw equality.
6. The service first checks whether the same normalized query already exists
   in `place_search_cache`. A cache hit returns its saved hotel identities
   without consuming another Google Places request.
7. If there is no cache hit, a sufficiently confident curated or discovered
   SQLite match is returned immediately.
8. When local confidence is too low and Google mode is active, the backend
   calls Places Text Search (New). Only lodging-type results with a stable place
   ID, hotel name and formatted address are accepted.
9. Accepted places are written to `discovered_hotels`, while their query order
   is written to `place_search_cache`. The response is returned immediately,
   and the same query uses SQLite on its next request.

The fuzzy score uses a weighted combination of WRatio, token-set similarity,
partial similarity and normalized Levenshtein similarity. For cached Google
results, the original provider relevance is combined with local text
similarity so that a confirmed place identity remains highly ranked on later
searches. Google records are stored separately and never overwrite curated
hotel rows or their evaluation tags.

## Mock and Google adapters

`MockPlaceSearchAdapter` is the default. It derives deterministic place records
from the controlled SQLite catalogue and performs no network request. This is
the mode used for automated tests, demonstrations and reproducible accuracy
experiments.

`GooglePlacesAdapter` implements Google Places Text Search (New) through the
backend only. It sends a POST request with `textQuery`, a hotel type filter,
language and region preferences. The field mask requests only the place ID,
display name, formatted address, rating and types. Authentication uses either
a restricted server-side API key or Application Default Credentials with a
quota-project header. Neither credential is returned to Flutter or stored in
source code.

Enable it only after enabling Places API (New) in a billing-enabled project:

```dotenv
HEREWEGO_PLACES_MODE=google
HEREWEGO_GOOGLE_PLACES_REGION_CODE=MY
HEREWEGO_GOOGLE_PLACES_LANGUAGE_CODE=en
```

With an empty API-key setting, the backend uses Application Default
Credentials. Provider or credential failures return HTTP 502 rather than being
misrepresented as an empty hotel result. Stay-quality tags are not inferred
for discovered hotels; those filters remain limited to records with verified
local tags.

## Evaluation cases

The automated tests cover the following Week 3 cases:

- canonical and partial name: `Sunway`;
- spelling error: `Sunwey Resor Hotel`;
- known alias: `klcc traders`;
- address disambiguation: `Jalan Pinang`;
- spelling and abbreviation: `Grand Hyat KL`;
- strict combinations of stay-quality filters;
- a top-three result contract;
- Google request method, endpoint, field mask, type filter and secret placement.
- an unknown hotel being persisted and reused without a second provider call;
- API-key and OAuth/ADC authentication header paths.

Run the evidence checks from `backend`:

```bash
source .venv/bin/activate
python -m pytest
```

No live Google call is made by the automated suite. The Google adapter is
tested with an in-memory HTTP transport so results are fast, repeatable and do
not consume API quota.
