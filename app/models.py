"""Database tables and API schemas.

Three tables, mirroring a forensic case file:
  Case          - who is investigating what, under which reference, for which period
  Post          - one collected public item, normalised to a common schema, with its evidence hash
  CustodyEntry  - append-only, hash-chained log of every action on the case
"""
from datetime import datetime, timezone
from typing import Optional

from pydantic import BaseModel, Field as PField
from sqlalchemy import UniqueConstraint
from sqlmodel import Field, SQLModel


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------- tables
class Case(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    case_number: str = Field(index=True, unique=True)
    title: str
    reference: str = ""                 # complaint / FIR / order number
    agency: str = ""
    case_type: str = "event_monitoring"
    description: str = ""
    investigating_officer: str = ""
    officer_id: str = ""
    examiner: str                       # logged-in system user
    keywords: str = ""                  # comma separated, as entered
    region: str = ""
    date_from: datetime
    date_to: datetime
    status: str = "open"                # open | sealed
    opened_at: datetime = Field(default_factory=utcnow)
    sealed_at: Optional[datetime] = None


class Post(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("case_id", "platform", "platform_post_id"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    case_id: int = Field(foreign_key="case.id", index=True)
    platform: str = Field(index=True)   # youtube | gdelt | hackernews | bluesky ...
    platform_post_id: str
    url: str
    author_hash: str                    # pseudonymised, never the raw handle
    text: str
    title: str = ""
    language: str = ""
    published_at: Optional[datetime] = None
    collected_at: datetime = Field(default_factory=utcnow)
    matched_query: str = ""
    raw_json: str                       # original API record, kept as evidence
    content_sha256: str = Field(index=True)
    collector_version: str = ""
    # manual intake (Instagram links, WhatsApp forwards, complainant screenshots)
    source_type: str = "api"            # api | manual
    submitted_by: str = ""
    notes: str = ""
    evidence_file: str = ""             # path inside the evidence store, named by its hash
    evidence_file_sha256: str = ""
    # filled later by the analysis modules
    risk_score: Optional[float] = None
    labels: str = ""


class CustodyEntry(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    case_id: int = Field(foreign_key="case.id", index=True)
    seq: int                            # 1, 2, 3 ... within a case
    timestamp: datetime = Field(default_factory=utcnow)
    actor: str
    action: str
    details_json: str = "{}"
    prev_hash: str
    entry_hash: str


class FactCheckClaim(SQLModel, table=True):
    """Knowledge base of claims already rated by fact-checkers (shared by all cases)."""
    __table_args__ = (UniqueConstraint("source", "review_url"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    source: str                         # google_factcheck | telegram:PIB_FactCheck | manual
    claim_text: str
    rating: str = ""                    # e.g. False, Misleading, Fake
    is_false: bool = True
    publisher: str = ""
    review_url: str
    language: str = ""
    claim_date: Optional[datetime] = None
    added_at: datetime = Field(default_factory=utcnow)


class Flag(SQLModel, table=True):
    """One flagged post, with its explanation and the analyst's decision."""
    __table_args__ = (UniqueConstraint("case_id", "post_id"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    case_id: int = Field(foreign_key="case.id", index=True)
    post_id: int = Field(foreign_key="post.id")
    risk_score: float = Field(index=True)
    severity: str                       # Critical | High | Medium | Low
    categories: str                     # comma separated category keys
    reasons_json: str                   # list of human-readable reasons
    factcheck_claim_id: Optional[int] = Field(default=None, foreign_key="factcheckclaim.id")
    model_version: str
    status: str = Field(default="pending", index=True)   # pending | confirmed | dismissed | escalated
    reviewer: str = ""
    review_note: str = ""
    reviewed_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=utcnow)


class CoordinationCluster(SQLModel, table=True):
    """Accounts that posted near-identical content within a short time window (Phase 4).

    Derived data: recomputed on every correlation run (old rows are replaced)."""
    id: Optional[int] = Field(default=None, primary_key=True)
    case_id: int = Field(foreign_key="case.id", index=True)
    label: str                          # C-01, C-02 ...
    accounts_json: str                  # pseudonymised author hashes
    post_ids_json: str
    edges_json: str                     # [[author_a, author_b, weight], ...] for the graph view
    n_accounts: int
    n_posts: int
    score: float                        # 0-1 strength of the coordination evidence
    evidence_json: str                  # plain-language evidence
    created_at: datetime = Field(default_factory=utcnow)


class Narrative(SQLModel, table=True):
    """A story told by many posts, with its earliest collected post and spread path (Phase 4)."""
    id: Optional[int] = Field(default=None, primary_key=True)
    case_id: int = Field(foreign_key="case.id", index=True)
    label: str                          # N-01, N-02 ...
    title: str                          # representative post text
    key_terms: str
    post_ids_json: str
    n_posts: int
    platforms_json: str                 # [{"platform", "first_seen", "count"}] in order of first appearance
    origin_post_id: Optional[int] = None
    first_seen: Optional[datetime] = None
    flagged_posts: int = 0
    max_risk: float = 0.0
    created_at: datetime = Field(default_factory=utcnow)


# ---------------------------------------------------------------- API schemas
class CaseCreate(BaseModel):
    case_number: str = PField(min_length=3, max_length=40, pattern=r"^[A-Za-z0-9/_\-]+$")
    title: str = PField(min_length=3, max_length=200)
    reference: str = ""
    agency: str = ""
    case_type: str = "event_monitoring"
    description: str = ""
    investigating_officer: str = ""
    officer_id: str = ""
    examiner: str = PField(min_length=1, max_length=60)
    keywords: list[str] = PField(min_length=1)
    region: str = ""
    date_from: datetime
    date_to: datetime
    public_data_declaration: bool = PField(
        description="Must be true: the examiner confirms only public data will be collected under a lawful request."
    )


class SearchRequest(BaseModel):
    actor: str
    sources: list[str] | None = None    # None = every configured source
    extra_terms: list[str] = []


class SearchSummary(BaseModel):
    case_number: str
    query_terms: list[str]
    per_source: dict[str, int]
    new_posts: int
    duplicates_skipped: int
    errors: dict[str, str]
    warnings: dict[str, list[str]] = {}


class AnalyseRequest(BaseModel):
    actor: str
    reanalyse: bool = False


class ReviewRequest(BaseModel):
    actor: str
    decision: str                       # confirmed | dismissed | escalated
    note: str = ""


class FactCheckImport(BaseModel):
    actor: str
    terms: list[str] = []
    case_number: str | None = None      # use the case keywords (expanded) as search terms


class FactCheckManual(BaseModel):
    actor: str
    claim_text: str = PField(min_length=5)
    rating: str = "False"
    publisher: str
    review_url: str = PField(pattern=r"^https?://")


class PostOut(BaseModel):
    id: int
    platform: str
    url: str
    author_hash: str
    title: str
    text: str
    published_at: Optional[datetime]
    collected_at: datetime
    matched_query: str
    content_sha256: str
    source_type: str = "api"
    evidence_file_sha256: str = ""
