"""Bluesky connector via app.bsky.feed.searchPosts.

Bluesky may require a logged-in session for search. Use an APP PASSWORD
(Settings -> App passwords), never the main account password. The connector
only READS; it never posts, likes or follows (passive mode).
Docs: https://docs.bsky.app/docs/api/app-bsky-feed-search-posts
"""
import asyncio
from datetime import datetime

import httpx

from app.connectors.base import Connector, ConnectorError, RawItem, parse_iso, rfc3339

PUBLIC = "https://public.api.bsky.app/xrpc"
PDS = "https://bsky.social/xrpc"


class BlueskyConnector(Connector):
    name = "bluesky"
    access_note = "Official AT Protocol API, read-only, app password."

    async def _auth(self, client) -> tuple[str, dict]:
        if not (self.settings.bluesky_handle and self.settings.bluesky_app_password):
            return PUBLIC, {}
        r = await client.post(f"{PDS}/com.atproto.server.createSession", json={
            "identifier": self.settings.bluesky_handle,
            "password": self.settings.bluesky_app_password})
        if r.status_code != 200:
            raise ConnectorError(f"Bluesky login failed (HTTP {r.status_code})")
        return PDS, {"Authorization": f"Bearer {r.json()['accessJwt']}"}

    async def _one(self, client, base, headers, term, since, until, limit):
        r = await client.get(f"{base}/app.bsky.feed.searchPosts", headers=headers, params={
            "q": term, "since": rfc3339(since), "until": rfc3339(until),
            "limit": min(limit, 100), "sort": "latest"})
        if r.status_code in (401, 403):
            raise ConnectorError("Bluesky search needs login: set DRISHTI_BLUESKY_HANDLE and APP_PASSWORD")
        if r.status_code != 200:
            raise ConnectorError(f"Bluesky HTTP {r.status_code}")
        out = []
        for p in r.json().get("posts", []):
            uri, author = p.get("uri", ""), p.get("author", {})
            rkey = uri.rsplit("/", 1)[-1]
            rec = p.get("record", {})
            out.append(RawItem(
                platform_post_id=uri,
                url=f"https://bsky.app/profile/{author.get('handle', author.get('did', ''))}/post/{rkey}",
                author_id=author.get("did", ""), text=rec.get("text", ""),
                published_at=parse_iso(rec.get("createdAt") or p.get("indexedAt")),
                language=",".join(rec.get("langs", []) or []), matched_query=term, raw=p,
            ))
        return out

    async def search(self, client: httpx.AsyncClient, terms: list[str],
                     since: datetime, until: datetime, limit: int) -> list[RawItem]:
        base, headers = await self._auth(client)
        results = await asyncio.gather(*(self._one(client, base, headers, t, since, until, limit)
                                         for t in terms[:6]))
        return [item for batch in results for item in batch]
