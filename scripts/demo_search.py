"""Command-line demo: open a case and run one multi-source search.

Example:
  python -m scripts.demo_search --case CC/2026/0001 --keyword "Kanwar Yatra" \
      --from 2026-07-10 --to 2026-07-25 --examiner Analyst-02
"""
from scripts import utf8_console
import argparse
import asyncio
from datetime import datetime, timezone

from sqlmodel import Session, select

from app import custody
from app.collector import search_case
from app.config import get_settings
from app.db import get_engine, init_db
from app.models import Case, Post


def main():
    utf8_console()
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True)
    ap.add_argument("--keyword", action="append", required=True)
    ap.add_argument("--from", dest="date_from", required=True)
    ap.add_argument("--to", dest="date_to", required=True)
    ap.add_argument("--examiner", default="Analyst-01")
    ap.add_argument("--sources", nargs="*", help="youtube gdelt bluesky hackernews (default: all)")
    a = ap.parse_args()

    init_db()
    settings = get_settings()
    with Session(get_engine()) as s:
        case = s.exec(select(Case).where(Case.case_number == a.case)).first()
        if not case:
            case = Case(case_number=a.case, title=f"Monitoring: {', '.join(a.keyword)}",
                        examiner=a.examiner, keywords=",".join(a.keyword),
                        date_from=datetime.fromisoformat(a.date_from).replace(tzinfo=timezone.utc),
                        date_to=datetime.fromisoformat(a.date_to).replace(tzinfo=timezone.utc))
            s.add(case); s.commit(); s.refresh(case)
            custody.log(s, case.id, a.examiner, "case_opened", {"via": "cli"})

        summary = asyncio.run(search_case(s, case, a.examiner, settings, a.sources))
        print("\nSearch terms :", ", ".join(summary.query_terms))
        print("New posts    :", summary.new_posts, "| duplicates skipped:", summary.duplicates_skipped)
        for src, n in summary.per_source.items():
            print(f"  {src:<11} {n}")
        for src, err in summary.errors.items():
            print(f"  ! {src}: {err}")
        for src, warns in summary.warnings.items():
            print(f"  ~ {src}: {len(warns)} warning(s), e.g. {warns[0]}")

        print("\nLatest 5 items:")
        for p in s.exec(select(Post).where(Post.case_id == case.id).order_by(Post.published_at.desc()).limit(5)):
            print(f"  [{p.platform}] {p.published_at:%d-%m %H:%M} {p.author_hash}  {(p.title or p.text)[:70]}")
            print(f"      {p.url}\n      sha256 {p.content_sha256[:16]}…")
        print("\nCustody chain:", custody.verify_chain(s, case.id))


if __name__ == "__main__":
    main()
