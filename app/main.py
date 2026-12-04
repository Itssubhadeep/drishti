"""DRISHTI REST API.

Run:  uvicorn app.main:app --reload     then open http://127.0.0.1:8000/docs
"""
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path

from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from sqlmodel import Session, func, select

from app import custody
from app.collector import search_case
from app.config import APP_VERSION, get_settings
from app.db import get_session, init_db
from app.evidence import hash_record
from app.intake import IntakeError, add_manual_evidence, verify_case
from app.models import Case, CaseCreate, Post, PostOut, SearchRequest, SearchSummary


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


@app.get("/cases/{case_number:path}/custody")
def custody_log(case_number: str, session: Session = Depends(get_session)):
    case = _case(session, case_number)
    return {"entries": custody.entries(session, case.id), "verification": custody.verify_chain(session, case.id)}


@app.post("/cases/{case_number:path}/seal")
def seal_case(case_number: str, actor: str, session: Session = Depends(get_session)):
    case = _case(session, case_number)
    if case.status == "sealed":
        raise HTTPException(409, "Already sealed")
    check = verify_case(session, case)
    if not check["valid"]:
        raise HTTPException(409, {"message": "Integrity check failed; case not sealed", "report": check})
    posts = session.exec(select(Post.content_sha256).where(Post.case_id == case.id).order_by(Post.id)).all()
    manifest_hash = hash_record(list(posts))
    case.status, case.sealed_at = "sealed", datetime.now(timezone.utc)
    session.add(case)
    session.commit()
    entry = custody.log(session, case.id, actor, "case_sealed",
                        {"evidence_items": len(posts), "manifest_sha256": manifest_hash})
    return {"status": "sealed", "evidence_items": len(posts), "manifest_sha256": manifest_hash,
            "custody_head": entry.entry_hash}


@app.get("/cases/{case_number:path}")
def get_case(case_number: str, session: Session = Depends(get_session)):
    case = _case(session, case_number)
    counts = dict(session.exec(select(Post.platform, func.count()).where(Post.case_id == case.id)
                               .group_by(Post.platform)).all())
    return {"case": case, "posts_by_platform": counts}
