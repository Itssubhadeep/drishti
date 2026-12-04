"""Text normalisation for Indian social media text (English, Hindi, Hinglish).

People disguise words to dodge filters: "k@mina", "maaaaar do", "h a r a m i",
zero-width characters inside words. Normalising first makes the detectors
far harder to evade.
"""
import re
import unicodedata

_ZERO_WIDTH = re.compile("[​‌‍⁠﻿]")
_SHORTENERS = ("bit.ly", "tinyurl.com", "t.co", "cutt.ly", "rb.gy", "is.gd", "shorturl.at", "tiny.cc")
_URL = re.compile(r"https?://\S+|www\.\S+|\b(?:" + "|".join(re.escape(s) for s in _SHORTENERS) + r")/\S*", re.I)
_MENTION = re.compile(r"(?<!\w)[@＠]\w+")                 # "@user" but not the "@" inside "k@mina"
_REPEAT = re.compile(r"(.)\1{2,}")                        # "maaaar" -> "maar"
_SPACED = re.compile(r"\b(?:[a-z]\s){3,}[a-z]\b")         # "h a r a m i" -> "harami"
_NON_WORD = re.compile(r"[^\w\sऀ-ॿ#]")          # keep Devanagari and hashtags
_LEET = str.maketrans({"@": "a", "$": "s", "0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "!": "i"})


def extract_urls(text: str) -> list[str]:
    return _URL.findall(text or "")


def has_short_url(text: str) -> bool:
    return any(s in u.lower() for u in extract_urls(text) for s in _SHORTENERS)


def normalise(text: str) -> str:
    t = unicodedata.normalize("NFKC", text or "")
    t = _ZERO_WIDTH.sub("", t)
    t = _URL.sub(" ", t)
    t = _MENTION.sub(" ", t)
    t = t.lower()
    # leetspeak only inside words that also contain letters (keeps "2026", "100%")
    t = " ".join(w.translate(_LEET) if re.search(r"[a-z]", w) else w for w in t.split())
    t = _SPACED.sub(lambda m: m.group(0).replace(" ", ""), t)
    t = _REPEAT.sub(r"\1\1", t)
    t = _NON_WORD.sub(" ", t)
    return " ".join(t.split())
