"""Chain-of-custody log, hash-chained like a mini blockchain.

entry_hash = SHA-256( prev_hash | seq | timestamp | actor | action | details )

Editing or deleting any past entry breaks every hash after it, and
verify_chain() reports exactly where.
"""
from datetime import datetime, timezone

from sqlmodel import Session, select

from app.evidence import canonical_json, sha256_hex
from app.models import CustodyEntry

GENESIS = "0" * 64


def _ts(dt: datetime) -> str:
    if dt.tzinfo is None:            # SQLite drops tzinfo; values are stored in UTC
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat(timespec="microseconds")


def _compute_hash(prev_hash: str, seq: int, ts: datetime, actor: str, action: str, details_json: str) -> str:
    return sha256_hex("|".join([prev_hash, str(seq), _ts(ts), actor, action, details_json]))


def log(session: Session, case_id: int, actor: str, action: str, details: dict | None = None) -> CustodyEntry:
    last = session.exec(
        select(CustodyEntry).where(CustodyEntry.case_id == case_id).order_by(CustodyEntry.seq.desc())
    ).first()
    seq = (last.seq + 1) if last else 1
    prev_hash = last.entry_hash if last else GENESIS
    ts = datetime.now(timezone.utc)
    details_json = canonical_json(details or {})
    entry = CustodyEntry(
        case_id=case_id, seq=seq, timestamp=ts, actor=actor, action=action,
        details_json=details_json, prev_hash=prev_hash,
        entry_hash=_compute_hash(prev_hash, seq, ts, actor, action, details_json),
    )
    session.add(entry)
    session.commit()
    session.refresh(entry)
    return entry


def entries(session: Session, case_id: int) -> list[CustodyEntry]:
    return list(session.exec(
        select(CustodyEntry).where(CustodyEntry.case_id == case_id).order_by(CustodyEntry.seq)
    ))


def verify_chain(session: Session, case_id: int) -> dict:
    prev = GENESIS
    rows = entries(session, case_id)
    for e in rows:
        expected = _compute_hash(prev, e.seq, e.timestamp, e.actor, e.action, e.details_json)
        if e.prev_hash != prev or e.entry_hash != expected:
            return {"valid": False, "entries": len(rows), "broken_at_seq": e.seq}
        prev = e.entry_hash
    return {"valid": True, "entries": len(rows), "head_hash": prev}
