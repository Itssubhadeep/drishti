import asyncio
import os
import stat
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text

from app import config
from app.connectors import telegram as tg_mod
from app.connectors.base import ConnectorError
from app.connectors.rss import RssConnector, parse_feed
from app.connectors.telegram import TelegramConnector
from tests.conftest import SAMPLE_RSS, SINCE, UNTIL

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
CASE = {"case_number": "CC/2026/0200", "title": "Manual intake test", "examiner": "Analyst-02",
        "keywords": ["Kanwar Yatra"], "date_from": "2026-07-10T00:00:00Z",
        "date_to": "2026-07-25T00:00:00Z", "public_data_declaration": True}


# ------------------------------------------------------------------ RSS
def test_rss_parser_reads_rss_and_atom():
    items = parse_feed(SAMPLE_RSS.encode())
    assert items[0]["title"].startswith("Kanwar Yatra") and items[0]["summary"] == "Police announce diversions for kanwar yatra"
    atom = b"""<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Kanwad yatra update</title>
      <link href="https://ex.in/a"/><updated>2026-07-12T10:00:00Z</updated><id>tag:1</id></entry></feed>"""
    assert parse_feed(atom)[0]["link"] == "https://ex.in/a"


def test_rss_parser_blocks_xml_bomb():
    bomb = b"""<?xml version="1.0"?><!DOCTYPE lolz [<!ENTITY lol "lol">
      <!ENTITY lol2 "&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;">]><rss><channel><item>
      <title>&lol2;</title></item></channel></rss>"""
    with pytest.raises(ConnectorError):
        parse_feed(bomb)


def test_rss_keyword_and_date_filter(settings, mock_client):
    conn = RssConnector(settings, {"feeds": [{"name": "GN", "url": "https://news.google.com/rss/x"}],
                                   "search_feeds": []})
    items = asyncio.run(conn.search(mock_client, ["kanwar yatra"], SINCE, UNTIL, 50))
    assert [i.url for i in items] == ["https://news.example.in/kanwar-traffic"]


# ------------------------------------------------------------------ Telegram
class _Msg:
    def __init__(self, i, day, text):
        self.id, self.message, self.sender_id = i, text, None
        self.date = datetime(2026, 7, day, 10, tzinfo=timezone.utc)
        self.views, self.forwards, self.media, self.fwd_from = 100, 5, None, None


class _FakeTelegram:
    async def connect(self): pass
    async def disconnect(self): pass
    async def is_user_authorized(self): return True

    def iter_messages(self, chan, search, offset_date, limit):
        msgs = [_Msg(3, 20, f"rumour about {search}"), _Msg(2, 12, f"{search} news"), _Msg(1, 2, "too old")]

        async def gen():
            for m in msgs:
                yield m
        return gen()


def test_telegram_reads_watched_channels_within_dates(settings, monkeypatch):
    settings.telegram_api_id, settings.telegram_api_hash = "123", "abc"
    settings.telegram_channels = "@examplechannel"
    monkeypatch.setattr(tg_mod, "make_client", lambda s: _FakeTelegram())
    conn = TelegramConnector(settings)
    assert conn.available() == (True, "")
    items = asyncio.run(conn.search(None, ["kanwar yatra"], SINCE, UNTIL, 50))
    assert [i.url for i in items] == ["https://t.me/examplechannel/3", "https://t.me/examplechannel/2"]


def test_telegram_skipped_without_credentials(settings):
    assert TelegramConnector(settings).available()[0] is False


# ------------------------------------------------------------------ manual intake + integrity
@pytest.fixture
def api(engine, settings, monkeypatch):
    from app import main
    monkeypatch.setattr(config, "get_settings", lambda: settings)
    monkeypatch.setattr(main, "get_settings", lambda: settings)
    with TestClient(main.app) as c:
        assert c.post("/cases", json=CASE).status_code == 201
        yield c


