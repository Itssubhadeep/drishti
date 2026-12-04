"""Manual evidence intake: for platforms that cannot be collected automatically.

Typical uses: an Instagram post link, a WhatsApp forward a complainant shows,
a Facebook post screenshot. The item gets the same treatment as collected data:
pseudonymised author, SHA-256 of the record, SHA-256 of the attached file,
write-once storage and a custody entry.

File safety:
- type is decided by the file's magic bytes, never by its name or extension
- the stored file is named by its own SHA-256 (user file names never touch the disk)
- size limit, and the stored file is made read-only
"""
import json
import os
import stat
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

from sqlmodel import Session, select

from app import custody
from app.config import APP_VERSION, Settings
from app.connectors.base import to_utc
from app.evidence import canonical_json, hash_record, sha256_hex
from app.models import Case, Post
from app.privacy import pseudonymise

PLATFORM_HOSTS = {
    "instagram.com": "instagram", "facebook.com": "facebook", "fb.watch": "facebook",
    "x.com": "x", "twitter.com": "x", "youtube.com": "youtube", "youtu.be": "youtube",
    "t.me": "telegram", "wa.me": "whatsapp", "whatsapp.com": "whatsapp", "chat.whatsapp.com": "whatsapp",
    "sharechat.com": "sharechat", "threads.net": "threads", "bsky.app": "bluesky",
}


class IntakeError(ValueError):
    pass


def detect_type(data: bytes) -> str:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    if data.startswith(b"%PDF-"):
        return "pdf"
    try:
        data.decode("utf-8")              # exported WhatsApp chats are plain text
        return "txt"
    except UnicodeDecodeError:
        raise IntakeError("Unsupported file type. Allowed: PNG, JPG, WEBP, PDF, UTF-8 text")


def detect_platform(url: str) -> str:
    host = (urlparse(url).hostname or "").lower().removeprefix("www.").removeprefix("m.")
    for h, name in PLATFORM_HOSTS.items():
        if host == h or host.endswith("." + h):
            return name
    return "web"


def store_file(settings: Settings, case_id: int, data: bytes) -> tuple[str, str]:
    if len(data) > settings.max_upload_mb * 1024 * 1024:
        raise IntakeError(f"File larger than {settings.max_upload_mb} MB")
    if not data:
        raise IntakeError("Empty file")
    ext = detect_type(data)
    digest = sha256_hex(data)
    folder = Path(settings.evidence_dir) / str(case_id)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{digest}.{ext}"
    if not path.exists():                 # write once; identical uploads share one file
        path.write_bytes(data)
        os.chmod(path, stat.S_IREAD | stat.S_IRGRP)
    return str(path), digest


def add_manual_evidence(session: Session, settings: Settings, case: Case, *, submitted_by: str,
                        url: str = "", text: str = "", platform: str = "", author: str = "",
                        posted_at: datetime | None = None, notes: str = "",
                        file_bytes: bytes | None = None, file_label: str = "") -> Post:
    if case.status != "open":
        raise IntakeError("Case is sealed; no new evidence can be added")
    url, text = url.strip(), text.strip()
    if not (url or text or file_bytes):
        raise IntakeError("Provide at least a link, the post text, or a screenshot/file")
    if url and urlparse(url).scheme not in ("http", "https"):
        raise IntakeError("Link must start with http:// or https://")
    platform = (platform or (detect_platform(url) if url else "whatsapp_forward")).lower()

    file_path, file_hash = ("", "")
    if file_bytes:
        file_path, file_hash = store_file(settings, case.id, file_bytes)

    record = {
        "intake": "manual", "platform": platform, "url": url, "text": text,
        "author_hash": pseudonymise(platform, author) if author else "",
        "posted_at": to_utc(posted_at).isoformat() if posted_at else None,
        "notes": notes, "submitted_by": submitted_by,
        "file_sha256": file_hash, "file_label": file_label[:120],
        "received_at": datetime.now(timezone.utc).isoformat(),
    }
    post_id = url or f"manual:{hash_record({'t': text, 'f': file_hash})[:24]}"
    if session.exec(select(Post).where(Post.case_id == case.id, Post.platform == platform,
                                       Post.platform_post_id == post_id)).first():
        raise IntakeError("This item is already in the case")

    post = Post(
        case_id=case.id, platform=platform, platform_post_id=post_id, url=url,
        author_hash=record["author_hash"] or "usr_unknown", text=text, title=notes[:200],
        published_at=to_utc(posted_at) if posted_at else None, matched_query="",
        raw_json=canonical_json(record), content_sha256=hash_record(record),
        collector_version=APP_VERSION, source_type="manual", submitted_by=submitted_by,
        notes=notes, evidence_file=file_path, evidence_file_sha256=file_hash,
    )
    session.add(post)
    session.commit()
    session.refresh(post)
    custody.log(session, case.id, submitted_by, "manual_evidence_added",
                {"post_id": post.id, "platform": platform, "url": url,
                 "record_sha256": post.content_sha256, "file_sha256": file_hash})
    return post


def verify_case(session: Session, case: Case) -> dict:
    """Re-hash every stored record and file and compare with the hashes saved at collection."""
    bad_records, bad_files, missing_files, checked_files = [], [], [], 0
    posts = session.exec(select(Post).where(Post.case_id == case.id)).all()
    for p in posts:
        if hash_record(json.loads(p.raw_json)) != p.content_sha256:
            bad_records.append(p.id)
        if p.evidence_file:
            checked_files += 1
            f = Path(p.evidence_file)
            if not f.exists():
                missing_files.append(p.id)
            elif sha256_hex(f.read_bytes()) != p.evidence_file_sha256:
                bad_files.append(p.id)
    chain = custody.verify_chain(session, case.id)
    ok = not (bad_records or bad_files or missing_files) and chain["valid"]
    return {"valid": ok, "records_checked": len(posts), "files_checked": checked_files,
            "modified_records": bad_records, "modified_files": bad_files,
            "missing_files": missing_files, "custody_chain": chain}
