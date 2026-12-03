"""Score complete participant responses using the Brooke SUS formula."""

import argparse
import csv
import json
import math
import statistics
from pathlib import Path

ITEMS = [f"q{index}" for index in range(1, 11)]
FIELDS = ["participant_id", *ITEMS, "completed_tasks", "notes"]
# Two-sided 95% Student t critical values for 1–30 degrees of freedom.
T_975 = (
    12.706205, 4.302653, 3.182446, 2.776445, 2.570582, 2.446912,
    2.364624, 2.306004, 2.262157, 2.228139, 2.200985, 2.178813,
    2.160369, 2.144787, 2.131450, 2.119905, 2.109816, 2.100922,
    2.093024, 2.085963, 2.079614, 2.073873, 2.068658, 2.063899,
    2.059539, 2.055529, 2.051831, 2.048407, 2.045230, 2.042272,
)


def critical_value(df):
    if df <= len(T_975):
        return T_975[df - 1]
    # Student t quantile expansion around the standard normal quantile.
    z = statistics.NormalDist().inv_cdf(0.975)
    return (
        z + (z**3 + z) / (4 * df)
        + (5 * z**5 + 16 * z**3 + 3 * z) / (96 * df**2)
        + (3 * z**7 + 19 * z**5 + 17 * z**3 - 15 * z) / (384 * df**3)
    )


def score(path):
    participants = {}
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.reader(source, strict=True)
        if next(reader, None) != FIELDS:
            raise ValueError("Expected the SUS template columns in order.")
        for values in reader:
            line = f"Line {reader.line_num}"
            if len(values) != len(FIELDS):
                raise ValueError(f"{line}: wrong number of columns.")
            row = dict(zip(FIELDS, values))
            participant = row["participant_id"].strip()
            if not participant or participant in participants:
                raise ValueError(f"{line}: participant_id must be nonblank and unique.")
            for item in ITEMS:
                if row[item] not in {"1", "2", "3", "4", "5"}:
                    raise ValueError(f"{line}: {item} must be an integer from 1 to 5.")
            if row["completed_tasks"] not in {"0", "1", "2", "3", "4", "5"}:
                raise ValueError(f"{line}: completed_tasks must be an integer from 0 to 5.")
            points = sum(
                int(row[item]) - 1 if index % 2 else 5 - int(row[item])
                for index, item in enumerate(ITEMS, 1)
            )
            participants[participant] = points * 2.5
    if not participants:
        raise ValueError("No participant responses. Enter at least one complete response.")

    scores = list(participants.values())
    n = len(scores)
    mean = statistics.mean(scores)
    sd = interval = None
    if n >= 2:
        sd = statistics.stdev(scores)
        half_width = critical_value(n - 1) * sd / math.sqrt(n)
        interval = [mean - half_width, mean + half_width]
    return {
        "participants": n,
        "participant_scores": participants,
        "mean_sus": mean,
        "sample_sd": sd,
        "min_sus": min(scores),
        "max_sus": max(scores),
        "mean_95_ci": interval,
        "target_sus": 70.0,
        "target_met": mean >= 70.0,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(score(args.csv), indent=2))
    except (OSError, ValueError, csv.Error) as error:
        parser.exit(2, f"Error: {error}\n")


if __name__ == "__main__":
    main()
