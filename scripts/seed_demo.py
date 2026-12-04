"""Create a DEMO case filled with invented posts, so every dashboard screen can be shown offline.

  python -m scripts.seed_demo

Everything here is synthetic and labelled DEMO: accounts, channels, unit numbers,
places and the fact-check are invented. Use it for presentations and testing,
never as real findings.
"""
import io
import json
from datetime import datetime, timedelta, timezone

from scripts import utf8_console

CASE_NO = "DEMO/2026/0001"


def main():
    utf8_console()
    from PIL import Image
    from sqlmodel import Session, select

    from app import custody
    from app.analysis.engine import analyse_case
    from app.config import get_settings
    from app.correlation.runner import run as correlate
    from app.db import get_engine, init_db
    from app.evidence import canonical_json, hash_record
    from app.intake import add_manual_evidence
    from app.models import Case, FactCheckClaim, Post
    from app.privacy import pseudonymise

    init_db()
    s = get_settings()
    t0 = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0) - timedelta(hours=30)
    with Session(get_engine()) as db:
        if db.exec(select(Case).where(Case.case_number == CASE_NO)).first():
            raise SystemExit(f"{CASE_NO} already exists. Delete drishti.db (or use another database) to recreate it.")
        case = Case(case_number=CASE_NO, title="DEMO — Kanwar Yatra event monitoring (synthetic data)",
                    agency="Demo Cyber Cell", investigating_officer="[Demo IO]", examiner="Analyst-Demo",
                    keywords="Kanwar Yatra", region="Demo region", case_type="event_monitoring",
                    description="Synthetic case for demonstrating DRISHTI. All posts are invented.",
                    date_from=t0 - timedelta(days=1), date_to=t0 + timedelta(days=3))
        db.add(case)
        db.commit()
        db.refresh(case)
        custody.log(db, case.id, "Analyst-Demo", "case_opened", {"note": "synthetic demo case"})

        db.add(FactCheckClaim(source="manual", claim_text="Kanwar Yatra route closed after clash in Meerut, all pilgrims stopped",
                              rating="False (DEMO)", publisher="DEMO fact-checker", review_url="https://example.org/demo-factcheck-1"))
        db.commit()

        rows = []
        rumour = "Kanwar yatra route closed after clash in Meerut, all pilgrims stopped. Aage bhejo, media nahi dikhayega!"
        for k in range(7):                                                     # coordinated burst
            rows.append(("telegram" if k % 2 else "bluesky", f"demo_burst_{k}", f"burst_account_{k}", rumour, 60 + k * 0.4))
        rows += [
            ("youtube", "demo_y1", "yt_channel_a", "Meerut me kanwar route band, clash ke baad yatri roke gaye, viral video dekho", 100),
            ("rss", "demo_n1", "demo-news.example", "Regional report: pilgrims stopped as Meerut route closed after clash, police yet to confirm", 180),
            ("bluesky", "demo_b9", "bsky_user_9", "Route closed in Meerut after kanwar clash says viral video, is this true?", 240),
            ("youtube", "demo_s1", "yt_channel_s", "Kanwar yatra free registration link, result yahan dekho bit.ly/demo-portal processing fee 99", 400),
            ("telegram", "demo_s2", "tg_scam_2", "Kanwar seva registration link jaldi bharo bit.ly/demo-portal last date today", 405),
            ("bluesky", "demo_s3", "bsky_scam_3", "Free kanwar registration, processing fee only bit.ly/demo-portal", 410),
            ("bluesky", "demo_o1", "bsky_user_o", "Army convoy of 99 RR leaving Demopur cantt tomorrow 0400 hrs, bhai bhi ja raha hai", 500),
            ("youtube", "demo_t1", "yt_channel_t", "Inko maar do, sabak sikhao in gaddaron ko", 620),
            ("youtube", "demo_d1", "yt_channel_d1", "Bol bam! Har ki Pauri par sundar darshan, har har mahadev, family ke saath", 30),
            ("youtube", "demo_d2", "yt_channel_d2", "Haridwar mein bhole ke bhakton ka jal abhishek, har har mahadev bol bam", 700),
            ("youtube", "demo_d3", "yt_channel_d3", "Har har mahadev, bol bam kanwariya Haridwar se jal lekar laut rahe", 900),
            ("rss", "demo_n2", "demo-news.example", "Traffic advisory issued for kanwar yatra on the Delhi Meerut expressway", 20),
            ("hackernews", "demo_h1", "hn_user", "Interesting discussion on how large pilgrimages use crowd management technology", 300),
        ]
        for platform, pid, author, text, minutes in rows:
            raw = {"demo": True, "platform": platform, "id": pid, "text": text}
            db.add(Post(case_id=case.id, platform=platform, platform_post_id=pid, url=f"https://example.org/demo/{pid}",
                        author_hash=pseudonymise(platform, author), text=text, raw_json=canonical_json(raw),
                        content_sha256=hash_record(raw), published_at=t0 + timedelta(minutes=minutes),
                        matched_query="kanwar yatra", collector_version="demo"))
        db.commit()
        custody.log(db, case.id, "Analyst-Demo", "collection_run", {"note": "synthetic posts inserted", "posts": len(rows)})

        # a "complainant screenshot" carrying GPS EXIF data (invented coordinates)
        img = Image.new("RGB", (64, 64), (40, 60, 90))
        ex = Image.Exif()
        ex.get_ifd(0x8825).update({1: "N", 2: (10.0, 0.0, 0.0), 3: "E", 4: (10.0, 0.0, 0.0)})
        buf = io.BytesIO()
        img.save(buf, format="JPEG", exif=ex.tobytes())
        add_manual_evidence(db, s, case, submitted_by="Analyst-Demo", platform="instagram",
                            url="https://www.instagram.com/p/DEMO123/", text="View from our unit's picket today (DEMO)",
                            notes="DEMO complainant screenshot", file_bytes=buf.getvalue(), file_label="demo.jpg")

        analyse_case(db, case, "Analyst-Demo", s)
        print(json.dumps(correlate(db, case, "Analyst-Demo", s), indent=2, default=str))
        print(f"\nDemo case {CASE_NO} ready. Start the server and open http://127.0.0.1:8000/ui/")


if __name__ == "__main__":
    main()
