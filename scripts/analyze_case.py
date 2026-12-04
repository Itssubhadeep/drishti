"""Analyse a case from the command line and print the review queue.

  python -m scripts.analyze_case --case CC/2026/0002
  python -m scripts.analyze_case --case CC/2026/0002 --factchecks     (also import Google fact-checks first)
"""
from scripts import utf8_console
import argparse
import asyncio
import json

from sqlmodel import Session, select

from app.analysis import factcheck
from app.analysis.engine import analyse_case
from app.config import get_settings
from app.db import get_engine, init_db
from app.models import Case, Flag, Post
from app.query_expansion import expand


def main():
    utf8_console()
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True)
    ap.add_argument("--examiner", default="Analyst-01")
    ap.add_argument("--reanalyse", action="store_true", help="score every post again (keeps human decisions)")
    ap.add_argument("--factchecks", action="store_true", help="import Google Fact Check claims for the case keywords")
    ap.add_argument("--top", type=int, default=10)
    a = ap.parse_args()

    init_db()
    s = get_settings()
    with Session(get_engine()) as session:
        case = session.exec(select(Case).where(Case.case_number == a.case)).first()
        if not case:
            raise SystemExit(f"Case {a.case} not found. Run scripts.demo_search first.")
        if a.factchecks:
            terms = expand([k for k in case.keywords.split(",") if k.strip()], with_hashtags=False)
            print("Fact-check import:", asyncio.run(factcheck.import_google(session, s, terms)))

        summary = analyse_case(session, case, a.examiner, s, a.reanalyse)
        print(json.dumps(summary, indent=2, ensure_ascii=False))

        rows = session.exec(select(Flag, Post).join(Post, Flag.post_id == Post.id)
                            .where(Flag.case_id == case.id, Flag.status == "pending")
                            .order_by(Flag.risk_score.desc()).limit(a.top)).all()
        print(f"\nTop {len(rows)} items waiting for review:")
        for f, p in rows:
            print(f"\n  #{f.id}  {f.severity:<8} {f.risk_score:>5}  [{p.platform}] {p.url}")
            print(f"      {(p.title or p.text)[:110]}")
            for r in json.loads(f.reasons_json):
                print(f"      - {r}")


if __name__ == "__main__":
    main()
