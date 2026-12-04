"""Narrative clustering and origin tracing.

1. Represent every post with TF-IDF (word 1-2 grams + character 3-5 grams),
   reduced to 100 dimensions with SVD (LSA), so paraphrases in Hindi, English
   and Hinglish land close together.
2. Group posts with average-linkage agglomerative clustering on cosine distance.
3. For each group: key terms, a representative post, the earliest collected
   post (origin candidate) and the order in which platforms picked it up.

Important limitation: the "origin" is the earliest post DRISHTI collected, not
necessarily the true first post on the internet. Coverage depends on which
sources and channels were monitored.
"""
import re
from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import datetime

import numpy as np
from scipy.sparse import hstack
from sklearn.cluster import AgglomerativeClustering
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, TfidfVectorizer
from sklearn.preprocessing import normalize as l2

from app.analysis.normalize import normalise
from app.connectors.base import to_utc

WORD_TOKEN = r"(?u)[\wऀ-ॿ]{2,}"
HINDI_STOP = {"है", "हैं", "का", "की", "के", "में", "से", "को", "और", "पर", "यह", "ये", "वह", "था", "थी", "थे", "हो",
              "भी", "तो", "ही", "एक", "कर", "लिए", "ने", "नहीं", "क्या", "जो", "हम", "आप", "कि",
              "hai", "ka", "ki", "ke", "me", "se", "ko", "aur", "par", "ye", "bhi", "to", "hi", "kar", "nahi", "kya", "jo"}


@dataclass
class NarrativeResult:
    post_ids: list[int]
    title: str
    key_terms: list[str]
    origin_post_id: int | None
    first_seen: datetime | None
    platforms: list[dict] = field(default_factory=list)


def _stop_words(case_keywords: list[str]) -> list[str]:
    topic = {w for k in case_keywords for w in normalise(k).split()}
    return sorted(set(ENGLISH_STOP_WORDS) | HINDI_STOP | topic | {"http", "https", "www", "com"})


def cluster(posts, case_keywords: list[str], similarity: float = 0.25, min_posts: int = 3,
            max_posts: int = 3000, excluded_ids: set[int] | None = None) -> list[NarrativeResult]:
    excluded_ids = excluded_ids or set()
    items = [p for p in posts if p.id not in excluded_ids and len(normalise(f"{p.title} {p.text}").split()) >= 4]
    items.sort(key=lambda p: to_utc(p.published_at).timestamp() if p.published_at else float("-inf"), reverse=True)
    items = items[:max_posts]
    if len(items) < min_posts:
        return []
    texts = [normalise(f"{p.title} {p.text}") for p in items]

    stop = _stop_words(case_keywords)
    word_vec = TfidfVectorizer(token_pattern=WORD_TOKEN, ngram_range=(1, 2), stop_words=stop, min_df=1,
                               sublinear_tf=True)
    char_vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=1, sublinear_tf=True)
    try:
        W = word_vec.fit_transform(texts)
    except ValueError:                                  # every word was a stop word
        return []
    X = hstack([W, char_vec.fit_transform(texts)]).tocsr()
    k = min(100, X.shape[1] - 1, len(items) - 1)
    Z = l2(TruncatedSVD(n_components=k, random_state=42).fit_transform(X)) if k >= 2 else l2(X.toarray())

    labels = AgglomerativeClustering(n_clusters=None, metric="cosine", linkage="average",
                                     distance_threshold=1 - similarity).fit_predict(Z)
    terms = np.array(word_vec.get_feature_names_out())
    results = []
    for lab in set(labels):
        idx = np.where(labels == lab)[0]
        if len(idx) < min_posts:
            continue
        centroid = Z[idx].mean(axis=0)
        rep = idx[int(np.argmax(Z[idx] @ centroid))]
        w_centroid = np.asarray(W[idx].mean(axis=0)).ravel()
        key = [str(terms[i]) for i in np.argsort(w_centroid)[::-1][:6] if w_centroid[i] > 0]

        members = [items[i] for i in idx]
        dated = sorted([p for p in members if p.published_at], key=lambda p: to_utc(p.published_at))
        spread: "OrderedDict[str, dict]" = OrderedDict()
        for p in dated:
            spread.setdefault(p.platform, {"platform": p.platform, "first_seen": to_utc(p.published_at).isoformat(),
                                           "first_post_id": p.id, "count": 0})
        for p in members:
            spread.setdefault(p.platform, {"platform": p.platform, "first_seen": None, "first_post_id": p.id,
                                           "count": 0})
            spread[p.platform]["count"] += 1
        rep_post = items[rep]
        results.append(NarrativeResult(
            post_ids=sorted(p.id for p in members),
            title=re.sub(r"\s+", " ", (rep_post.title or rep_post.text)).strip()[:200],
            key_terms=key, origin_post_id=dated[0].id if dated else None,
            first_seen=to_utc(dated[0].published_at) if dated else None, platforms=list(spread.values())))
    return sorted(results, key=lambda r: -len(r.post_ids))
