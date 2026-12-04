"""GDELT DOC 2.0 API connector (worldwide online news, free, no key).

Notes:
- The DOC API covers a rolling window of recent months, not all history.
- Keep to about one request every 5 seconds.
- Only Latin-script terms are sent; GDELT matches non-English coverage via translation.
Docs: https://blog.gdeltproject.org/gdelt-doc-2-0-api-debuts/
"""
import asyncio
from datetime import datetime, timezone

import httpx

from app.connectors.base import Connector, ConnectorError, RawItem, to_utc
from app.query_expansion import is_latin

API = "https://api.gdeltproject.org/api/v2/doc/doc"


def _gdelt_time(dt: datetime) -> str:
    return to_utc(dt).strftime("%Y%m%d%H%M%S")


def _parse_seendate(v: str | None) -> datetime | None:
    try:
        return datetime.strptime(v, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc) if v else None
    except ValueError:
        return None


def build_query(terms: list[str], country: str | None = "IN") -> str:
    parts = [f'"{t}"' if " " in t else t for t in terms if is_latin(t) and not t.startswith("#")]
    if not parts:
        raise ConnectorError("GDELT needs at least one Latin-script term")
    q = parts[0] if len(parts) == 1 else "(" + " OR ".join(parts) + ")"
    return f"{q} sourcecountry:{country}" if country else q


class GdeltConnector(Connector):
    name = "gdelt"
    access_note = "GDELT DOC 2.0 public API, no key, news metadata only."
    max_retries = 3
    retry_wait_seconds = 6.0

    async def search(self, client: httpx.AsyncClient, terms: list[str],
                     since: datetime, until: datetime, limit: int) -> list[RawItem]:
        query = build_query(terms)
        params = {"query": query, "mode": "ArtList", "format": "json", "sort": "DateDesc",
                  "maxrecords": min(limit, 250),
                  "startdatetime": _gdelt_time(since), "enddatetime": _gdelt_time(until)}
        # GDELT allows ~1 request per 5 s per IP and answers 429 when busy: wait and retry
        for attempt in range(self.max_retries + 1):
            r = await client.get(API, params=params)
            if r.status_code != 429 or attempt == self.max_retries:
                break
            await asyncio.sleep(self.retry_wait_seconds * (attempt + 1))
        if r.status_code == 429:
            raise ConnectorError("GDELT rate limit (429) after retries; try again in a minute")
        if r.status_code != 200:
            raise ConnectorError(f"GDELT HTTP {r.status_code}: {r.text[:200]}")
        try:
            data = r.json()
        except ValueError:
            # GDELT reports query problems as plain text
            raise ConnectorError(f"GDELT: {r.text.strip()[:200]}")
        items = []
        for a in data.get("articles", []):
            url = a.get("url")
            if not url:
                continue
            items.append(RawItem(
                platform_post_id=url, url=url,
                author_id=a.get("domain", ""),          # the publisher, not a person
                title=a.get("title", ""), text=a.get("title", ""),
                published_at=_parse_seendate(a.get("seendate")),
                language=a.get("language", ""), matched_query=query, raw=a,
            ))
        return items
