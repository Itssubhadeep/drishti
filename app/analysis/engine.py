"""Analysis run for a case: score every new post and queue the risky ones for review."""
import json
from collections import Counter

from sqlmodel import Session, select

from app import custody
from app.analysis import factcheck, lexicon, ml
from app.analysis.normalize import has_short_url
from app.analysis.scoring import score_post
from app.config import Settings
from app.correlation import opsec as opsec_rules
from app.models import Case, CoordinationCluster, FactCheckClaim, Flag, Post


def model_version(settings: Settings) -> str:
    name = ml.model_name(settings.abuse_model_path)
    return "lexicon-v1+factcheck+opsec-v1+coordination" + (f"+{name}" if name else "")


def cluster_membership(session: Session, case_id: int) -> dict[int, dict]:
    out = {}
    for c in session.exec(select(CoordinationCluster).where(CoordinationCluster.case_id == case_id)):
        info = {"label": c.label, "n_accounts": c.n_accounts, "score": c.score}
        for pid in json.loads(c.post_ids_json):
            out[pid] = info
    return out


def analyse_case(session: Session, case: Case, actor: str, settings: Settings, reanalyse: bool = False) -> dict:
    if case.status != "open":
        raise ValueError("Case is sealed; analysis results cannot change")

    posts = session.exec(select(Post).where(Post.case_id == case.id)).all()
    kb_added = factcheck.import_from_posts(session, settings, posts)
    matcher = factcheck.ClaimMatcher(session.exec(select(FactCheckClaim)).all())
    cats = lexicon.load()
    version = model_version(settings)

    reviewed = {f.post_id for f in session.exec(select(Flag).where(Flag.case_id == case.id,
                                                                   Flag.status != "pending"))}
    targets = [p for p in posts
               if not factcheck.is_factcheck_post(p, settings)          # references, not suspects
               and p.id not in reviewed                                  # never overwrite a human decision
               and (reanalyse or p.risk_score is None)]
    texts = [f"{p.title}\n{p.text}".strip() for p in targets]
    matches = matcher.best(texts)
    probs = ml.predict_proba(settings.abuse_model_path, texts) or [None] * len(targets)
    membership = cluster_membership(session, case.id)
    rules = opsec_rules.load_rules(str(settings.project_path(settings.opsec_rules_file)))

    counts = Counter()
    for post, text, match, prob in zip(targets, texts, matches, probs):
        ops = opsec_rules.detect(text, rules, post.evidence_file or None)
        res = score_post(lexicon.detect(text, cats), cats, match, prob, has_short_url(text),
                         coordination=membership.get(post.id), opsec=ops)
        post.risk_score, post.labels = res.score, ",".join(res.categories)
        session.add(post)
        existing = session.exec(select(Flag).where(Flag.case_id == case.id, Flag.post_id == post.id)).first()
        if res.score < settings.flag_threshold:
            if existing:                                  # re-analysis lowered it below the threshold
                session.delete(existing)
            continue
        flag = existing or Flag(case_id=case.id, post_id=post.id, risk_score=0, severity="", categories="",
                                reasons_json="[]", model_version=version)
        flag.risk_score, flag.severity = res.score, res.severity
        flag.categories, flag.reasons_json = ",".join(res.categories), json.dumps(res.reasons, ensure_ascii=False)
        flag.factcheck_claim_id, flag.model_version = res.factcheck_claim_id, version
        session.add(flag)
        counts[res.severity] += 1
    session.commit()

    summary = {"case_number": case.case_number, "posts_analysed": len(targets),
               "flagged": sum(counts.values()), "by_severity": dict(counts),
               "factcheck_claims_added_from_posts": kb_added,
               "knowledge_base_size": len(matcher.claims), "model_version": version}
    custody.log(session, case.id, actor, "analysis_run", summary)
    return summary


REVIEW_DECISIONS = {"confirmed", "dismissed", "escalated"}


def review_flag(session: Session, case: Case, flag_id: int, actor: str, decision: str, note: str = "") -> Flag:
    from datetime import datetime, timezone
    if case.status != "open":
        raise ValueError("Case is sealed")
    if decision not in REVIEW_DECISIONS:
        raise ValueError(f"decision must be one of {sorted(REVIEW_DECISIONS)}")
    flag = session.get(Flag, flag_id)
    if not flag or flag.case_id != case.id:
        raise LookupError("Flag not found in this case")
    previous = flag.status
    flag.status, flag.reviewer, flag.review_note = decision, actor, note
    flag.reviewed_at = datetime.now(timezone.utc)
    session.add(flag)
    session.commit()
    session.refresh(flag)
    custody.log(session, case.id, actor, "flag_reviewed",
                {"flag_id": flag_id, "post_id": flag.post_id, "from": previous, "to": decision, "note": note})
    return flag
