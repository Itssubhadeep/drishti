import asyncio

from fastapi.testclient import TestClient
from sqlmodel import select

from app import collector, config
from app.connectors.gdelt import build_query
from app.models import Post
from tests.conftest import fake_api

CASE = {
    "case_number": "CC/2026/0147", "title": "Kanwar Yatra 2026 monitoring",
    "agency": "District Cyber Cell", "examiner": "Analyst-02", "keywords": ["Kanwar Yatra"],
    "date_from": "2026-07-10T00:00:00Z", "date_to": "2026-07-25T00:00:00Z",
    "public_data_declaration": True,
}


def test_gdelt_query_uses_latin_terms_only():
    q = build_query(["kanwar yatra", "कांवड़ यात्रा", "kanwariya", "#kanwaryatra"])
    assert q == '("kanwar yatra" OR kanwariya) sourcecountry:IN'


def test_full_flow_through_api(engine, settings, monkeypatch):
    import httpx
    from app import main

    monkeypatch.setattr(config, "get_settings", lambda: settings)
    monkeypatch.setattr(main, "get_settings", lambda: settings)
    real_client = httpx.AsyncClient
    monkeypatch.setattr(collector.httpx, "AsyncClient",
                        lambda **kw: real_client(transport=httpx.MockTransport(fake_api)))

    with TestClient(main.app) as api:
        bad = dict(CASE, public_data_declaration=False)
        assert api.post("/cases", json=bad).status_code == 400          # declaration enforced

        created = api.post("/cases", json=CASE)
        assert created.status_code == 201 and created.json()["case_number"] == "CC/2026/0147"
        assert api.post("/cases", json=CASE).status_code == 409          # duplicate number

        r = api.post("/cases/CC/2026/0147/search", json={"actor": "Analyst-02"})
        assert r.status_code == 200, r.text
        s = r.json()
        assert s["per_source"]["youtube"] == 1          # out-of-range video dropped
        assert s["per_source"]["gdelt"] == 1
        assert s["per_source"]["bluesky"] == 1          # same post for every term -> stored once
        assert s["per_source"]["rss"] == 1              # in-range story kept, 2025 story dropped
        assert "rss" in s["warnings"]                   # publisher feeds unreachable in test -> warned, not fatal
        assert s["errors"] == {"telegram": "skipped: DRISHTI_TELEGRAM_API_ID / API_HASH not set"}

        again = api.post("/cases/CC/2026/0147/search", json={"actor": "Analyst-02"}).json()
        assert again["new_posts"] == 0 and again["duplicates_skipped"] >= 3

        posts = api.get("/cases/CC/2026/0147/posts").json()
        assert len(posts) == 4
        assert all(p["author_hash"].startswith("usr_") for p in posts)
        assert not any("UC_abc" in p["author_hash"] or "did:plc" in p["author_hash"] for p in posts)

        assert api.get("/cases/CC/2026/0147/verify").json()["valid"] is True
        sealed = api.post("/cases/CC/2026/0147/seal", params={"actor": "IO-1"}).json()
        assert sealed["evidence_items"] == 4 and len(sealed["manifest_sha256"]) == 64
        assert api.post("/cases/CC/2026/0147/search", json={"actor": "x"}).status_code == 409

        log = api.get("/cases/CC/2026/0147/custody").json()
        assert [e["action"] for e in log["entries"]] == ["case_opened", "collection_run",
                                                        "collection_run", "case_sealed"]
        assert log["verification"]["valid"] is True


def test_one_failing_source_does_not_stop_the_others(session, settings, mock_client, monkeypatch):
    from app.connectors.youtube import YouTubeConnector
    from app.models import Case
    from tests.conftest import SINCE, UNTIL

    async def boom(*a, **k):
        raise RuntimeError("quota exceeded")

    c = Case(case_number="T/2", title="t", examiner="a", keywords="kanwar yatra", date_from=SINCE, date_to=UNTIL)
    session.add(c); session.commit(); session.refresh(c)
    monkeypatch.setattr(YouTubeConnector, "search", boom)
    s = asyncio.run(collector.search_case(session, c, "a", settings, client=mock_client))
    assert "quota exceeded" in s.errors["youtube"]
    assert s.per_source["gdelt"] == 1
    assert session.exec(select(Post)).all()


def test_gdelt_retries_after_rate_limit(settings, monkeypatch):
    import httpx
    from app.connectors.gdelt import GdeltConnector
    from tests.conftest import SINCE, UNTIL

    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(429, text="Please limit requests to one every 5 seconds")
        return fake_api(request)

    conn = GdeltConnector(settings)
    conn.retry_wait_seconds = 0          # don't actually sleep in tests
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    items = asyncio.run(conn.search(client, ["kanwar yatra"], SINCE, UNTIL, 10))
    assert calls["n"] == 2 and len(items) == 1
