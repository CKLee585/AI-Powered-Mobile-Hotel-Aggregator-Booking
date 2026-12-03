"""Train an exploratory baseline and generate a standalone DistilBERT Colab notebook."""
import base64
import csv
import gzip
import json
import sys
from collections import Counter
from pathlib import Path

import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score
from sklearn.pipeline import make_pipeline

root = Path(sys.argv[1])
out = root / "silver_training"
out.mkdir(exist_ok=True)
rows = list(csv.DictReader((root / "english_annotation_queue.csv").open()))
reserved = {r["review_id"] for r in csv.DictReader((root / "pilot_01/coordinator_key.csv").open())}
norm = lambda s: " ".join(s.casefold().split())
freq = Counter(norm(r["text"]) for r in rows)
data = []
for r in rows:
    pair = r["suggested_pairs"]
    if (r["split"] not in ("train", "validation") or not pair or "|" in pair
            or "|" in r["source_quad_ids"] or freq[norm(r["text"])] != 1 or r["review_id"] in reserved):
        continue
    data.append([r["split"], r["text"], pair, r["review_id"], r["sentence_id"]])
train, val = ([r for r in data if r[0] == split] for split in ("train", "validation"))
model = make_pipeline(TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True),
                      LogisticRegression(class_weight="balanced", max_iter=500, random_state=42))
model.fit([r[1] for r in train], [r[2] for r in train])
labels = [f"{a}/{p}" for a in ("cleanliness","location","value","safety","service","noise")
          for p in ("negative","positive","neutral")]
pred = model.predict([r[1] for r in val])
report = {"method":"exploratory TF-IDF logistic regression", "labels":"weak, not human gold",
          "train":len(train), "validation":len(val), "test_used":False,
          "missing_train_labels":sorted(set(labels)-{r[2] for r in train}),
          "validation_macro_f1_fixed_18":f1_score([r[2] for r in val], pred, labels=labels, average="macro", zero_division=0)}
(out/"baseline_metrics.json").write_text(json.dumps(report, indent=2))
joblib.dump(model, out/"exploratory_baseline.joblib")
def cell(kind, source):
    c = dict(cell_type=kind, metadata={}, source=source.splitlines(True))
    if kind=="code":
        c.update(execution_count=None,outputs=[])
    return c
payload = base64.b64encode(gzip.compress(json.dumps(data).encode())).decode()
cells = [cell("markdown", "# Herewego O2: exploratory weak-label training\nSource: Tram Doan, HAMOS v4, DOI 10.17632/x46f4y4fpr.4 (CC BY 4.0). English excerpts filtered and labels provisionally mapped. Not a gold evaluation or deployable study export. Run all cells on a Colab GPU."),
         cell("code", '%pip -q install "transformers==4.57.1" accelerate datasets'),
         cell("code", "import base64,gzip,json\ndata=json.loads(gzip.decompress(base64.b64decode("+repr(payload)+")))\nlabels="+repr(labels)),
         cell("code", '''from datasets import Dataset
from transformers import AutoTokenizer, AutoModelForSequenceClassification, Trainer, TrainingArguments, DataCollatorWithPadding, set_seed
from sklearn.metrics import f1_score
set_seed(42)
name = "distilbert/distilbert-base-uncased"
tok = AutoTokenizer.from_pretrained(name)
def dataset(split):
    rows = [r for r in data if r[0] == split]
    return Dataset.from_dict(dict(**tok([r[1] for r in rows], truncation=True, max_length=128), labels=[labels.index(r[2]) for r in rows]))
model = AutoModelForSequenceClassification.from_pretrained(name, num_labels=len(labels), id2label=dict(enumerate(labels)), label2id={s:i for i,s in enumerate(labels)})
trainer = Trainer(model=model, args=TrainingArguments(output_dir="/content/o2-silver-run", num_train_epochs=3, learning_rate=2e-5, per_device_train_batch_size=16, save_strategy="no", report_to="none"), train_dataset=dataset("train"), data_collator=DataCollatorWithPadding(tok))
trainer.train()
result = trainer.predict(dataset("validation"))
print("Weak-label validation macro-F1 (18 classes, NOT the O2 study score):", f1_score(result.label_ids,result.predictions.argmax(1),labels=list(range(18)),average="macro",zero_division=0))
trainer.save_model("/content/o2-silver/model")
tok.save_pretrained("/content/o2-silver/model")
import shutil
from google.colab import files
files.download(shutil.make_archive("/content/o2-silver","zip","/content/o2-silver"))''')]
(out/"o2_auto_train.ipynb").write_text(json.dumps(dict(nbformat=4,nbformat_minor=4,metadata={"accelerator":"GPU","kernelspec":{"name":"python3","display_name":"Python 3"}},cells=cells)))
print(json.dumps(report))
