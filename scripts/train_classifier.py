"""Train the abusive/hateful-content classifier on a labelled dataset.

Works with any CSV/TSV that has a text column and a label column, e.g. HASOC:
  python -m scripts.train_classifier --data data/hasoc_hindi_train.tsv --text-col text \
      --label-col task_1 --positive HOF

Model: TF-IDF (word 1-2 grams + character 2-5 grams) + Logistic Regression.
Character n-grams handle Hinglish spelling variation and Hindi script well,
and the model trains in seconds on a laptop (no GPU needed).

Outputs: models/abuse_model.joblib and models/abuse_model_metrics.json
"""
from scripts import utf8_console
import argparse
import csv
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report, confusion_matrix, f1_score, precision_score, recall_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import FeatureUnion, Pipeline

from app.analysis.normalize import normalise

csv.field_size_limit(min(sys.maxsize, 2**31 - 1))
WORD_TOKEN = r"(?u)[\w\u0900-\u097F]{2,}"


def read_labelled(path: str, text_col: str, label_col: str, positive: set[str]) -> tuple[list[str], list[int]]:
    delim = "\t" if path.lower().endswith(".tsv") else ","
    texts, labels = [], []
    with open(path, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, delimiter=delim)
        missing = {text_col, label_col} - set(reader.fieldnames or [])
        if missing:
            raise SystemExit(f"Columns not found: {missing}. File has: {reader.fieldnames}")
        for row in reader:
            t, l = (row.get(text_col) or "").strip(), (row.get(label_col) or "").strip()
            if t and l:
                texts.append(t)
                labels.append(1 if l in positive else 0)
    if len(set(labels)) < 2:
        raise SystemExit("Need both positive and negative examples. Check --positive.")
    return texts, labels


def build_pipeline() -> Pipeline:
    feats = FeatureUnion([
        # token_pattern keeps Devanagari vowel signs (matras) inside words; the default \w pattern
        # splits "भड़वा" into broken pieces because matras are not \w characters
        ("word", TfidfVectorizer(analyzer="word", token_pattern=WORD_TOKEN, ngram_range=(1, 2), min_df=2,
                                 sublinear_tf=True)),
        ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), min_df=2, sublinear_tf=True)),
    ])
    return Pipeline([("features", feats),
                     ("clf", LogisticRegression(max_iter=2000, class_weight="balanced", C=4.0))])


def top_terms(pipe: Pipeline, n: int = 30) -> list[str]:
    word = pipe.named_steps["features"].transformer_list[0][1]
    coefs = pipe.named_steps["clf"].coef_[0][: len(word.vocabulary_)]
    vocab = np.array(word.get_feature_names_out())
    return vocab[np.argsort(coefs)[::-1][:n]].tolist()


def main():
    utf8_console()
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True, nargs="+", help="one or more files (e.g. Hindi and English train sets)")
    ap.add_argument("--text-col", default="text")
    ap.add_argument("--label-col", default="label")
    ap.add_argument("--positive", nargs="+", required=True, help="label values that mean abusive/hateful, e.g. HOF")
    ap.add_argument("--test-size", type=float, default=0.2)
    ap.add_argument("--out", default="models/abuse_model.joblib")
    ap.add_argument("--name", default="tfidf-lr")
    a = ap.parse_args()

    texts, y = [], []
    for path in a.data:
        t, l = read_labelled(path, a.text_col, a.label_col, set(a.positive))
        texts += t
        y += l
    X = [normalise(t) for t in texts]
    X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=a.test_size, random_state=42, stratify=y)
    print(f"Loaded {len(X)} examples ({sum(y)} positive). Train {len(X_tr)} / test {len(X_te)}.")

    pipe = build_pipeline().fit(X_tr, y_tr)
    pred = pipe.predict(X_te)
    print("\n" + classification_report(y_te, pred, target_names=["normal", "abusive/hateful"], digits=3))
    cm = confusion_matrix(y_te, pred).tolist()
    print("Confusion matrix [[TN, FP], [FN, TP]]:", cm)
    terms = top_terms(pipe)
    print("\nStrongest abusive indicators learned (review these; candidates for config/lexicons.json):")
    print(", ".join(terms))

    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    pipe.fit(X, y)                                   # final model uses all data
    joblib.dump({"pipeline": pipe, "name": a.name, "trained_at": datetime.now(timezone.utc).isoformat(),
                 "data": [Path(d).name for d in a.data], "positive_labels": a.positive}, a.out)
    metrics = {"model": a.name, "data": [Path(d).name for d in a.data], "n": len(X), "positives": sum(y),
               "test_size": len(X_te), "precision": precision_score(y_te, pred),
               "recall": recall_score(y_te, pred), "f1": f1_score(y_te, pred), "confusion_matrix": cm,
               "top_terms": terms}
    Path(a.out).with_name(Path(a.out).stem + "_metrics.json").write_text(json.dumps(metrics, indent=2, ensure_ascii=False),
                                                                        encoding="utf-8")
    print(f"\nSaved model to {a.out}. DRISHTI will use it automatically on the next analysis run.")


if __name__ == "__main__":
    main()
