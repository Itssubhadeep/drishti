"""DRISHTI REST API.

Run:  uvicorn app.main:app --reload     then open http://127.0.0.1:8000/docs
"""
import json
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path

from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlmodel import Session, func, select

from app import custody
from app.collector import search_case
from app.config import APP_VERSION, get_settings
from app.db import get_session, init_db
from app.analysis import factcheck
from app.analysis.engine import analyse_case, review_flag
from app.correlation import runner as correlation_runner
from app.evidence import hash_record
from app.intake import IntakeError, add_manual_evidence, verify_case
from app.models import (AnalyseRequest, Case, CaseCreate, CoordinationCluster, FactCheckClaim, FactCheckImport,
                        FactCheckManual, Flag, Narrative, Post, PostOut, ReviewRequest, SearchRequest, SearchSummary)
from app.query_expansion import expand


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    if get_settings().using_insecure_key:
        print("WARNING: DRISHTI_PSEUDONYM_KEY is not set. Set a strong secret in .env before real use.")
    yield


app = FastAPI(title="DRISHTI", version=APP_VERSION, lifespan=lifespan,
              description="Event-centric multi-platform OSINT framework. Passive, read-only, public data only.")


def _case(session: Session, case_number: str) -> Case:
    case = session.exec(select(Case).where(Case.case_number == case_number)).first()
    if not case:
        raise HTTPException(404, "Case not found")
    return case


FRONTEND_DIST = Path(__file__).resolve().parents[1] / "frontend" / "dist"


@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse("/ui/" if FRONTEND_DIST.exists() else "/docs")


@app.get("/health")
def health():
    return {"status": "ok", "version": APP_VERSION}


@app.post("/cases", status_code=201)
def create_case(body: CaseCreate, session: Session = Depends(get_session)):
    if not body.public_data_declaration:
        raise HTTPException(400, "The public-data declaration must be accepted before a case is opened")
    if body.date_to <= body.date_from:
        raise HTTPException(400, "date_to must be after date_from")
    if session.exec(select(Case).where(Case.case_number == body.case_number)).first():
        raise HTTPException(409, "Case number already exists")
    data = body.model_dump(exclude={"public_data_declaration", "keywords"})
    case = Case(**data, keywords=",".join(k.strip() for k in body.keywords if k.strip()))
    session.add(case)
    session.commit()
    session.refresh(case)
    custody.log(session, case.id, body.examiner, "case_opened",
                {"case_number": case.case_number, "officer": case.investigating_officer,
                 "declaration": "public data only, lawful request"})
    session.refresh(case)          # the custody commit expired the object; reload before returning
    return case


@app.get("/cases")
def list_cases(session: Session = Depends(get_session)):
    return session.exec(select(Case).order_by(Case.opened_at.desc())).all()


@app.get("/cases/{case_number:path}/posts", response_model=list[PostOut])
def list_posts(case_number: str, platform: str | None = None, q: str | None = None,
               limit: int = Query(100, le=1000), offset: int = 0,
               session: Session = Depends(get_session)):
    case = _case(session, case_number)
    stmt = select(Post).where(Post.case_id == case.id)
    if platform:
        stmt = stmt.where(Post.platform == platform)
    if q:
        like = f"%{q}%"
        stmt = stmt.where((Post.text.ilike(like)) | (Post.title.ilike(like)))
    return session.exec(stmt.order_by(Post.published_at.desc()).offset(offset).limit(limit)).all()


@app.post("/cases/{case_number:path}/search", response_model=SearchSummary)
async def run_search(case_number: str, body: SearchRequest, session: Session = Depends(get_session)):
    case = _case(session, case_number)
    try:
        return await search_case(session, case, body.actor, get_settings(), body.sources, body.extra_terms)
    except ValueError as e:
        raise HTTPException(409, str(e))


@app.post("/cases/{case_number:path}/manual", status_code=201)
async def manual_evidence(case_number: str,
                          submitted_by: str = Form(..., description="Examiner adding the item"),
                          url: str = Form("", description="Instagram / Facebook / X / other post link"),
                          text: str = Form("", description="Post text or the forwarded WhatsApp message"),
                          platform: str = Form("", description="Leave empty to detect from the link"),
                          author: str = Form("", description="Account name if known (stored only as a pseudonym)"),
                          posted_at: datetime | None = Form(None),
                          notes: str = Form("", description="Where it came from, e.g. complainant name/ref"),
                          file: UploadFile | None = File(None, description="Screenshot, PDF or exported chat (.txt)"),
                          session: Session = Depends(get_session)):
    case = _case(session, case_number)
    settings = get_settings()
    data = None
    if file is not None and file.filename:
        data = await file.read(settings.max_upload_mb * 1024 * 1024 + 1)
    try:
        post = add_manual_evidence(session, settings, case, submitted_by=submitted_by, url=url, text=text,
                                   platform=platform, author=author, posted_at=posted_at, notes=notes,
                                   file_bytes=data, file_label=file.filename if data else "")
    except IntakeError as e:
        raise HTTPException(400, str(e))
    return {"post_id": post.id, "platform": post.platform, "record_sha256": post.content_sha256,
            "file_sha256": post.evidence_file_sha256 or None}


