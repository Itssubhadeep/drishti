"""Fact-check knowledge base and claim matching.

Sources of known false claims:
  1. Google Fact Check Tools API (claims:search), which aggregates ClaimReview
     data from fact-checkers including Indian ones
  2. Posts collected from fact-check Telegram channels (default: PIB_FactCheck)
     whose text marks the claim as fake or misleading

Matching uses TF-IDF on character n-grams (3-5), which works for Hindi,
English and mixed text without language-specific tools.
"""
import re
from dataclasses import dataclass
from datetime import datetime

import httpx
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sqlmodel import Session, select

from app.analysis.normalize import normalise
from app.config import Settings
from app.connectors.base import parse_iso
from app.models import FactCheckClaim, Post

GOOGLE_API = "https://factchecktools.googleapis.com/v1alpha1/claims:search"
FALSE_WORDS = re.compile(
    r"\b(false|fake|misleading|incorrect|fabricated|hoax|scam|baseless|distorted|no evidence|"
    r"wrong|partly false|mostly false|pants on fire|altered|doctored|out of context)\b|"
    r"फर्जी|भ्रामक|झूठ|गलत|फेक", re.I)


def rating_is_false(rating: str) -> bool:
    return bool(FALSE_WORDS.search(rating or ""))


async def import_google(session: Session, settings: Settings, terms: list[str],
                        client: httpx.AsyncClient | None = None) -> dict:
    key = settings.google_factcheck_api_key or settings.youtube_api_key
    if not key:
        return {"added": 0, "error": "No Google API key (set DRISHTI_GOOGLE_FACTCHECK_API_KEY or reuse the YouTube key)"}
    own = client is None
    client = client or httpx.AsyncClient(timeout=settings.http_timeout_seconds)
    added, errors = 0, []
    try:
        for term in terms[:8]:
            for lang in ("en", "hi"):
                r = await client.get(GOOGLE_API, params={"query": term, "languageCode": lang,
                                                         "pageSize": 50, "key": key})
                if r.status_code != 200:
                    errors.append(f"{term}/{lang}: HTTP {r.status_code}")
                    continue
                for c in r.json().get("claims", []):
                    for rev in c.get("claimReview", []):
                        url = rev.get("url")
                        if not url or not c.get("text"):
                            continue
                        exists = session.exec(select(FactCheckClaim).where(
                            FactCheckClaim.source == "google_factcheck", FactCheckClaim.review_url == url)).first()
                        if exists:
                            continue
                        rating = rev.get("textualRating", "")
                        session.add(FactCheckClaim(
                            source="google_factcheck", claim_text=c["text"], rating=rating,
                            is_false=rating_is_false(rating),
                            publisher=(rev.get("publisher") or {}).get("name", ""), review_url=url,
                            language=rev.get("languageCode", lang), claim_date=parse_iso(c.get("claimDate"))))
                        added += 1
        session.commit()
    finally:
        if own:
            await client.aclose()
    return {"added": added, "errors": errors}


def factcheck_channels(settings: Settings) -> set[str]:
    return {c.strip().lstrip("@").lower() for c in settings.factcheck_channels.split(",") if c.strip()}


def is_factcheck_post(post: Post, settings: Settings) -> bool:
    if post.platform != "telegram":
        return False
    return post.platform_post_id.split("/")[0].lower() in factcheck_channels(settings)


def import_from_posts(session: Session, settings: Settings, posts: list[Post]) -> int:
    """Turn collected posts from fact-check channels into knowledge-base claims."""
    added = 0
    for p in posts:
        if not is_factcheck_post(p, settings) or not rating_is_false(p.text):
            continue
        if session.exec(select(FactCheckClaim).where(FactCheckClaim.review_url == p.url)).first():
            continue
        session.add(FactCheckClaim(source=f"telegram:{p.platform_post_id.split('/')[0]}", claim_text=p.text[:2000],
                                   rating="Fake / misleading (per fact-check post)", is_false=True,
                                   publisher=p.platform_post_id.split("/")[0], review_url=p.url,
                                   claim_date=p.published_at))
        added += 1
    session.commit()
    return added


@dataclass
class Match:
    claim: FactCheckClaim
    similarity: float


class ClaimMatcher:
    """Finds the closest known false claim for each post.

    The TF-IDF vocabulary is fitted on the claims AND the posts being checked,
    so words every post shares (the case topic, e.g. "kanwar yatra") get a low
    weight. Without this, every post about the event would look "similar" to
    every debunked claim about the event.
    """

    def __init__(self, claims: list[FactCheckClaim]):
        self.claims = [c for c in claims if c.is_false and c.claim_text.strip()]
        self._claim_texts = [normalise(c.claim_text) for c in self.claims]

    def best(self, texts: list[str]) -> list[Match | None]:
        if not self.claims or not texts:
            return [None] * len(texts)
        norm = [normalise(t) for t in texts]
        vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)
        vec.fit(self._claim_texts + norm)
        sims = cosine_similarity(vec.transform(norm), vec.transform(self._claim_texts))
        out = []
        for row in sims:
            i = int(row.argmax())
            out.append(Match(self.claims[i], float(row[i])))
        return out
