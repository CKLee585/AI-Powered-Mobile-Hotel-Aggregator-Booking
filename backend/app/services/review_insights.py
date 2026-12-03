"""Group English source excerpts using the local, non-demo O2 study model."""

import json
import re
import subprocess
from pathlib import Path
from functools import lru_cache

ASPECTS = ("cleanliness", "location", "value", "safety", "service", "noise")
LABELS = {f"{a}/{p}" for a in ASPECTS for p in ("positive", "negative", "neutral")}


@lru_cache(maxsize=1)
def classifier(bundle):
    if bundle and (bundle / "candidate.joblib").is_file():
        def predict(texts, **kwargs):
            try:
                result = subprocess.run(
                    [str(bundle/".venv/bin/python"), "-I", str(Path(__file__).with_name("frozen_o2_worker.py")), str(bundle)],
                    input=json.dumps(texts), capture_output=True, text=True, timeout=30, check=True,
                )
            except subprocess.SubprocessError as exc:
                raise RuntimeError("Frozen review model unavailable.") from exc
            return json.loads(result.stdout)
        return predict
    if not bundle or json.loads((bundle / "metrics.json").read_text()).get("demo") is not False:
        raise ValueError("A study export is required.")
    from transformers import pipeline

    model = pipeline("text-classification", model=str((bundle / "model").resolve()),
                     model_kwargs={"local_files_only": True, "use_safetensors": True}, device=-1)
    if set(model.model.config.id2label.values()) != LABELS:
        raise ValueError("Unexpected study labels.")
    return model


def analyse(reviews, bundle):
    excerpts = []
    for review in reviews:
        language = review.original_language_code if review.original_text else review.language_code
        if (language or "").lower().split("-")[0] != "en":
            continue
        for quote in re.split(r"(?<=[.!?;])\s+|\s+but\s+", review.original_text or review.text, flags=re.I):
            if quote.strip():
                excerpts.append(dict(review_id=review.id, quote=quote.strip(), author=review.author.display_name))
    if not excerpts:
        return {"status": "empty", "groups": []}
    predict = classifier(bundle)
    predictions = predict([e["quote"] for e in excerpts], truncation=True, max_length=128)
    groups = {}
    for evidence, row in zip(excerpts, predictions, strict=True):
        if row["label"] not in LABELS:
            raise ValueError("Unexpected prediction.")
        aspect, polarity = row["label"].split("/")
        if polarity != "neutral":
            groups.setdefault((aspect, polarity), []).append(evidence)
    return {"status": "ready", "groups": [
        dict(aspect=a, polarity=p, evidence=items, count=len({i["review_id"] for i in items}))
        for (a, p), items in groups.items()]}
