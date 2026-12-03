"""Prepare an annotation queue, not gold labels, from the official HAMOS v4 ZIP."""
import csv
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from zipfile import ZipFile


def suggest(q):
    code = q["taxonomy_code"]
    terms = " ".join(q[k] or "" for k in ("aspect_term", "opinion_term")).lower()
    hits = set()
    if code.startswith("SER_"):
        hits.add("service")
    if code == "EXP_VALUE":
        hits.add("value")
    if code in {"FAC_SECURITY", "EXP_SAFETY"}:
        hits.add("safety")
    for aspect, pattern in {
        "noise": r"\b(nois\w*|quiet|loud|soundproof\w*)\b",
        "cleanliness": r"\b(clean|cleanliness|spotless|dirty|filthy|dusty|hygien\w*)\b",
        "location": r"\b(locat\w*|centrally situated)\b",
    }.items():
        if re.search(pattern, terms):
            hits.add(aspect)
    return hits


def prepare(archive, destination):
    target = Path(destination)
    target.mkdir(parents=True, exist_ok=True)
    with ZipFile(archive) as z:
        def rows(suffix):
            name, = [n for n in z.namelist() if n.endswith("/" + suffix)]
            with z.open(name) as stream:
                return [json.loads(line) for line in stream if line.strip()]
        reviews = {r["source_review_id"]: r for r in rows("metadata/reviews.jsonl")}
        quads = defaultdict(list)
        for q in rows("annotations/quads.jsonl"):
            quads[q["segment_id"]].append(q)
        segments = rows("metadata/segments.jsonl")
    counts = Counter()
    splits = defaultdict(set)
    with (target / "english_annotation_queue.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["hotel_id","review_id","sentence_id","text","aspect","polarity","split",
                    "source_quad_ids","source_codes","source_polarities","suggested_pairs"])
        for s in segments:
            if s["language"] != "en":
                continue
            sid, rid = s["segment_id"], s["source_review_id"]
            r = reviews[rid]
            split = {"dev":"validation"}.get(r["split"], r["split"])
            splits[r["hotel_id"]].add(split)
            qs = quads[sid]
            pairs = sorted({(a,q["sentiment"]) for q in qs for a in suggest(q)})
            for a,p in pairs:
                counts[a,p,split] += 1
            w.writerow([r["hotel_id"],rid,sid,s["segment_text"],"","",split,
                        "|".join(q["quad_id"] for q in qs),"|".join(q["taxonomy_code"] for q in qs),
                        "|".join(q["sentiment"] for q in qs),"|".join("/".join(pair) for pair in pairs)])
    assert all(len(v)==1 for v in splits.values())
    with (target / "candidate_counts.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["suggested_aspect","source_polarity","train","validation","test"])
        for a in ("cleanliness","location","value","safety","service","noise"):
            for p in ("positive","negative","neutral"):
                w.writerow([a,p,*[counts[a,p,s] for s in ("train","validation","test")]])


if __name__ == "__main__":
    prepare(*sys.argv[1:])
