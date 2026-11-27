# Catalogue Data

The catalogue has a clear source-to-output path:

```text
raw CSV fixtures -> scripts/prepare_dataset.py -> SQLite and JSON outputs
```

| File | Type | Developer use |
| --- | --- | --- |
| `raw/hotels_raw.csv` | Editable source | Add or correct the original controlled hotel names, aliases, addresses, coordinates, and tags |
| `raw/malaysia_hotels_100.csv` | Generated local fixture | Stores 100 traceable Malaysian hotel records produced from the retained OpenStreetMap source data |
| `raw/provider_offers_raw.csv` | Editable source | Add controlled mock provider offers used by the prototype |
| `schema.sql` | Editable source | Defines the SQLite tables, relationships, and indexes |
| `herewego.db` | Generated output | Runtime catalogue queried by the FastAPI service |
| `hotels.json` | Generated output | Human-readable fixture useful for inspection and adapter testing |
| `cleaning_report.json` | Generated output | Records cleaning, duplicate-removal, and export counts |

At runtime, the same SQLite file also contains `discovered_hotels` and
`place_search_cache`. These tables store validated Google Places identities and
the normalized query that found them. They are deliberately separate from the
curated `hotels` table, so live user searches cannot change the controlled
Objective 1 evaluation sample. Re-running the preparation script rebuilds the
catalogue and migrates valid runtime discovery and query-cache rows into the new
database.

To regenerate the 100-hotel fixture, rebuild the database, and verify every
local search twice, run:

```bash
cd backend
python scripts/prepare_malaysia_hotel_fixture.py
python scripts/prepare_dataset.py
python scripts/evaluate_malaysia_100_hotels.py
```

Do not manually patch the generated database or JSON files because the next
dataset build would overwrite those changes. Let the API manage the separate
runtime discovery cache through its normal search flow. The persistent
100-hotel fixture is based on OpenStreetMap rather than copied Google Places
content, so repeated fixture searches do not consume Places quota.
