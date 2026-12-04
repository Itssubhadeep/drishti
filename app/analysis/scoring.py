"""Explainable risk score (0-100).

Each signal adds points and a plain-language reason. The analyst sees the
reasons, not just a number, which keeps a human in charge of every decision.
"""
from dataclasses import dataclass, field

from app.analysis.factcheck import Match
from app.analysis.lexicon import Category

FC_STRONG, FC_WEAK = 0.40, 0.28        # cosine similarity thresholds; tune on your own labelled cases
ML_THRESHOLD = 0.50


@dataclass
class Result:
    score: float
    severity: str
    categories: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)
    factcheck_claim_id: int | None = None


def severity(score: float) -> str:
    return "Critical" if score >= 70 else "High" if score >= 45 else "Medium" if score >= 20 else "Low"


COORDINATION_POINTS = 30


def score_post(hits: dict[str, list[str]], cats: tuple[Category, ...], match: Match | None,
               ml_prob: float | None, short_url: bool, coordination: dict | None = None,
               opsec=None) -> Result:
    by_key = {c.key: c for c in cats}
    s, reasons, keys, fc_id = 0.0, [], [], None

    for key, terms in hits.items():
        cat = by_key[key]
        s += cat.weight * (1.3 if len(terms) > 1 else 1.0)
        keys.append(key)
        shown = ", ".join(f"'{t}'" for t in terms[:3])
        reasons.append(f"{cat.label}: {shown}")

    if match and match.similarity >= FC_WEAK:
        strong = match.similarity >= FC_STRONG
        s += 55 if strong else 25
        keys.append("misinformation")
        fc_id = match.claim.id
        who = match.claim.publisher or match.claim.source
        reasons.append(f"{'Matches' if strong else 'Similar to'} a claim rated '{match.claim.rating}' by {who} "
                       f"(similarity {match.similarity:.2f})")

    if ml_prob is not None and ml_prob >= ML_THRESHOLD:
        s += 40 * ml_prob
        if "ml_abusive" not in keys:
            keys.append("ml_abusive")
        reasons.append(f"ML model: abusive/hateful probability {ml_prob:.2f}")

    if coordination:
        s += COORDINATION_POINTS * (0.5 + 0.5 * coordination["score"])
        keys.append("coordinated")
        reasons.append(f"Part of coordinated cluster {coordination['label']}: {coordination['n_accounts']} accounts "
                       f"posted near-identical content close together in time")

    if opsec is not None and opsec.points:
        s += opsec.points
        keys.append("opsec")
        reasons.extend(opsec.reasons)

    if short_url:
        s += 10
        reasons.append("Contains a shortened link (common in scams and phishing)")

    s = round(min(s, 100.0), 1)
    return Result(s, severity(s), keys, reasons, fc_id)
