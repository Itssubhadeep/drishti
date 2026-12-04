"""News RSS connector: a redundant news source alongside GDELT.

Two kinds of feeds (config/rss_feeds.json):
  feeds         publisher feeds (latest items); we keep items whose title or
                summary contains a search term
  search_feeds  keyword search feeds; one request per term

Security: feeds are untrusted XML, so they are parsed with defusedxml, which
blocks entity-expansion ("billion laughs") and external-entity (XXE) attacks.
"""
import asyncio
import html
import json
import re
from datetime import datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import quote_plus

import httpx
from defusedxml import ElementTree as SafeET

from app.connectors.base import Connector, ConnectorError, RawItem, parse_iso, to_utc

FEEDS_FILE = Path(__file__).resolve().parents[2] / "config" / "rss_feeds.json"
ATOM = "{http://www.w3.org/2005/Atom}"
_TAGS = re.compile(r"<[^>]+>")
MAX_FEED_BYTES = 5 * 1024 * 1024


def _clean(s: str | None) -> str:
    return " ".join(html.unescape(_TAGS.sub(" ", s or "")).split())


def _date(s: str | None) -> datetime | None:
    if not s:
        return None
    try:
        return to_utc(parsedate_to_datetime(s))        # RSS: RFC 822 dates
    except (TypeError, ValueError):
        return parse_iso(s)                            # Atom: ISO 8601


def parse_feed(xml_bytes: bytes) -> list[dict]:
    """Parse RSS 2.0 or Atom into simple dicts. Raises ConnectorError on bad XML."""
    try:
        root = SafeET.fromstring(xml_bytes)
    except Exception as e:  # defusedxml raises several exception types
        raise ConnectorError(f"unreadable feed ({e.__class__.__name__})")
    items = []
    for it in root.iter("item"):                                          # RSS
        items.append({"title": _clean(it.findtext("title")), "link": (it.findtext("link") or "").strip(),
                      "summary": _clean(it.findtext("description")), "published": it.findtext("pubDate"),
                      "guid": (it.findtext("guid") or "").strip(),
                      "source": _clean(it.findtext("source"))})
    for it in root.iter(f"{ATOM}entry"):                                  # Atom
        link = it.find(f"{ATOM}link")
        items.append({"title": _clean(it.findtext(f"{ATOM}title")),
                      "link": link.get("href", "") if link is not None else "",
                      "summary": _clean(it.findtext(f"{ATOM}summary") or it.findtext(f"{ATOM}content")),
                      "published": it.findtext(f"{ATOM}updated") or it.findtext(f"{ATOM}published"),
                      "guid": (it.findtext(f"{ATOM}id") or "").strip(), "source": ""})
    return items


def load_feeds(path: Path = FEEDS_FILE) -> dict:
    if not path.exists():
        return {"feeds": [], "search_feeds": []}
    return json.loads(path.read_text(encoding="utf-8"))


class RssConnector(Connector):
    name = "rss"
    access_note = "Public RSS/Atom news feeds, parsed safely, headlines and summaries only."

    def __init__(self, settings, feeds_config: dict | None = None):
        super().__init__(settings)
        self.config = feeds_config if feeds_config is not None else load_feeds()

    def available(self):
        if not (self.config.get("feeds") or self.config.get("search_feeds")):
            return False, "no feeds in config/rss_feeds.json"
        return True, ""

    async def _fetch(self, client: httpx.AsyncClient, name: str, url: str) -> list[dict]:
        r = await client.get(url, follow_redirects=True)
        if r.status_code != 200:
            raise ConnectorError(f"{name}: HTTP {r.status_code}")
        if len(r.content) > MAX_FEED_BYTES:
            raise ConnectorError(f"{name}: feed too large")
        for entry in (items := parse_feed(r.content)):
            entry["feed"] = name
        return items

    async def search(self, client: httpx.AsyncClient, terms: list[str],
                     since: datetime, until: datetime, limit: int) -> list[RawItem]:
        terms = [t for t in terms if not t.startswith("#")]
        jobs, labels = [], []
        for f in self.config.get("feeds", []):
            jobs.append(self._fetch(client, f["name"], f["url"])); labels.append(("feed", f["name"], None))
        for f in self.config.get("search_feeds", []):
            for t in terms[:6]:
                url = f["url"].replace("{query}", quote_plus(t))
                jobs.append(self._fetch(client, f["name"], url)); labels.append(("search", f["name"], t))
        results = await asyncio.gather(*jobs, return_exceptions=True)

        out, seen, failures = [], set(), []
        for (kind, feed, term), res in zip(labels, results):
            if isinstance(res, Exception):
                failures.append(str(res)); continue
            for e in res:
                key = e["link"] or e["guid"]
                if not key or key in seen:
                    continue
                hay = f"{e['title']} {e['summary']}".lower()
                matched = term if kind == "search" else next((t for t in terms if t.lower() in hay), None)
                if not matched:
                    continue
                published = _date(e["published"])
                if published and not (to_utc(since) <= published <= to_utc(until)):
                    continue
                seen.add(key)
                out.append(RawItem(
                    platform_post_id=key, url=e["link"] or e["guid"],
                    author_id=e.get("source") or feed,             # the publisher, not a person
                    title=e["title"], text=e["summary"] or e["title"],
                    published_at=published, matched_query=matched, raw=e))
        if failures and not out and len(failures) == len(jobs):
            raise ConnectorError("all feeds failed: " + "; ".join(failures[:3]))
        self.last_warnings = failures                               # partial failures, reported by collector
        return out[: max(limit, 1) * 4]
