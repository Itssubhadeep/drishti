"""Coordinated behaviour detection.

Two accounts are linked when, within a short time window, they
  (a) post near-identical text (TF-IDF character n-grams, cosine >= threshold), or
  (b) share the same link (excluding big news/social domains everyone shares).

Links become edges in an account graph; connected groups of at least N accounts
are reported as clusters, each with plain-language evidence.

What this is NOT: proof of a bot network or of intent. Organic users also copy
viral text. Clusters are leads for an analyst, which is why every cluster lists
its evidence (similarity, timing, accounts, platforms).
"""
import json
import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import timedelta
from statistics import median

import networkx as nx
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.neighbors import NearestNeighbors

from app.analysis.normalize import extract_urls, normalise
from app.connectors.base import to_utc

EXCLUDED_PLATFORMS = {"gdelt", "rss"}          # news syndication duplicates text by design
COMMON_DOMAINS = ("youtube.com", "youtu.be", "twitter.com", "x.com", "facebook.com", "instagram.com",
                  "t.me", "bsky.app", "google.com", "wikipedia.org")
MIN_WORDS = 6          # short generic titles ("kanwar yatra live") are shared by honest users too


@dataclass
class Cluster:
    accounts: list[str]
    post_ids: list[int]
    edges: list[tuple[str, str, int]]
    score: float
    evidence: list[str] = field(default_factory=list)


def _url_key(url: str) -> str | None:
    u = url.lower().rstrip("/.,)")
    if any(d in u for d in COMMON_DOMAINS):
        return None
    return re.sub(r"^https?://(www\.)?", "", u)


def detect(posts, similarity: float = 0.8, window_minutes: int = 15, min_accounts: int = 3,
           excluded_ids: set[int] | None = None) -> list[Cluster]:
    """posts: objects with id, platform, author_hash, text, title, published_at."""
    excluded_ids = excluded_ids or set()
    items = [p for p in posts
             if p.platform not in EXCLUDED_PLATFORMS and p.id not in excluded_ids and p.published_at
             and p.author_hash and p.author_hash != "usr_unknown"]
    if len(items) < 2:
        return []
    texts = [normalise(f"{p.title} {p.text}") for p in items]
    # the word minimum applies to the text check only; short posts that share a link are still checked
    times = [to_utc(p.published_at) for p in items]
    window = timedelta(minutes=window_minutes)

    pair_info: dict[tuple[int, int], dict] = {}

    # (a) near-identical text
    text_ok = [k for k, t in enumerate(texts) if len(t.split()) >= MIN_WORDS]
    if len(text_ok) >= 2:
        X = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True).fit_transform(
            [texts[k] for k in text_ok])
        nn = NearestNeighbors(metric="cosine", algorithm="brute").fit(X)
        dists, idxs = nn.radius_neighbors(X, radius=1 - similarity)
        for a, (drow, irow) in enumerate(zip(dists, idxs)):
            for d, b in zip(drow, irow):
                i, j = text_ok[a], text_ok[b]
                if j <= i or items[i].author_hash == items[j].author_hash:
                    continue
                if abs(times[i] - times[j]) <= window:
                    pair_info[(i, j)] = {"sim": 1 - float(d), "link": False}

    # (b) same uncommon link shared within the window
    by_url = defaultdict(list)
    for i, p in enumerate(items):
        for u in extract_urls(f"{p.title} {p.text}"):
            if (k := _url_key(u)):
                by_url[k].append(i)
    for idx in by_url.values():
        idx = sorted(idx, key=lambda k: times[k])[:200]          # cap work for very widely shared links
        for a in range(len(idx)):
            for b in range(a + 1, len(idx)):
                i, j = sorted((idx[a], idx[b]))
                if items[i].author_hash != items[j].author_hash and abs(times[i] - times[j]) <= window:
                    pair_info.setdefault((i, j), {"sim": None, "link": False})["link"] = True

    if not pair_info:
        return []
    g = nx.Graph()
    for (i, j), info in pair_info.items():
        a, b = items[i].author_hash, items[j].author_hash
        if g.has_edge(a, b):
            g[a][b]["weight"] += 1
        else:
            g.add_edge(a, b, weight=1)
        g[a][b].setdefault("pairs", []).append((i, j, info))

    clusters = []
    for comp in nx.connected_components(g):
        if len(comp) < min_accounts:
            continue
        sub = g.subgraph(comp)
        pairs = [pr for _, _, d in sub.edges(data=True) for pr in d["pairs"]]
        post_idx = sorted({k for i, j, _ in pairs for k in (i, j)})
        sims = [info["sim"] for _, _, info in pairs if info["sim"] is not None]
        gaps = [abs(times[i] - times[j]).total_seconds() for i, j, _ in pairs]
        span = (max(times[k] for k in post_idx) - min(times[k] for k in post_idx)).total_seconds()
        platforms = sorted({items[k].platform for k in post_idx})
        n_link = sum(1 for _, _, info in pairs if info["link"])

        density = nx.density(sub)
        mean_sim = sum(sims) / len(sims) if sims else 0.0
        tightness = 1 - min(median(gaps) / window.total_seconds(), 1.0)
        size_factor = min(len(comp) / 10, 1.0)
        score = round(0.35 * mean_sim + 0.25 * tightness + 0.2 * density + 0.2 * size_factor, 3)

        evidence = [f"{len(comp)} accounts, {len(post_idx)} posts on {', '.join(platforms)}",
                    f"All posts within {_fmt(span)}; median gap between linked posts {_fmt(median(gaps))}"]
        if sims:
            evidence.append(f"Near-identical text: average similarity {mean_sim:.2f} across {len(sims)} post pairs")
        if n_link:
            evidence.append(f"{n_link} pair(s) shared the same uncommon link")
        evidence.append(f"Account graph density {density:.2f} (1.0 = every account linked to every other)")
        clusters.append(Cluster(
            accounts=sorted(comp), post_ids=[items[k].id for k in post_idx],
            edges=[(a, b, d["weight"]) for a, b, d in sub.edges(data=True)], score=score, evidence=evidence))
    return sorted(clusters, key=lambda c: (-c.score, -len(c.accounts)))


def _fmt(seconds: float) -> str:
    s = int(seconds)
    return f"{s} s" if s < 120 else f"{s // 60} min" if s < 7200 else f"{s // 3600} h"


def to_json(c: Cluster) -> dict:
    return {"accounts_json": json.dumps(c.accounts), "post_ids_json": json.dumps(c.post_ids),
            "edges_json": json.dumps(c.edges), "evidence_json": json.dumps(c.evidence, ensure_ascii=False)}