@app.get("/cases/{case_number:path}/evidence/{post_id}/file")
def evidence_file(case_number: str, post_id: int, actor: str, session: Session = Depends(get_session)):
    case = _case(session, case_number)
    post = session.get(Post, post_id)
    if not post or post.case_id != case.id or not post.evidence_file:
        raise HTTPException(404, "No file for this evidence item")
    custody.log(session, case.id, actor, "evidence_file_accessed", {"post_id": post_id})
    return FileResponse(post.evidence_file, filename=Path(post.evidence_file).name)


@app.get("/cases/{case_number:path}/verify")
def verify(case_number: str, session: Session = Depends(get_session)):
    """Re-hash all evidence and the custody chain. Use before sealing and before court submission."""
    return verify_case(session, _case(session, case_number))


# ------------------------------------------------------------------ Phase 3: detection and review
@app.post("/cases/{case_number:path}/analyze")
def analyse(case_number: str, body: AnalyseRequest, session: Session = Depends(get_session)):
    case = _case(session, case_number)
    try:
        return analyse_case(session, case, body.actor, get_settings(), body.reanalyse)
    except ValueError as e:
        raise HTTPException(409, str(e))


@app.get("/cases/{case_number:path}/flags")
def list_flags(case_number: str, status: str | None = "pending", severity: str | None = None,
               min_score: float = 0, limit: int = Query(100, le=1000),
               session: Session = Depends(get_session)):
    """Review queue, highest risk first. status=all shows every decision."""
    case = _case(session, case_number)
    stmt = select(Flag, Post).join(Post, Flag.post_id == Post.id).where(Flag.case_id == case.id,
                                                                         Flag.risk_score >= min_score)
    if status and status != "all":
        stmt = stmt.where(Flag.status == status)
    if severity:
        stmt = stmt.where(Flag.severity == severity)
    rows = session.exec(stmt.order_by(Flag.risk_score.desc()).limit(limit)).all()
    out = []
    for f, p in rows:
        claim = session.get(FactCheckClaim, f.factcheck_claim_id) if f.factcheck_claim_id else None
        out.append({
            "flag_id": f.id, "risk_score": f.risk_score, "severity": f.severity,
            "categories": [c for c in f.categories.split(",") if c], "reasons": json.loads(f.reasons_json),
            "status": f.status, "reviewer": f.reviewer, "review_note": f.review_note,
            "post": {"id": p.id, "platform": p.platform, "url": p.url, "author_hash": p.author_hash,
                     "title": p.title, "text": p.text[:1000], "published_at": p.published_at,
                     "source_type": p.source_type, "has_file": bool(p.evidence_file)},
            "factcheck": {"claim": claim.claim_text[:300], "rating": claim.rating, "publisher": claim.publisher,
                          "url": claim.review_url} if claim else None,
        })
    return out


@app.post("/cases/{case_number:path}/flags/{flag_id}/review")
def review(case_number: str, flag_id: int, body: ReviewRequest, session: Session = Depends(get_session)):
    case = _case(session, case_number)
    try:
        f = review_flag(session, case, flag_id, body.actor, body.decision, body.note)
    except LookupError as e:
        raise HTTPException(404, str(e))
    except ValueError as e:
        raise HTTPException(400 if "decision" in str(e) else 409, str(e))
    return {"flag_id": f.id, "status": f.status, "reviewer": f.reviewer, "reviewed_at": f.reviewed_at}


