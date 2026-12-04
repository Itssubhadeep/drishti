"""Compare the lexicon baseline with the trained ML model on the same labelled test data.

  python -m scripts.evaluate --data data/hasoc_hindi_test.tsv --text-col text --label-col task_1 --positive HOF

Prints a Markdown table you can paste into the project report.
Use a TEST file the model was NOT trained on, otherwise the ML numbers are inflated.
"""
from scripts import utf8_console
import argparse

from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score

from app.analysis import lexicon, ml
from app.config import get_settings
from scripts.train_classifier import read_labelled

ABUSE_CATEGORIES = {"threat_incitement", "communal_hate", "abusive"}


def metrics(y, pred) -> dict:
    return {"precision": precision_score(y, pred, zero_division=0), "recall": recall_score(y, pred, zero_division=0),
            "f1": f1_score(y, pred, zero_division=0), "macro_f1": f1_score(y, pred, average="macro", zero_division=0),
            "accuracy": accuracy_score(y, pred)}


def main():
    utf8_console()
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--text-col", default="text")
    ap.add_argument("--label-col", default="label")
    ap.add_argument("--positive", nargs="+", required=True)
    ap.add_argument("--model", default=None)
    a = ap.parse_args()

    texts, y = read_labelled(a.data, a.text_col, a.label_col, set(a.positive))
    cats = lexicon.load()
    rows = {"Lexicon baseline": metrics(y, [int(bool(ABUSE_CATEGORIES & lexicon.detect(t, cats).keys()))
                                            for t in texts])}
    path = a.model or get_settings().abuse_model_path
    probs = ml.predict_proba(path, texts)
    if probs is None:
        print(f"(No trained model at {path}; showing baseline only. Run scripts.train_classifier first.)")
    else:
        ml_pred = [int(p >= 0.5) for p in probs]
        rows[f"ML ({ml.model_name(path)})"] = metrics(y, ml_pred)
        lex = [int(bool(ABUSE_CATEGORIES & lexicon.detect(t, cats).keys())) for t in texts]
        rows["Lexicon OR ML (DRISHTI combined)"] = metrics(y, [max(a_, b_) for a_, b_ in zip(lex, ml_pred)])

    print(f"\nTest set: {len(y)} examples, {sum(y)} positive\n")
    print("Precision/Recall/F1 are for the abusive class. Macro F1 averages both classes "
          "(the metric HASOC uses, so compare it with published results).\n")
    print("| Method | Precision | Recall | F1 | Macro F1 | Accuracy |\n|---|---|---|---|---|---|")
    for name, m in rows.items():
        print(f"| {name} | {m['precision']:.3f} | {m['recall']:.3f} | {m['f1']:.3f} | {m['macro_f1']:.3f} | {m['accuracy']:.3f} |")


if __name__ == "__main__":
    main()
