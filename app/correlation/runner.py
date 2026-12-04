"""One correlation run for a case: coordination clusters + narratives, then re-scoring.

Clusters and narratives are DERIVED data: each run replaces the previous ones,
and the run (with a hash of its results) is written to the custody log, so the
report can state exactly which analysis produced which finding.
"""
import json

from sqlmodel import Session, delete, select

from app import custody
from app.analysis import factcheck
from app.analysis.engine import analyse_case
from app.config import Settings
from app.correlation import coordination, narratives
from app.evidence import hash_record
from app.models import Case, CoordinationCluster, Flag, Narrative, Post


def run(session: Session, case: Case, actor: str, settings: Settings) -> dict:
    if case.status != "open":
        raise ValueError("Case is sealed; correlation results cannot change")
    posts = session.exec(select(Post).where(Post.case_id == case.id)).all()
    reference_ids = {p.id for p in posts if factcheck.is_factcheck_post(p, settings)}

    # 1. coordination
    clusters = coordination.detect(posts, settings.coordination_similarity, settings.coordination_window_minutes,
                                   settings.coordination_min_accounts, excluded_ids=reference_ids)
    session.exec(delete(CoordinationCluster).where(CoordinationCluster.case_id == case.id))
    for n, c in enumerate(clusters, 1):
        session.add(CoordinationCluster(case_id=case.id, label=f"C-{n:02d}", n_accounts=len(c.accounts),
                                        n_posts=len(c.post_ids), score=c.score, **coordination.to_json(c)))
    session.commit()

    # 2. re-score every post so cluster membership and OPSEC rules are reflected (human decisions are kept)
    analysis = analyse_case(session, case, actor, settings, reanalyse=True)

    # 3. narratives (after scoring, so each narrative knows how many of its posts are flagged)
    keywords = [k for k in case.keywords.split(",") if k.strip()]
    found = narratives.cluster(posts, keywords, settings.narrative_similarity, settings.narrative_min_posts,
                               settings.narrative_max_posts, excluded_ids=reference_ids)
    flags = {f.post_id: f.risk_score for f in session.exec(select(Flag).where(Flag.case_id == case.id))}
    session.exec(delete(Narrative).where(Narrative.case_id == case.id))
    for n, r in enumerate(found, 1):
        scores = [flags[i] for i in r.post_ids if i in flags]
        session.add(Narrative(case_id=case.id, label=f"N-{n:02d}", title=r.title, key_terms=", ".join(r.key_terms),
                              post_ids_json=json.dumps(r.post_ids), n_posts=len(r.post_ids),
                              platforms_json=json.dumps(r.platforms), origin_post_id=r.origin_post_id,
                              first_seen=r.first_seen, flagged_posts=len(scores), max_risk=max(scores, default=0.0)))
    session.commit()

    summary = {
        "case_number": case.case_number, "posts": len(posts),
        "coordination_clusters": len(clusters),
        "accounts_in_clusters": sum(len(c.accounts) for c in clusters),
        "narratives": len(found),
        "multi_platform_narratives": sum(1 for r in found if len(r.platforms) > 1),
        "flagged_after_rescoring": analysis["flagged"], "by_severity": analysis["by_severity"],
        "settings": {"similarity": settings.coordination_similarity,
                     "window_minutes": settings.coordination_window_minutes,
                     "narrative_similarity": settings.narrative_similarity},
    }
    summary["results_sha256"] = hash_record({"clusters": [c.post_ids for c in clusters],
                                             "narratives": [r.post_ids for r in found]})
    custody.log(session, case.id, actor, "correlation_run", summary)
    return summary
