import csv
import json
import subprocess
import sys
from pathlib import Path

import pytest

KIT = Path(__file__).resolve().parents[2] / "evaluation/o3_usability_sus_kit"
TEMPLATE = KIT / "sus_responses_template.csv"
SCRIPT = KIT / "score_sus.py"


def run_scorer(path):
    return subprocess.run(
        [sys.executable, str(SCRIPT), str(path)],
        capture_output=True,
        text=True,
        check=False,
    )


def write_responses(tmp_path, ratings):
    path = tmp_path / "synthetic_sus.csv"
    path.write_bytes(TEMPLATE.read_bytes())
    with path.open("a", newline="", encoding="utf-8") as output:
        writer = csv.writer(output)
        for index, answers in enumerate(ratings, 1):
            writer.writerow([f"test-{index}", *answers, 5, ""])
    return path


@pytest.mark.parametrize(("ratings", "message"), [
    ([], "No participant responses"),
    ([[6] * 10], "q1 must be an integer from 1 to 5"),
    ([[0] * 10], "q1 must be an integer from 1 to 5"),
    ([[1] * 9 + [""]], "q10 must be an integer from 1 to 5"),
    ([[1] * 9], "wrong number of columns"),
])
def test_refuses_empty_and_invalid_rows(tmp_path, ratings, message):
    completed = run_scorer(write_responses(tmp_path, ratings))
    assert completed.returncode == 2
    assert message in completed.stderr
    assert not completed.stdout


def test_refuses_blank_physical_row(tmp_path):
    path = write_responses(tmp_path, [[3] * 10])
    with path.open("a", encoding="utf-8") as output:
        output.write("\n")
    completed = run_scorer(path)
    assert completed.returncode == 2
    assert "wrong number of columns" in completed.stderr


def test_brooke_reference_scores_and_sample_statistics(tmp_path):
    path = write_responses(tmp_path, [[5] * 10, [3] * 10, [5, 1] * 5])
    completed = run_scorer(path)
    assert completed.returncode == 0, completed.stderr
    report = json.loads(completed.stdout)
    assert report["participant_scores"] == {"test-1": 50.0, "test-2": 50.0, "test-3": 100.0}
    assert report["mean_sus"] == pytest.approx(200 / 3)
    assert report["sample_sd"] == pytest.approx(28.86751346)
    assert report["mean_95_ci"] == pytest.approx([-5.0442167, 138.37755])
    assert (report["min_sus"], report["max_sus"]) == (50.0, 100.0)
    assert report["target_met"] is False


def test_mean_70_meets_the_target(tmp_path):
    path = write_responses(tmp_path, [[5, 3] * 4 + [5, 5]])
    completed = run_scorer(path)
    assert completed.returncode == 0, completed.stderr
    report = json.loads(completed.stdout)
    assert report["mean_sus"] == 70.0
    assert report["target_met"] is True
    assert report["sample_sd"] is None
    assert report["mean_95_ci"] is None
