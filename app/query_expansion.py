"""Query expansion: one keyword becomes all the ways people actually write it.

"Kanwar Yatra" -> kanwar yatra, kanwad yatra, kawad yatra, कांवड़ यात्रा,
#kanwaryatra ...  Variants come from config/expansions.json, plus generated
hashtag forms.
"""
import json
import re
from functools import lru_cache
from pathlib import Path

EXPANSIONS_FILE = Path(__file__).resolve().parent.parent / "config" / "expansions.json"
_LATIN = re.compile(r"^[\x00-\x7F]+$")


@lru_cache
def _load(path: str = str(EXPANSIONS_FILE)) -> dict[str, list[str]]:
    p = Path(path)
    if not p.exists():
        return {}
    data = json.loads(p.read_text(encoding="utf-8"))
    return {k.lower(): v for k, v in data.items() if not k.startswith("_")}


def _norm(term: str) -> str:
    return " ".join(term.strip().split()).lower()


def is_latin(term: str) -> bool:
    return bool(_LATIN.match(term))


def hashtag(term: str) -> str:
    return "#" + re.sub(r"\s+", "", term)


def expand(keywords: list[str], extra: list[str] | None = None, with_hashtags: bool = True) -> list[str]:
    """Return a de-duplicated, ordered list of search terms."""
    table = _load()
    out: list[str] = []

    def add(t: str) -> None:
        t = _norm(t)
        if t and t not in out:
            out.append(t)

    for kw in list(keywords) + list(extra or []):
        add(kw)
        for variant in table.get(_norm(kw), []):
            add(variant)
    if with_hashtags:
        for t in [t for t in out if is_latin(t) and not t.startswith("#") and " " in t]:
            add(hashtag(t))
    return out
