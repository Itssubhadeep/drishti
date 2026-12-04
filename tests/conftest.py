import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import httpx
import pytest
from sqlmodel import Session, SQLModel, create_engine
from sqlmodel.pool import StaticPool

from app import db
from app.config import Settings

FIXTURES = Path(__file__).parent / "fixtures"


def pytest_sessionstart(session):
    """Stop early with a clear message when the tests run outside the project's .venv."""
    if sys.prefix == sys.base_prefix and not os.environ.get("DRISHTI_ALLOW_NO_VENV"):
        import pytest as _pytest
        _pytest.exit("\n\nNot running inside the project's virtual environment.\n"
                     "Activate it first:   .venv\\Scripts\\activate   (Windows)   or   source .venv/bin/activate\n"
                     "The prompt must start with (.venv). Then run the tests again.\n", returncode=2)


SINCE = datetime(2026, 7, 10, tzinfo=timezone.utc)
UNTIL = datetime(2026, 7, 25, tzinfo=timezone.utc)

SAMPLE_RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel><title>News</title>
<item><title>Kanwar Yatra: traffic diversions announced</title>
  <link>https://news.example.in/kanwar-traffic</link>
  <description>&lt;p&gt;Police announce diversions for kanwar yatra&lt;/p&gt;</description>
  <pubDate>Mon, 13 Jul 2026 08:00:00 +0530</pubDate><source url="https://news.example.in">Example News</source></item>
<item><title>Old story about kanwar yatra</title><link>https://news.example.in/old</link>
  <pubDate>Tue, 01 Jul 2025 08:00:00 +0530</pubDate></item>
</channel></rss>"""


@pytest.fixture(autouse=True)
def _isolate_from_real_config(monkeypatch):
    """Tests must never see the developer's real .env or DRISHTI_* variables."""
    import os
    for k in list(os.environ):
        if k.upper().startswith("DRISHTI_"):
            monkeypatch.delenv(k, raising=False)


@pytest.fixture
def settings(tmp_path):
    return Settings(_env_file=None, pseudonym_key="test-key", youtube_api_key="TEST", database_url="sqlite://",
                    bluesky_handle="tester.bsky.social", bluesky_app_password="app-pass",
                    evidence_dir=str(tmp_path / "evidence"), max_upload_mb=1,
                    telegram_channels_file=str(tmp_path / "no_channels.json"),   # never the real watch list
                    rss_feeds_file=str(FIXTURES / "rss_feeds_test.json"))         # never the real feed list


@pytest.fixture
def engine():
    from app import models  # noqa: F401
    eng = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(eng)
    db.set_engine(eng)
    return eng


@pytest.fixture
def session(engine):
    with Session(engine) as s:
        yield s


def fake_api(request: httpx.Request) -> httpx.Response:
    """Offline stand-in for every external API, so tests never touch the network."""
    host, path = request.url.host, request.url.path
    if host == "www.googleapis.com":
        return httpx.Response(200, json={"items": [
            {"id": {"videoId": "vid1"}, "snippet": {"channelId": "UC_abc", "title": "Kanwar Yatra live",
             "description": "Kanwar yatra route update", "publishedAt": "2026-07-14T09:12:00Z"}},
            {"id": {"videoId": "old"}, "snippet": {"channelId": "UC_x", "title": "Out of range",
             "description": "", "publishedAt": "2025-01-01T00:00:00Z"}},
        ]})
    if host == "api.gdeltproject.org":
        return httpx.Response(200, json={"articles": [
            {"url": "https://news.example.in/kanwar-1", "title": "Kanwar Yatra traffic advisory",
             "seendate": "20260715T101500Z", "domain": "news.example.in", "language": "English"}]})
    if host == "hn.algolia.com":
        return httpx.Response(200, json={"hits": []})
    if host == "bsky.social" and path.endswith("createSession"):
        return httpx.Response(200, json={"accessJwt": "jwt"})
    if host == "news.google.com":
        return httpx.Response(200, content=SAMPLE_RSS.encode(), headers={"content-type": "application/rss+xml"})
    if path.endswith("app.bsky.feed.searchPosts"):
        q = request.url.params.get("q")
        return httpx.Response(200, json={"posts": [
            {"uri": "at://did:plc:aaa/app.bsky.feed.post/3kx1", "author": {"did": "did:plc:aaa", "handle": "a.bsky.social"},
             "record": {"text": f"post about {q}", "createdAt": "2026-07-16T07:55:00Z", "langs": ["en"]}}]})
    return httpx.Response(404, text="not mocked")


@pytest.fixture
def mock_client():
    return httpx.AsyncClient(transport=httpx.MockTransport(fake_api))


def dumps(o):
    return json.dumps(o)
