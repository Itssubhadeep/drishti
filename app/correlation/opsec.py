"""OPSEC rule engine: flags public posts that may disclose military details.

A post is scored only when it contains a MILITARY ANCHOR (army, jawan, regiment,
छावनी ...). Then the categories unit, rank, location, movement and time are
detected; the more of them appear together, the higher the score. Example:
"[UNIT] moving to [PLACE] cantt tomorrow 0400 hrs" = unit + movement + location + time.

Images: a photo with GPS coordinates in its EXIF data can reveal exactly where
it was taken. The coordinates are never returned by the API, only the fact
that they are present.

Purpose: defensive. To help an organisation find and remove its own accidental
disclosures, reviewed by a human. Not for profiling individuals.
"""
import json
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import unicodedata

from app.analysis.normalize import normalise

_ZW = re.compile("[\u200b\u200c\u200d\u2060\ufeff]")


def light_normalise(text: str) -> str:
    """Like normalise() but WITHOUT leetspeak mapping: '21 rr' and '0400 hrs' must keep their digits."""
    t = _ZW.sub("", unicodedata.normalize("NFKC", text or "")).lower()
    t = re.sub(r"https?://\S+", " ", t)
    t = re.sub(r"[^\w\s\u0900-\u097F/:-]", " ", t)
    return " ".join(t.split())

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff"}


@dataclass
class OpsecResult:
    categories: dict[str, list[str]] = field(default_factory=dict)
    anchor: list[str] = field(default_factory=list)
    gps_in_image: bool = False
    points: int = 0
    reasons: list[str] = field(default_factory=list)


def _term_pattern(term: str) -> re.Pattern:
    t = light_normalise(term)
    if re.search(r"[a-z0-9]", t):
        return re.compile(r"(?<![a-z0-9])" + re.escape(t) + r"(?![a-z0-9])")
    return re.compile(re.escape(t))


@lru_cache
def load_rules(path: str) -> dict:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    cats = {}
    for key, c in raw["categories"].items():
        pats = [("term", t, _term_pattern(t)) for t in c.get("terms", []) + c.get("places", []) if t.strip()]
        pats += [("regex", p, re.compile(p)) for p in c.get("patterns", [])]
        cats[key] = {"label": c["label"], "patterns": pats}
    anchors = [(t, _term_pattern(t)) for t in raw["anchors"]["terms"]]
    return {"categories": cats, "anchors": anchors, "scoring": raw["scoring"]}


def image_has_gps(path: str | None) -> bool:
    if not path or Path(path).suffix.lower() not in IMAGE_EXT or not Path(path).exists():
        return False
    try:
        from PIL import Image
        with Image.open(path) as im:
            gps = im.getexif().get_ifd(0x8825)          # GPSInfo IFD
            return bool(gps) and any(k in gps for k in (2, 4))   # latitude or longitude present
    except Exception:
        return False


def detect(text: str, rules: dict, image_path: str | None = None) -> OpsecResult:
    norm = light_normalise(text)
    res = OpsecResult()
    res.anchor = [t for t, p in rules["anchors"] if p.search(norm)]
    # a formation pattern such as "21 RR" or "48 Grenadiers" is military on its own, so it also counts
    # as an anchor. Ranks do not: "major" is too common ("major traffic jam").
    unit_regex = [m.group(0) for kind, _, pat in rules["categories"].get("unit", {}).get("patterns", [])
                  if kind == "regex" and (m := pat.search(norm))]
    res.anchor += unit_regex
    res.gps_in_image = image_has_gps(image_path)
    if res.anchor:
        for key, c in rules["categories"].items():
            hits = []
            for kind, term, pat in c["patterns"]:
                m = pat.search(norm)
                if m:
                    hits.append(m.group(0) if kind == "regex" else term)
            if hits:
                res.categories[key] = sorted(set(hits))[:3]

    sc, found = rules["scoring"], set(res.categories)
    if len(found) >= 3:
        res.points = sc["three_or_more"]
    elif len(found) == 2:
        res.points = sc["two_with_unit_or_rank"] if found & {"unit", "rank"} else sc["two_other"]
    if res.points:
        parts = [f"{rules['categories'][k]['label'].lower()} ({', '.join(repr(v) for v in res.categories[k])})"
                 for k in ("unit", "rank", "location", "movement", "time") if k in res.categories]
        res.reasons.append("Possible OPSEC disclosure: " + " + ".join(parts) + " in one post")
    if res.gps_in_image:
        res.points += sc["gps_in_image"] + (sc["gps_with_text_signal"] if found else 0)
        res.reasons.append("Attached image contains GPS location data (coordinates hidden)")
    return res
