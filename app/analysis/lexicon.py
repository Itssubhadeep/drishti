"""Lexicon (rule-based) detector: the explainable baseline.

Every hit names the exact category and term, so an analyst can see *why* a
post was flagged. Latin terms match on word boundaries ("bc" never matches
inside "abc"); Devanagari terms match as normalised substrings.
"""
import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from app.analysis.normalize import normalise

LEXICON_FILE = Path(__file__).resolve().parents[2] / "config" / "lexicons.json"


@dataclass
class Category:
    key: str
    label: str
    weight: int
    patterns: list[tuple[str, re.Pattern]]


def _pattern(term: str) -> re.Pattern:
    t = normalise(term)
    if re.search(r"[a-z0-9]", t):
        return re.compile(r"(?<![a-z0-9])" + re.escape(t) + r"(?![a-z0-9])")
    return re.compile(re.escape(t))


@lru_cache
def load(path: str = str(LEXICON_FILE)) -> tuple[Category, ...]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))["categories"]
    return tuple(Category(k, v["label"], int(v["weight"]), [(t, _pattern(t)) for t in v["terms"] if t.strip()])
                 for k, v in data.items())


def detect(text: str, categories: tuple[Category, ...] | None = None) -> dict[str, list[str]]:
    """Return {category_key: [matched terms]} for categories with at least one hit."""
    norm = normalise(text)
    hits: dict[str, list[str]] = {}
    for cat in categories or load():
        found = [term for term, pat in cat.patterns if pat.search(norm)]
        if found:
            hits[cat.key] = found
    return hits
