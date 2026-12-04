"""Hacker News connector via the free Algolia HN Search API (no key).

Docs: https://hn.algolia.com/api
"""
import asyncio
import html
import re
from datetime import datetime

import httpx

from app.connectors.base import Connector, ConnectorError, RawItem, parse_iso, to_utc
from app.query_expansion import is_latin

API = "https://hn.algolia.com/api/v1/search_by_date"
_TAGS = re.compile(r"<[^>]+>")


class HackerNewsConnector(Connector):
    name = "hackernews"
    access_note = "Algolia HN Search public API, no key."

    async def _one(self, client, term, since, until, limit):
        params = {
            "query": term, "tags": "(story,comment)", "hitsPerPage": min(limit, 100),
            "numericFilters": f"created_at_i>{int(to_utc(since).timestamp())},"
                              f"created_at_i<{int(to_utc(until).timestamp())}",
        }
        r = await client.get(API, params=params)
        if r.status_code != 200:
            raise ConnectorError(f"HN HTTP {r.status_code}")
        out = []
        for h in r.json().get("hits", []):
            body = h.get("comment_text") or h.get("story_text") or h.get("title") or ""
            oid = h.get("objectID")
            if not oid:
                continue
            out.append(RawItem(
                platform_post_id=str(oid),
                url=f"https://news.ycombinator.com/item?id={oid}",
                author_id=h.get("author", ""), title=h.get("title") or "",
                text=html.unescape(_TAGS.sub(" ", body)).strip(),
                published_at=parse_iso(h.get("created_at")), matched_query=term, raw=h,
            ))
        return out

    async def search(self, client: httpx.AsyncClient, terms: list[str],
                     since: datetime, until: datetime, limit: int) -> list[RawItem]:
        latin = [t for t in terms if is_latin(t) and not t.startswith("#")][:5]
        results = await asyncio.gather(*(self._one(client, t, since, until, limit) for t in latin))
        return [item for batch in results for item in batch]
