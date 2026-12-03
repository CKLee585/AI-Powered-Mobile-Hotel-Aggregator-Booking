"""Fill prototype hits or score a completed Week 4 comparison sheet."""

import argparse
import csv
import json
import sys
from fractions import Fraction
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from scripts.evaluate_candidate_ranking import DEFAULT_CASES_PATH, evaluate

HIT_COLUMNS = ("herewego_top3_hit", "booking_top3_hit", "agoda_top3_hit", "trip_top3_hit")
FIELDS = ("query_id", "query", *HIT_COLUMNS, "notes")
TEMPLATE = BACKEND_ROOT / "evaluation" / "o1_comparative_template.csv"


def read_sheet(path, queries):
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.reader(source, strict=True)
        if next(reader, None) != list(FIELDS):
            raise ValueError("Expected the comparison template columns in order.")
        rows = {}
        for values in reader:
            if len(values) != len(FIELDS):
                raise ValueError(f"Line {reader.line_num}: wrong number of columns.")
            row = dict(zip(FIELDS, values))
            case_id = row["query_id"]
            if case_id in rows or queries.get(case_id) != row["query"]:
                raise ValueError(f"Line {reader.line_num}: duplicate or mismatched query ID/query.")
            rows[case_id] = row
        if rows.keys() != queries.keys():
            missing = ", ".join(sorted(queries.keys() - rows.keys()))
            raise ValueError(f"Missing curated query IDs: {missing}.")
        return list(rows.values())


def validate_hits(rows, *, filling=False):
    for row in rows:
        for column in HIT_COLUMNS:
            value = row[column]
            if value in {"0", "1"} or (filling and value == ""):
                continue
            raise ValueError(f"{row['query_id']}: {column} is blank or invalid. Enter 0 or 1.")


def score(rows):
    if not rows:
        raise ValueError("At least one comparison row is required.")
    validate_hits(rows)
    hits = [sum(int(row[column]) for row in rows) for column in HIT_COLUMNS]
    accuracy = [Fraction(100 * count, len(rows)) for count in hits]
    baseline = sum(accuracy[1:]) / 3
    margin = accuracy[0] - baseline
    return {
        "queries": len(rows),
        "top3_accuracy_pct": dict(zip(
            ("herewego", "Booking.com", "Agoda", "Trip.com"), map(float, accuracy)
        )),
        "average_baseline_accuracy_pct": float(baseline),
        "margin_pp": float(margin),
        "target_pp": 3.0,
        "target_met": margin >= 3,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path, nargs="?", default=TEMPLATE)
    parser.add_argument(
        "--fill-herewego", type=Path, metavar="OUTPUT",
        help="Write a new sheet containing verified prototype hits and existing baseline cells.",
    )
    args = parser.parse_args()
    try:
        fixture = json.loads(DEFAULT_CASES_PATH.read_text(encoding="utf-8"))
        queries = {case["id"]: case["query"] for case in fixture["text_cases"]}
        rows = read_sheet(args.csv, queries)
        if args.fill_herewego is not None:
            validate_hits(rows, filling=True)
            hits = {
                case["case_id"]: int(case["top_3_correct"])
                for case in evaluate()["cases"]["text"]
            }
            for row in rows:
                row["herewego_top3_hit"] = str(hits[row["query_id"]])
            with args.fill_herewego.open("x", encoding="utf-8", newline="") as output:
                writer = csv.DictWriter(output, fieldnames=FIELDS)
                writer.writeheader()
                writer.writerows(rows)
            print(f"Verified {len(hits)} prototype hits for {args.fill_herewego}.")
        else:
            print(json.dumps(score(rows), indent=2))
    except (OSError, ValueError, csv.Error) as error:
        parser.exit(2, f"Error: {error}\n")


if __name__ == "__main__":
    main()
