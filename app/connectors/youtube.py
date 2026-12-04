"""YouTube Data API v3 connector.

Uses search.list with the  |  (OR) operator so all query variants cost ONE call.
Quota: search.list has its own small daily bucket, so keep searches deliberate.
Docs: https://developers.google.com/youtube/v3/docs/search/list
"""
from datetime import datetime

import httpx

from app.connectors.base import Connector, ConnectorError, RawItem, parse_iso, rfc3339

API = "https://www.googleapis.com/youtube/v3/search"


class YouTubeConnector(Connector):
    name = "youtube"
    access_note = "Official YouTube Data API v3, API key, public videos only."

    def available(self):
        if not self.settings.youtube_api_key:
            return False, "DRISHTI_YOUTUBE_API_KEY not set"
        return True, ""

    async def search(self, client: httpx.AsyncClient, terms: list[str],
                     since: datetime, until: datetime, limit: int) -> list[RawItem]:
        q = "|".join(t for t in terms if not t.startswith("#"))
        params = {
            "part": "snippet", "type": "video", "q": q, "order": "date",
            "publishedAfter": rfc3339(since), "publishedBefore": rfc3339(until),
            "maxResults": min(limit, 50), "regionCode": "IN",
            "key": self.settings.youtube_api_key,
        }
        r = await client.get(API, params=params)
        if r.status_code != 200:
            raise ConnectorError(f"YouTube HTTP {r.status_code}: {r.text[:200]}")
        items = []
        for it in r.json().get("items", []):
            vid = it.get("id", {}).get("videoId")
            sn = it.get("snippet", {})
            if not vid:
                continue
            items.append(RawItem(
                platform_post_id=vid,
                url=f"https://www.youtube.com/watch?v={vid}",
                author_id=sn.get("channelId", ""),
                title=sn.get("title", ""),
                text=sn.get("description", ""),
                published_at=parse_iso(sn.get("publishedAt")),
                language=sn.get("defaultLanguage", ""),
                matched_query=q,
                raw=it,
            ))
        return items
