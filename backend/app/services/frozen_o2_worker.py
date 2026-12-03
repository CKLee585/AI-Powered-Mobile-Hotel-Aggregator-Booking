"""Local inference only. Accept the six pinned runtime artifacts, never uploaded models."""
import hashlib
import json
from pathlib import Path
import sys

ARTIFACTS = {
    "candidate.joblib": "2cdf265cf7265fb27010c4cf0ccb8ea99f3f6428a9e51bc36c6538dba0910723",
    "shared_sentiment.py": "a826ba354b6be1e318a9188c20dca3017caef40da9b2994cd1d062c89dc050c6",
    "review_cues.py": "62c41169faa247324e7e61f6d8d7f8ab5a9e8bf780b1cec13ef25e4c1e0a432c",
    "minilm_features.py": "0d232b422c8da83f232992708b26c3c48f33838120a93b9e3f956703f2aaf906",
    "silver_training/local_encoder/encoder.onnx": "4278337fd0ff3c68bfb6291042cad8ab363e1d9fbc43dcb499fe91c871902474",
    "silver_training/local_encoder/tokenizer.json": "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037",
}

if __name__ == "__main__":
    import joblib
    folder = Path(sys.argv[1]).resolve()
    for name, expected in ARTIFACTS.items():
        if hashlib.sha256((folder/name).read_bytes()).hexdigest() != expected:
            raise ValueError("Unexpected frozen artifact.")
    sys.path.append(str(folder))
    from shared_sentiment import classify, margins
    model = joblib.load(folder/"candidate.joblib")
    quotes = json.load(sys.stdin)
    labels = classify(margins(model, quotes), model["labels"], model["weights"])
    json.dump([{"label": str(label)} for label in labels], sys.stdout)
