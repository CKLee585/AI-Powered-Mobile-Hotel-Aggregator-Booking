# O1 comparative evaluation protocol

Measure how often herewego, Booking.com, Agoda, and Trip.com return the expected
hotel in their first three results. The CP1 target is herewego's top-3 accuracy
at least **3.0 percentage points** above the arithmetic mean of the three
comparison platforms' accuracies.

1. Freeze the 12 text queries (T01–T12), expected hotel IDs and required tags in
   [the Week 4 fixture](fixtures/week4_candidate_cases.json). Use
   [the curated catalogue](../app/data/hotels.json) for hotel names and addresses.
   The 12 visual-clue cases stay in the O3 controlled test because they use a
   different input modality.
2. Start a fresh logged-out session on each comparison platform. Use the same
   device type, English locale, Malaysia search context and default ranking.
   Choose one future stay and occupancy for any site that requires them. Record
   the session date, platform surface, locale, stay dates and occupancy in the
   evidence log. Complete all four platform runs within the same observation
   window.
3. Enter each query verbatim, including typos. Submit it without picking an
   autocomplete suggestion or rewriting it. The herewego runner applies the
   fixture's required tags on T11 and T12. Use equivalent filters on each
   comparison platform when available and record the applied filters or their
   absence in `notes`. Treat differences in filter availability and available
   inventory as limitations of the comparison.
4. Record the first three distinct hotel properties in the default displayed
   order. Include ranked property cards in that list and skip navigation tiles,
   destination suggestions and duplicates. Match by property name and location
   to distinguish branches. Enter `1` if the expected hotel is in those three
   positions and `0` if a valid results page, including a confirmed empty result,
   omits it. Keep the observed names and rank or a dated evidence reference in
   `notes`; do not capture account details. Leave a cell blank for access
   errors, blocks, or unverified results and retry under the same settings.
5. Generate a working copy and fill only the three baseline columns using the
   observations. Run both commands from `backend/`.

   ```sh
   PYTHONPATH=. .venv/bin/python scripts/score_o1_comparative.py --fill-herewego evaluation/o1_observations.csv
   PYTHONPATH=. .venv/bin/python scripts/score_o1_comparative.py evaluation/o1_observations.csv
   ```

The fill command runs the local ranking service against the frozen fixture and
creates a new CSV. It preserves any existing baseline values when a source
CSV is supplied as the positional argument. Scoring requires all 12 unique
query ID/query pairs and all four binary observations on every row. A completed
score reports each platform's accuracy, mean baseline accuracy, the
percentage-point margin and the target decision. Report the case count and
study conditions alongside those results.
