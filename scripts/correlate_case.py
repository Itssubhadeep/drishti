"""Run Phase 4 correlation for a case and print clusters and narratives.

  python -m scripts.correlate_case --case CC/2026/0005
"""
import argparse
import json

from scripts import utf8_console


def main():
    utf8_console()
    from sqlmodel import Session, select

    from app.config import get_settings
    from app.correlation.runner import run
    from app.db import get_engine, init_db
    from app.models import Case, CoordinationCluster, Narrative, Post

    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True)
    ap.add_argument("--examiner", default="Analyst-01")
    a = ap.parse_args()

    init_db()
    with Session(get_engine()) as s:
        case = s.exec(select(Case).where(Case.case_number == a.case)).first()
        if not case:
            raise SystemExit(f"Case {a.case} not found.")
        print(json.dumps(run(s, case, a.examiner, get_settings()), indent=2, ensure_ascii=False, default=str))

        print("\n=== Coordination clusters ===")
        for c in s.exec(select(CoordinationCluster).where(CoordinationCluster.case_id == case.id)
                        .order_by(CoordinationCluster.score.desc())):
            print(f"\n{c.label}  score {c.score:.2f}")
            for e in json.loads(c.evidence_json):
                print(f"   - {e}")
        print("\n=== Narratives (highest risk first) ===")
        for n in s.exec(select(Narrative).where(Narrative.case_id == case.id)
                        .order_by(Narrative.max_risk.desc(), Narrative.n_posts.desc()).limit(10)):
            path = " -> ".join(f"{p['platform']}({p['count']})" for p in json.loads(n.platforms_json))
            origin = s.get(Post, n.origin_post_id) if n.origin_post_id else None
            print(f"\n{n.label}  {n.n_posts} posts  flagged {n.flagged_posts}  max risk {n.max_risk}")
            print(f"   {n.title[:110]}")
            print(f"   key terms: {n.key_terms}")
            print(f"   spread: {path}")
            if origin:
                print(f"   earliest collected: [{origin.platform}] {origin.published_at} {origin.url}")


if __name__ == "__main__":
    main()
