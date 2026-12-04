import csv
import json
import random
import subprocess
import sys
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlmodel import select

from app import config
from app.analysis import factcheck, lexicon
from app.analysis.normalize import has_short_url, normalise
from app.models import Case, FactCheckClaim, Flag, Post
from tests.conftest import SINCE, UNTIL


# ------------------------------------------------------------------ normaliser + lexicon
@pytest.mark.parametrize("raw,expected", [
    ("Inko MAAAAR DO", "inko maar do"),
    ("k@mina insaan", "kamina insaan"),
    ("h a r a m i log", "harami log"),
    ("@someone hello", "hello"),
    ("zero​width", "zerowidth"),
    ("Kanwar Yatra 2026", "kanwar yatra 2026"),
])
def test_normalise_defeats_common_evasion(raw, expected):
    assert normalise(raw) == expected


def test_lexicon_hindi_hinglish_and_word_boundaries():
    assert "threat_incitement" in lexicon.detect("inko maaaar do")
    assert "threat_incitement" in lexicon.detect("इनको मार दो")
    assert "rumour_cue" in lexicon.detect("जल्दी शेयर करें, मीडिया नहीं दिखाएगा")
    assert lexicon.detect("ABC news report on yatra route") == {}       # 'bc' must not match inside 'abc'
    assert lexicon.detect("Bol Bam! Har Har Mahadev, kanwar yatra 2026") == {}


def test_short_url_detection():
    assert has_short_url("Result here bit.ly/abc") and not has_short_url("see https://www.thehindu.com/x")


# ------------------------------------------------------------------ fact-check
def test_rating_words():
    assert factcheck.rating_is_false("Mostly False") and factcheck.rating_is_false("यह दावा फर्जी है")
    assert not factcheck.rating_is_false("True")


def test_matcher_finds_paraphrase_not_unrelated():
    claims = [FactCheckClaim(id=1, source="m", claim_text="Kanwar Yatra route closed after clash in Meerut, all pilgrims stopped",
                             rating="False", publisher="PIB", review_url="https://x/1")]
    m = factcheck.ClaimMatcher(claims)
    hit, miss, topic = m.best(["BREAKING: kanwar yatra route closed after clash in meerut, pilgrims stopped!!",
                               "Beautiful bhajan for Mahadev devotees",
                               "Kanwar Yatra 2026 live darshan, bol bam"])
    assert hit.similarity >= 0.40
    assert miss.similarity < 0.28 and topic.similarity < 0.28     # same topic alone is not a match


# ------------------------------------------------------------------ engine + API
CASE = {"case_number": "CC/2026/0300", "title": "Phase 3 test", "examiner": "Analyst-02",
        "keywords": ["Kanwar Yatra"], "date_from": "2026-07-10T00:00:00Z",
        "date_to": "2026-07-25T00:00:00Z", "public_data_declaration": True}


def _add(session, case_id, platform, pid, text, url=None):
    p = Post(case_id=case_id, platform=platform, platform_post_id=pid, url=url or f"https://ex/{pid}",
             author_hash="usr_x", text=text, raw_json=json.dumps({"t": text}), content_sha256="0" * 64,
             published_at=datetime(2026, 7, 15, tzinfo=timezone.utc))
    session.add(p)
    session.commit()
    return p


@pytest.fixture
def api(engine, settings, monkeypatch, tmp_path):
    from app import main
    settings.abuse_model_path = str(tmp_path / "none.joblib")
    monkeypatch.setattr(config, "get_settings", lambda: settings)
    monkeypatch.setattr(main, "get_settings", lambda: settings)
    with TestClient(main.app) as c:
        assert c.post("/cases", json=CASE).status_code == 201
        yield c


