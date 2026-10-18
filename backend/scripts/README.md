# Backend Utility Scripts

| Script | Purpose |
| --- | --- |
| `prepare_dataset.py` | Normalizes raw hotel records, removes duplicates, validates offer data, and rebuilds the generated SQLite and JSON catalogue files |
| `start_local_backend.sh` | Checks the Python environment and Google Cloud credentials before starting FastAPI on port 8000 |

Start the Cloud Vision backend with:

```bash
./backend/scripts/start_local_backend.sh
```

Keep one-off experiments outside this folder. A script belongs here only when
another developer can run it again to produce a documented project output.