def test_manual_instagram_link_with_screenshot(api, settings):
    r = api.post("/cases/CC/2026/0200/manual",
                 data={"submitted_by": "Analyst-02", "url": "https://www.instagram.com/p/ABC123/",
                       "text": "abusive caption text", "author": "some_account", "notes": "Complaint ref 42"},
                 files={"file": ("../../evil name.png", PNG, "image/png")})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["platform"] == "instagram" and len(body["file_sha256"]) == 64
    stored = Path(settings.evidence_dir) / "1" / f"{body['file_sha256']}.png"
    assert stored.exists()                                   # named by hash, not by the uploaded name
    assert not os.stat(stored).st_mode & stat.S_IWUSR        # read-only

    posts = api.get("/cases/CC/2026/0200/posts").json()
    assert posts[0]["source_type"] == "manual" and "some_account" not in posts[0]["author_hash"]
    dup = api.post("/cases/CC/2026/0200/manual",
                   data={"submitted_by": "Analyst-02", "url": "https://www.instagram.com/p/ABC123/"})
    assert dup.status_code == 400


def test_whatsapp_forward_text_only(api):
    r = api.post("/cases/CC/2026/0200/manual",
                 data={"submitted_by": "Analyst-02", "text": "Forwarded: route closed due to clash (fake?)"})
    assert r.status_code == 201 and r.json()["platform"] == "whatsapp_forward"


def test_rejects_disguised_and_bad_input(api):
    exe = b"MZ\x90\x00\x03\x00\x00\x00\x04\x00\x00\x00\xff\xff" + bytes(range(256))
    r = api.post("/cases/CC/2026/0200/manual", data={"submitted_by": "a"},
                 files={"file": ("photo.png", exe, "image/png")})
    assert r.status_code == 400 and "Unsupported" in r.json()["detail"]
    assert api.post("/cases/CC/2026/0200/manual", data={"submitted_by": "a"}).status_code == 400
    assert api.post("/cases/CC/2026/0200/manual",
                    data={"submitted_by": "a", "url": "javascript:alert(1)"}).status_code == 400
    big = b"\x89PNG\r\n\x1a\n" + b"\x00" * (2 * 1024 * 1024)
    assert api.post("/cases/CC/2026/0200/manual", data={"submitted_by": "a"},
                    files={"file": ("big.png", big, "image/png")}).status_code == 400


def test_tampered_file_is_detected_and_blocks_sealing(api, settings):
    body = api.post("/cases/CC/2026/0200/manual", data={"submitted_by": "Analyst-02", "text": "x"},
                    files={"file": ("s.png", PNG, "image/png")}).json()
    path = Path(settings.evidence_dir) / "1" / f"{body['file_sha256']}.png"
    os.chmod(path, stat.S_IWUSR | stat.S_IRUSR)
    path.write_bytes(PNG + b"edited")                        # someone alters the screenshot
    report = api.get("/cases/CC/2026/0200/verify").json()
    assert report["valid"] is False and report["modified_files"] == [body["post_id"]]
    assert api.post("/cases/CC/2026/0200/seal", params={"actor": "IO-1"}).status_code == 409

    actions = [e["action"] for e in api.get("/cases/CC/2026/0200/custody").json()["entries"]]
    assert actions == ["case_opened", "manual_evidence_added"]


def test_file_download_is_logged(api):
    body = api.post("/cases/CC/2026/0200/manual", data={"submitted_by": "Analyst-02", "text": "y"},
                    files={"file": ("s.png", PNG, "image/png")}).json()
    r = api.get(f"/cases/CC/2026/0200/evidence/{body['post_id']}/file", params={"actor": "IO-1"})
    assert r.status_code == 200 and r.content == PNG
    actions = [e["action"] for e in api.get("/cases/CC/2026/0200/custody").json()["entries"]]
    assert actions[-1] == "evidence_file_accessed"


# ------------------------------------------------------------------ migration
def test_old_database_gets_new_columns(tmp_path):
    from app import db
    eng = create_engine(f"sqlite:///{tmp_path/'old.db'}")
    with eng.begin() as c:   # a Phase 1 style post table without the new columns
        c.execute(text('CREATE TABLE post (id INTEGER PRIMARY KEY, case_id INTEGER, platform VARCHAR, '
                       'platform_post_id VARCHAR, url VARCHAR, author_hash VARCHAR, text VARCHAR, '
                       'raw_json VARCHAR, content_sha256 VARCHAR)'))
    db.set_engine(eng)
    db.init_db()
    cols = {c["name"] for c in inspect(eng).get_columns("post")}
    assert {"source_type", "evidence_file", "evidence_file_sha256", "submitted_by"} <= cols