# ------------------------------------------------------------------ dashboard support
@app.get("/cases/{case_number:path}/stats")
def case_stats(case_number: str, session: Session = Depends(get_session)):
    """Everything the Overview screen needs in one call."""
    case = _case(session, case_number)
    posts = session.exec(select(Post.platform, Post.published_at, Post.risk_score).where(Post.case_id == case.id)).all()
    flags = session.exec(select(Flag.status, Flag.severity, Flag.categories).where(Flag.case_id == case.id)).all()
    by_platform, by_status, by_severity, by_category = {}, {}, {}, {}
    for platform, _, _ in posts:
        by_platform[platform] = by_platform.get(platform, 0) + 1
    for status, severity, cats in flags:
        by_status[status] = by_status.get(status, 0) + 1
        if status == "pending":
            by_severity[severity] = by_severity.get(severity, 0) + 1
        for c in filter(None, cats.split(",")):
            by_category[c] = by_category.get(c, 0) + 1

    # activity timeline: hourly buckets, or daily when the data spans more than 3 days
    dated = sorted((p[1], p[2]) for p in posts if p[1])
    timeline, bucket = [], "hour"
    if dated:
        span = dated[-1][0] - dated[0][0]
        bucket = "day" if span.total_seconds() > 3 * 86400 else "hour"
        fmt = "%Y-%m-%d" if bucket == "day" else "%Y-%m-%d %H:00"
        counts: dict[str, list[int]] = {}
        for t, risk in dated:
            key = t.strftime(fmt)
            row = counts.setdefault(key, [0, 0])
            row[0] += 1
            row[1] += int((risk or 0) >= get_settings().flag_threshold)
        timeline = [{"t": k, "posts": v[0], "flagged": v[1]} for k, v in sorted(counts.items())]

    return {
        "case": case, "posts_total": len(posts), "posts_by_platform": by_platform,
        "flags_by_status": by_status, "pending_by_severity": by_severity, "flags_by_category": by_category,
        "clusters": len(session.exec(select(CoordinationCluster.id).where(CoordinationCluster.case_id == case.id)).all()),
        "narratives": len(session.exec(select(Narrative.id).where(Narrative.case_id == case.id)).all()),
        "factcheck_claims": len(session.exec(select(FactCheckClaim.id)).all()),
        "timeline_bucket": bucket, "timeline": timeline[-72:],
    }


# ------------------------------------------------------------------ Phase 4: correlation
def _post_brief(p: Post) -> dict:
    return {"id": p.id, "platform": p.platform, "url": p.url, "author_hash": p.author_hash,
            "text": (p.title or p.text)[:300], "published_at": p.published_at, "risk_score": p.risk_score}


@app.post("/cases/{case_number:path}/correlate")
def correlate(case_number: str, body: AnalyseRequest, session: Session = Depends(get_session)):
    """Find coordinated clusters and narratives, then re-score all posts. Human review decisions are kept."""
    case = _case(session, case_number)
    try:
        return correlation_runner.run(session, case, body.actor, get_settings())
    except ValueError as e:
        raise HTTPException(409, str(e))


@app.get("/cases/{case_number:path}/clusters")
def list_clusters(case_number: str, session: Session = Depends(get_session)):
    case = _case(session, case_number)
    out = []
    for c in session.exec(select(CoordinationCluster).where(CoordinationCluster.case_id == case.id)
                          .order_by(CoordinationCluster.score.desc())):
        posts = [session.get(Post, i) for i in json.loads(c.post_ids_json)]
        out.append({"label": c.label, "score": c.score, "n_accounts": c.n_accounts, "n_posts": c.n_posts,
                    "evidence": json.loads(c.evidence_json), "accounts": json.loads(c.accounts_json),
                    "graph": {"nodes": json.loads(c.accounts_json),
                              "edges": [{"source": a, "target": b, "weight": w} for a, b, w in json.loads(c.edges_json)]},
                    "posts": sorted((_post_brief(p) for p in posts if p),
                                    key=lambda x: x["published_at"] or datetime.min)})
    return out


@app.get("/cases/{case_number:path}/narratives/{label}")
def narrative_detail(case_number: str, label: str, session: Session = Depends(get_session)):
    case = _case(session, case_number)
    n = session.exec(select(Narrative).where(Narrative.case_id == case.id, Narrative.label == label)).first()
    if not n:
        raise HTTPException(404, "Narrative not found")
    posts = [p for p in (session.get(Post, i) for i in json.loads(n.post_ids_json)) if p]
    timeline = sorted((_post_brief(p) for p in posts), key=lambda x: x["published_at"] or datetime.min)
    return {"label": n.label, "title": n.title, "key_terms": n.key_terms, "platforms": json.loads(n.platforms_json),
            "origin_post_id": n.origin_post_id, "timeline": timeline,
            "note": "Origin = earliest post DRISHTI collected, not necessarily the first post on the internet."}


