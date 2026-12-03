import csv
import json
import subprocess
import sys

import pytest

from scripts.score_o1_comparative import BACKEND_ROOT, FIELDS, HIT_COLUMNS, TEMPLATE, score

SCRIPT = BACKEND_ROOT / "scripts/score_o1_comparative.py"


def run_scorer(*arguments):
    return subprocess.run(
        [sys.executable, str(SCRIPT), *map(str, arguments)],
        cwd=BACKEND_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.fixture
def filled_sheet(tmp_path):
    path = tmp_path / "comparative.csv"
    completed = run_scorer("--fill-herewego", path)
    assert completed.returncode == 0, completed.stderr
    with path.open(newline="", encoding="utf-8") as source:
        rows = list(csv.DictReader(source))
    assert len(rows) == 12
    assert all(row["herewego_top3_hit"] == "1" for row in rows)
    assert all(row[column] == "" for row in rows for column in HIT_COLUMNS[1:])
    return path, rows


def write_sheet(path, rows):
    with path.open("w", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def test_blank_baseline_refuses_scoring(filled_sheet):
    path, _ = filled_sheet
    completed = run_scorer(path)
    assert completed.returncode == 2
    assert "T01: booking_top3_hit is blank or invalid" in completed.stderr
    assert not completed.stdout


def test_scores_exact_accuracies_and_rejects_invalid_or_missing_rows(filled_sheet):
    path, rows = filled_sheet
    for index, row in enumerate(rows):
        row.update(booking_top3_hit=str(int(index > 0)),
                   agoda_top3_hit=str(int(index > 1)), trip_top3_hit="1")
    write_sheet(path, rows)
    completed = run_scorer(path)
    assert completed.returncode == 0, completed.stderr
    report = json.loads(completed.stdout)
    assert report["top3_accuracy_pct"] == pytest.approx({
        "herewego": 100, "Booking.com": 100 * 11 / 12,
        "Agoda": 100 * 10 / 12, "Trip.com": 100,
    })
    assert report["average_baseline_accuracy_pct"] == pytest.approx(100 * 33 / 36)
    assert report["margin_pp"] == pytest.approx(100 * 3 / 36)
    assert report["target_met"] is True

    rows[-1]["agoda_top3_hit"] = "2"
    write_sheet(path, rows)
    assert "agoda_top3_hit is blank or invalid" in run_scorer(path).stderr
    write_sheet(path, rows[:-1])
    assert "Missing curated query IDs: T12" in run_scorer(path).stderr


@pytest.mark.parametrize(("baseline_hits", "target_met"), [(67, True), (68, False)])
def test_target_is_inclusive_and_uses_unrounded_margin(baseline_hits, target_met):
    rows = [
        dict(zip(HIT_COLUMNS, [str(int(index < 70)), *[str(int(index < baseline_hits))] * 3]))
        for index in range(100)
    ]
    report = score(rows)
    assert report["margin_pp"] == 70 - baseline_hits
    assert report["target_met"] is target_met


def test_fill_never_overwrites_an_existing_csv(tmp_path):
    path = tmp_path / "observations.csv"
    path.write_bytes(TEMPLATE.read_bytes())
    completed = run_scorer(path, "--fill-herewego", path)
    assert completed.returncode == 2
    assert path.read_bytes() == TEMPLATE.read_bytes()
