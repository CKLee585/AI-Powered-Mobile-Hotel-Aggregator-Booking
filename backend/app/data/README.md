# Catalogue Data

The catalogue has a clear source-to-output path:

```text
raw CSV fixtures -> scripts/prepare_dataset.py -> SQLite and JSON outputs
```

| File | Type | Developer use |
| --- | --- | --- |
| `raw/hotels_raw.csv` | Editable source | Add or correct hotel names, aliases, addresses, coordinates, and tags |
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
database and therefore clears this runtime cache.

After editing either raw CSV file, run:

```bash
cd backend
python scripts/prepare_dataset.py
```

Do not manually patch the generated database or JSON files because the next
dataset build would overwrite those changes. Let the API manage the discovery
cache through its normal search flow.