@app.get("/cases/{case_number:path}/narratives")
def list_narratives(case_number: str, session: Session = Depends(get_session)):
    case = _case(session, case_number)
    out = []
    for n in session.exec(select(Narrative).where(Narrative.case_id == case.id)
                          .order_by(Narrative.max_risk.desc(), Narrative.n_posts.desc())):
        origin = session.get(Post, n.origin_post_id) if n.origin_post_id else None
        out.append({"label": n.label, "title": n.title, "key_terms": n.key_terms, "n_posts": n.n_posts,
                    "platforms": json.loads(n.platforms_json), "first_seen": n.first_seen,
                    "origin": _post_brief(origin) if origin else None,
                    "flagged_posts": n.flagged_posts, "max_risk": n.max_risk})
    return out


@app.get("/cases/{case_number:path}/custody")
def custody_log(case_number: str, session: Session = Depends(get_session)):
    case = _case(session, case_number)
    return {"entries": custody.entries(session, case.id), "verification": custody.verify_chain(session, case.id)}


@app.post("/cases/{case_number:path}/seal")
def seal_case(case_number: str, actor: str, allow_pending: bool = False, session: Session = Depends(get_session)):
    case = _case(session, case_number)
    if case.status == "sealed":
        raise HTTPException(409, "Already sealed")
    pending = len(session.exec(select(Flag.id).where(Flag.case_id == case.id, Flag.status == "pending")).all())
    if pending and not allow_pending:
        raise HTTPException(409, f"{pending} flag(s) still pending review. Review them, or pass allow_pending=true.")
    check = verify_case(session, case)
    if not check["valid"]:
        raise HTTPException(409, {"message": "Integrity check failed; case not sealed", "report": check})
    posts = session.exec(select(Post.content_sha256).where(Post.case_id == case.id).order_by(Post.id)).all()
    manifest_hash = hash_record(list(posts))
    case.status, case.sealed_at = "sealed", datetime.now(timezone.utc)
    session.add(case)
    session.commit()
    entry = custody.log(session, case.id, actor, "case_sealed",
                        {"evidence_items": len(posts), "manifest_sha256": manifest_hash,
                         "flags_pending_at_seal": pending})
    return {"status": "sealed", "evidence_items": len(posts), "manifest_sha256": manifest_hash,
            "custody_head": entry.entry_hash}


@app.get("/cases/{case_number:path}")
def get_case(case_number: str, session: Session = Depends(get_session)):
    case = _case(session, case_number)
    counts = dict(session.exec(select(Post.platform, func.count()).where(Post.case_id == case.id)
                               .group_by(Post.platform)).all())
    flags = dict(session.exec(select(Flag.status, func.count()).where(Flag.case_id == case.id)
                              .group_by(Flag.status)).all())
    return {"case": case, "posts_by_platform": counts, "flags_by_status": flags}


# ------------------------------------------------------------------ fact-check knowledge base
@app.post("/factchecks/import")
async def factchecks_import(body: FactCheckImport, session: Session = Depends(get_session)):
    """Pull rated claims from the Google Fact Check Tools API into the knowledge base."""
    terms = list(body.terms)
    if body.case_number:
        case = _case(session, body.case_number)
        terms += expand([k for k in case.keywords.split(",") if k.strip()], with_hashtags=False)
    if not terms:
        raise HTTPException(400, "Give terms or a case_number")
    return await factcheck.import_google(session, get_settings(), list(dict.fromkeys(terms)))


@app.post("/factchecks", status_code=201)
def factchecks_add(body: FactCheckManual, session: Session = Depends(get_session)):
    """Add a debunked claim by hand, e.g. from a fact-check article you read."""
    claim = FactCheckClaim(source="manual", claim_text=body.claim_text, rating=body.rating,
                           is_false=True,          # added by an examiner as a debunked claim
                           publisher=body.publisher, review_url=body.review_url)
    session.add(claim)
    session.commit()
    session.refresh(claim)
    return claim


@app.get("/factchecks")
def factchecks_list(q: str | None = None, limit: int = Query(100, le=1000), session: Session = Depends(get_session)):
    stmt = select(FactCheckClaim)
    if q:
        stmt = stmt.where(FactCheckClaim.claim_text.ilike(f"%{q}%"))
    return session.exec(stmt.order_by(FactCheckClaim.added_at.desc()).limit(limit)).all()


# The built React dashboard (frontend/dist) is served at /ui. Mounted last so API routes take priority.
if FRONTEND_DIST.exists():
    app.mount("/ui", StaticFiles(directory=FRONTEND_DIST, html=True), name="ui")
