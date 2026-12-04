"""Optional trained classifier (created by scripts/train_classifier.py).

SECURITY: joblib/pickle files can run code when loaded. Only load model files
you trained yourself; never load a model file downloaded from the internet.
"""
from functools import lru_cache
from pathlib import Path

import joblib


@lru_cache
def load_model(path: str):
    p = Path(path)
    if not p.exists():
        return None
    bundle = joblib.load(p)
    return bundle if isinstance(bundle, dict) and "pipeline" in bundle else None


def predict_proba(path: str, texts: list[str]) -> list[float] | None:
    """Probability that each text is abusive/hateful, or None when no model is trained."""
    bundle = load_model(path)
    if bundle is None or not texts:
        return None
    from app.analysis.normalize import normalise
    probs = bundle["pipeline"].predict_proba([normalise(t) for t in texts])
    pos = list(bundle["pipeline"].classes_).index(1)
    return [float(p[pos]) for p in probs]


def model_name(path: str) -> str:
    bundle = load_model(path)
    return bundle.get("name", "ml") if bundle else ""