def test_analysis_flags_review_and_seal(api, session):
    from app.evidence import hash_record
    case = session.exec(select(Case)).first()

    def add(platform, pid, text):
        raw = {"t": text}
        p = Post(case_id=case.id, platform=platform, platform_post_id=pid, url=f"https://ex/{pid}",
                 author_hash="usr_x", text=text, raw_json=json.dumps(raw), content_sha256=hash_record(raw),
                 published_at=datetime(2026, 7, 15, tzinfo=timezone.utc))
        session.add(p); session.commit()

    add("telegram", "PIB_FactCheck/101",
        "#PIBFactCheck: Claim that Kanwar Yatra route is closed after clash in Meerut is #Fake")    # reference
    add("youtube", "v1", "Bol Bam! Har Har Mahadev kanwar yatra 2026 live darshan")                 # benign
    add("telegram", "localnews/5", "Kanwar yatra route closed after clash in Meerut!! sabko bhejo") # misinformation
    add("bluesky", "b1", "In gaddaro ko maar do, sabak sikhao")                                     # threat + hate
    add("youtube", "v2", "Kanwar yatra free recharge registration link bit.ly/abc")                 # scam

    s = api.post("/cases/CC/2026/0300/analyze", json={"actor": "Analyst-02"}).json()
    assert s["posts_analysed"] == 4                   # fact-check channel post is a reference, not a suspect
    assert s["factcheck_claims_added_from_posts"] == 1
    assert s["flagged"] == 3

    queue = api.get("/cases/CC/2026/0300/flags").json()
    scores = [q["risk_score"] for q in queue]
    assert scores == sorted(scores, reverse=True)                # highest risk first
    by_url = {q["post"]["url"]: q for q in queue}
    assert by_url["https://ex/b1"]["severity"] == "Critical"
    assert {"threat_incitement", "communal_hate"} <= set(by_url["https://ex/b1"]["categories"])
    misinfo = by_url["https://ex/localnews/5"]
    assert "misinformation" in misinfo["categories"] and misinfo["factcheck"]["publisher"] == "PIB_FactCheck"
    assert any("shortened link" in r for r in by_url["https://ex/v2"]["reasons"])
    assert "https://ex/v1" not in by_url

    # sealing is blocked while flags are pending
    assert api.post("/cases/CC/2026/0300/seal", params={"actor": "IO"}).status_code == 409

    fid = by_url["https://ex/b1"]["flag_id"]
    assert api.post(f"/cases/CC/2026/0300/flags/{fid}/review",
                    json={"actor": "Analyst-02", "decision": "maybe"}).status_code == 400
    r = api.post(f"/cases/CC/2026/0300/flags/{fid}/review",
                 json={"actor": "Analyst-02", "decision": "confirmed", "note": "clear incitement"})
    assert r.status_code == 200 and r.json()["status"] == "confirmed"

    # re-analysis never overwrites a human decision
    api.post("/cases/CC/2026/0300/analyze", json={"actor": "Analyst-02", "reanalyse": True})
    assert session.get(Flag, fid).status == "confirmed"

    for q in api.get("/cases/CC/2026/0300/flags").json():
        api.post(f"/cases/CC/2026/0300/flags/{q['flag_id']}/review", json={"actor": "IO", "decision": "dismissed"})
    assert api.post("/cases/CC/2026/0300/seal", params={"actor": "IO"}).status_code == 200

    actions = [e["action"] for e in api.get("/cases/CC/2026/0300/custody").json()["entries"]]
    assert actions.count("flag_reviewed") == 3 and actions[-1] == "case_sealed"
    assert api.get("/cases/CC/2026/0300/custody").json()["verification"]["valid"] is True


def test_google_factcheck_import(api, settings, monkeypatch):
    import httpx

    def handler(req):
        assert req.url.host == "factchecktools.googleapis.com"
        return httpx.Response(200, json={"claims": [{"text": "Video shows kanwar yatra violence", "claimDate": "2026-07-14T00:00:00Z",
                                                     "claimReview": [{"publisher": {"name": "BOOM"}, "url": "https://boom/x",
                                                                      "textualRating": "False", "languageCode": "en"}]}]})
    real = httpx.AsyncClient
    monkeypatch.setattr(factcheck.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler)))
    r = api.post("/factchecks/import", json={"actor": "a", "case_number": "CC/2026/0300"}).json()
    assert r["added"] == 1                      # same claim from every term/language stored once
    claims = api.get("/factchecks", params={"q": "violence"}).json()
    assert claims[0]["publisher"] == "BOOM" and claims[0]["is_false"] is True


# ------------------------------------------------------------------ ML training + evaluation scripts
def _synthetic_dataset(path, n=200):
    """Synthetic data ONLY to test that the scripts run. Never report results from it."""
    random.seed(1)
    bad = ["tum kamine ho", "inko maar do", "harami log", "gaddar sab", "जला दो इनको", "kutte jaise"]
    ok = ["bol bam yatra", "har har mahadev", "route advisory issued", "traffic update", "jal chadhaya", "darshan live"]
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["text", "label"])
        for i in range(n):
            if i % 2:
                w.writerow([f"{random.choice(bad)} {random.choice(ok)} {i}", "HOF"])
            else:
                w.writerow([f"{random.choice(ok)} {random.choice(ok)} {i}", "NOT"])


def test_train_and_evaluate_scripts_run(tmp_path):
    data, model = tmp_path / "demo.csv", tmp_path / "m.joblib"
    _synthetic_dataset(data)
    r = subprocess.run([sys.executable, "-m", "scripts.train_classifier", "--data", str(data),
                        "--positive", "HOF", "--out", str(model)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert model.exists() and (tmp_path / "m_metrics.json").exists()

    from app.analysis import ml
    probs = ml.predict_proba(str(model), ["inko maar do kamine", "har har mahadev darshan"])
    assert probs[0] > 0.5 > probs[1]

    r = subprocess.run([sys.executable, "-m", "scripts.evaluate", "--data", str(data), "--positive", "HOF",
                        "--model", str(model)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert "| Lexicon baseline |" in r.stdout and "| ML (tfidf-lr) |" in r.stdout
