"""Common interface every source connector implements."""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

import httpx

from app.config import Settings


@dataclass
class RawItem:
    """One record from a source, before privacy and storage."""
    platform_post_id: str
    url: str
    author_id: str
    text: str
    published_at: datetime | None
    raw: dict[str, Any]
    title: str = ""
    language: str = ""
    matched_query: str = ""
    extra: dict[str, Any] = field(default_factory=dict)


class ConnectorError(Exception):
    pass


class Connector(ABC):
    name: str = "base"
    #: Only official, documented public APIs are used. No scraping, no login-walled content.
    access_note: str = ""

    def __init__(self, settings: Settings):
        self.settings = settings

    def available(self) -> tuple[bool, str]:
        """(True, "") if the connector can run, else (False, reason)."""
        return True, ""

    @abstractmethod
    async def search(self, client: httpx.AsyncClient, terms: list[str],
                     since: datetime, until: datetime, limit: int) -> list[RawItem]:
        ...


def to_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return to_utc(datetime.fromisoformat(value.replace("Z", "+00:00")))
    except ValueError:
        return None


def rfc3339(dt: datetime) -> str:
    return to_utc(dt).strftime("%Y-%m-%dT%H:%M:%SZ")
