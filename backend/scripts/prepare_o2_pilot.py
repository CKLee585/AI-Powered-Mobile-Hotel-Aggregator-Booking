"""Create independent, blind annotation sheets from training data only."""
import csv
import random
import re
import sys
from pathlib import Path


def write(path, fields, rows):
    with path.open("x", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def build(root):
    rng = random.Random(22070593)
    with (root / "english_annotation_queue.csv").open(newline="") as stream:
        pool = [r for r in csv.DictReader(stream) if r["split"] == "train"]
    rng.shuffle(pool)
    selected, reviews, texts = [], set(), set()

    def take(reason, matches, limit):
        for row in pool:
            key = " ".join(row["text"].casefold().split())
            if not key or row["review_id"] in reviews or key in texts or not matches(row):
                continue
            selected.append((row, reason))
            reviews.add(row["review_id"])
            texts.add(key)
            if (limit := limit - 1) == 0:
                break

    for aspect, words in {
        "noise": r"\b(noise|noisy|quiet|soundproof\w*|traffic|earplugs?)\b",
        "cleanliness": r"\b(clean\w*|housekeeping|towels?|linen|dust\w*)\b",
        "safety": r"\b(safe\w*|secur\w*|locks?|guards?|keycards?)\b",
    }.items():
        for neutral in (True, False):
            take(aspect + (" source-neutral lead" if neutral else " text lead"),
                 lambda r: bool(re.search(words, r["text"], re.I))
                 and (not neutral or "neutral" in r["source_polarities"].split("|")), 4)
    for aspect in ("cleanliness","location","value","safety","service","noise"):
        for polarity in ("positive","negative","neutral"):
            pair = aspect + "/" + polarity
            take(pair, lambda r: pair in r["suggested_pairs"].split("|"), 2)
    take("random training example", lambda r: True, 60 - len(selected)) if len(selected)<60 else None
    rng.shuffle(selected)
    destination = root / "pilot_01"
    destination.mkdir(exist_ok=True)
    sheets, keys = [], []
    for n, (row, reason) in enumerate(selected, 1):
        item = f"P{n:03}"
        sheets.append(dict(item_id=item,text=row["text"],decision="",aspect="",polarity="",notes=""))
        keys.append(dict(item_id=item,hotel_id=row["hotel_id"],review_id=row["review_id"],
                         sentence_id=row["sentence_id"],split=row["split"],selection_reason=reason))
    for reviewer in ("A","B"):
        rng.shuffle(sheets)
        write(destination / f"reviewer_{reviewer}.csv", list(sheets[0]), sheets)
    write(destination / "coordinator_key.csv", list(keys[0]), keys)


if __name__ == "__main__":
    build(Path(sys.argv[1]))
