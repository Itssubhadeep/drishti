"""Collector: one search fans out to every source at the same time.

case -> expand keywords -> run connectors in parallel -> keep items inside the
case date range -> pseudonymise authors -> hash each raw record -> store new
items, skip duplicates -> write one custody entry describing the run.
"""
import asyncio
from datetime import datetime

import httpx
from sqlmodel import Session, select

from app import connectors as registry
from app import custody
from app.config import APP_VERSION, Settings
from app.connectors.base import Connector, RawItem, to_utc
from app.evidence import canonical_json, hash_record
from app.models import Case, Post, SearchSummary
from app.privacy import pseudonymise
from app.query_expansion import expand

USER_AGENT = f"DRISHTI/{APP_VERSION} (academic OSINT research; read-only)"


async def _run(conn: Connector, client, terms, since, until, limit) -> list[RawItem]:
    return await conn.search(client, terms, since, until, limit)


async def search_case(session: Session, case: Case, actor: str, settings: Settings,
                      sources: list[str] | None = None, extra_terms: list[str] | None = None,
                      client: httpx.AsyncClient | None = None) -> SearchSummary:
    if case.status != "open":
        raise ValueError("Case is sealed; no further collection allowed")

    terms = expand([k for k in case.keywords.split(",") if k.strip()], extra_terms)
    since, until = to_utc(case.date_from), to_utc(case.date_to)

    conns, errors = [], {}
    for c in registry.build(settings, sources):
        ok, why = c.available()
        (conns.append(c) if ok else errors.__setitem__(c.name, f"skipped: {why}"))

    own_client = client is None
    client = client or httpx.AsyncClient(timeout=settings.http_timeout_seconds,
                                         headers={"User-Agent": USER_AGENT})
    try:
        results = await asyncio.gather(
            *(_run(c, client, terms, since, until, settings.max_results_per_source) for c in conns),
            return_exceptions=True)
    finally:
        if own_client:
            await client.aclose()

    existing = {(p, pid) for p, pid in session.exec(
        select(Post.platform, Post.platform_post_id).where(Post.case_id == case.id))}
    per_source, warnings, new, dupes = {}, {}, 0, 0
    for conn, res in zip(conns, results):
        if isinstance(res, Exception):
            errors[conn.name] = str(res) or res.__class__.__name__
            per_source[conn.name] = 0
            continue
        kept = 0
        for item in res:
            if item.published_at and not (since <= item.published_at <= until):
                continue
            key = (conn.name, item.platform_post_id)
            if key in existing:
                dupes += 1
                continue
            existing.add(key)
            session.add(Post(
                case_id=case.id, platform=conn.name, platform_post_id=item.platform_post_id,
                url=item.url, author_hash=pseudonymise(conn.name, item.author_id),
                text=item.text, title=item.title, language=item.language,
                published_at=item.published_at, matched_query=item.matched_query,
                raw_json=canonical_json(item.raw), content_sha256=hash_record(item.raw),
                collector_version=APP_VERSION,
            ))
            kept += 1
        per_source[conn.name] = kept
        new += kept
        if getattr(conn, "last_warnings", None):
            warnings[conn.name] = conn.last_warnings[:5]
    session.commit()

    summary = SearchSummary(case_number=case.case_number, query_terms=terms, per_source=per_source,
                            new_posts=new, duplicates_skipped=dupes, errors=errors, warnings=warnings)
    custody.log(session, case.id, actor, "collection_run", summary.model_dump())
    return summary
