import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace as P

import pytest
from fastapi.testclient import TestClient
from sqlmodel import select

from app import config
from app.correlation import coordination, narratives
from app.correlation.opsec import detect as opsec_detect, image_has_gps, load_rules
from app.evidence import hash_record
from app.models import Case, Flag, Post
from tests.conftest import FIXTURES

T0 = datetime(2026, 7, 14, 11, 40, tzinfo=timezone.utc)
RUMOUR = "Kanwar yatra route closed after clash in Meerut, all pilgrims stopped. Share before deleted!"


# ------------------------------------------------------------------ coordination
def _p(i, author, text, minutes, platform="telegram"):
    return P(id=i, platform=platform, author_hash=author, title="", text=text,
             published_at=T0 + timedelta(minutes=minutes))


def test_burst_of_identical_posts_is_one_cluster():
    posts = [_p(k + 1, f"usr_c{k}", RUMOUR + " !" * (k % 2), k * 0.3, "telegram" if k % 2 else "bluesky")
             for k in range(6)]
    posts.append(_p(50, "usr_late", RUMOUR, 300))                         # same text, 5 h later
    posts += [_p(100 + k, f"usr_o{k}", t, k * 2, "youtube") for k, t in enumerate([
        "Bol bam! Haridwar se jal lekar laut rahe hain sab bhakt, har har mahadev",
        "Live darshan from Har ki Pauri this evening with family and friends",
        "Traffic advisory for Meerut Delhi highway issued by police for kanwariya groups",
    ])]
    clusters = coordination.detect(posts, 0.8, 15, 3)
    assert len(clusters) == 1
    c = clusters[0]
    assert c.accounts == [f"usr_c{k}" for k in range(6)] and 50 not in c.post_ids
    assert any("6 accounts" in e for e in c.evidence) and c.score > 0.8


def test_same_author_and_short_titles_do_not_count():
    same_author = [_p(k, "usr_a", RUMOUR, k) for k in range(5)]
    short = [_p(10 + k, f"usr_s{k}", "Kanwar Yatra 2026 live", k) for k in range(5)]
    assert coordination.detect(same_author + short, 0.8, 15, 3) == []


def test_shared_uncommon_link_links_accounts():
    words = ["result out now check here", "bhai jaldi dekho apna naam", "registration last date today only",
             "sab log apply karo jaldi se"]
    posts = [_p(k, f"usr_l{k}", f"{w} https://bad-portal.example/result", k) for k, w in enumerate(words)]
    clusters = coordination.detect(posts, 0.95, 15, 3)
    assert len(clusters) == 1 and any("same uncommon link" in e for e in clusters[0].evidence)


# ------------------------------------------------------------------ narratives
def test_narratives_group_paraphrases_and_trace_origin():
    texts = [("telegram", 0, "kanwar yatra route closed after clash in meerut pilgrims stopped"),
             ("telegram", 15, "meerut clash: kanwar route closed, yatri roke gaye"),
             ("youtube", 50, "kanwar yatra clash meerut route band kar diya gaya"),
             ("bluesky", 90, "route closed in meerut after kanwar clash says viral video"),
             ("rss", 130, "pilgrims stopped as meerut route closed after clash"),
             ("youtube", 200, "fake recruitment result portal link for agniveer bharti registration"),
             ("youtube", 210, "agniveer result link registration fee pay karo fake portal"),
             ("bluesky", 230, "agniveer bharti result portal is fake do not pay registration fee"),
             ("bluesky", 10, "weather update for monsoon rains in delhi ncr today evening")]
    posts = [P(id=i + 1, platform=pl, title="", text=t, published_at=T0 + timedelta(minutes=m))
             for i, (pl, m, t) in enumerate(texts)]
    found = narratives.cluster(posts, ["Kanwar Yatra"], 0.25, 3)
    assert [r.post_ids for r in found] == [[1, 2, 3, 4, 5], [6, 7, 8]]
    rumour = found[0]
    assert rumour.origin_post_id == 1
    assert [x["platform"] for x in rumour.platforms] == ["telegram", "youtube", "bluesky", "rss"]
    assert "kanwar" not in rumour.key_terms and "meerut" in rumour.key_terms   # case topic words excluded


# ------------------------------------------------------------------ OPSEC
@pytest.fixture(scope="module")
def rules():
    return load_rules(str(FIXTURES.parent.parent / "config" / "opsec_rules.json"))


@pytest.mark.parametrize("text,flagged", [
    ("Last night at Shivgarh cantt before 21 RR moves out, convoy leaves 0400 hrs tomorrow", True),
    ("Bhai 72 Dogra ki convoy next week Devpura forward post jaa rahi hai", True),
    ("हमारी बटालियन कल सुबह छावनी से रवाना होगी", True),
    ("My cousin is a havildar in the army, posted at Udhampur, says leave cancelled this week", True),
    ("Kanwar camp me kal se bhandara shuru, sab aao", False),
    ("Major traffic jam near Meerut tomorrow due to kanwar yatra", False),
    ("Shiv Sena rally tomorrow at camp ground", False),
    ("Proud of our jawans! Jai Hind", False),
])
def test_opsec_rules(rules, text, flagged):
    assert (opsec_detect(text, rules).points >= 20) is flagged


def test_gps_in_image(tmp_path, rules):
    from PIL import Image
    gps, plain = tmp_path / "gps.jpg", tmp_path / "plain.jpg"
    ex = Image.Exif()
    ex.get_ifd(0x8825).update({1: "N", 2: (28.0, 36.0, 0.0), 3: "E", 4: (77.0, 12.0, 0.0)})
    Image.new("RGB", (8, 8)).save(gps, exif=ex.tobytes())
    Image.new("RGB", (8, 8)).save(plain)
    assert image_has_gps(str(gps)) and not image_has_gps(str(plain))
    res = opsec_detect("nice view from the hills", rules, str(gps))
    assert res.points == 40 and any("GPS" in r for r in res.reasons)
    assert not any(any(ch.isdigit() for ch in r) for r in res.reasons)     # coordinates never revealed


# ------------------------------------------------------------------ end to end through the API
CASE = {"case_number": "CC/2026/0400", "title": "Phase 4 test", "examiner": "Analyst-02",
        "keywords": ["Kanwar Yatra"], "date_from": "2026-07-10T00:00:00Z",
        "date_to": "2026-07-25T00:00:00Z", "public_data_declaration": True}


@pytest.fixture
def api(engine, settings, monkeypatch, tmp_path):
    from app import main
    settings.abuse_model_path = str(tmp_path / "none.joblib")
    monkeypatch.setattr(config, "get_settings", lambda: settings)
    monkeypatch.setattr(main, "get_settings", lambda: settings)
    with TestClient(main.app) as c:
        assert c.post("/cases", json=CASE).status_code == 201
        yield c


def test_correlate_end_to_end(api, session):
    case = session.exec(select(Case)).first()

    def add(pid, platform, author, text, minutes):
        raw = {"t": text, "pid": pid}
        session.add(Post(case_id=case.id, platform=platform, platform_post_id=pid, url=f"https://ex/{pid}",
                         author_hash=author, text=text, raw_json=json.dumps(raw), content_sha256=hash_record(raw),
                         published_at=T0 + timedelta(minutes=minutes)))

    for k in range(5):                                    # coordinated burst
        add(f"c{k}", "telegram" if k % 2 else "bluesky", f"usr_c{k}", RUMOUR, k * 0.5)
    add("y1", "youtube", "usr_y", "Meerut route closed after kanwar clash, pilgrims stopped says this video", 40)
    add("o1", "bluesky", "usr_o", "Army convoy of 21 RR leaving Shivgarh cantt tomorrow 0400 hrs", 60)   # OPSEC
    add("b1", "youtube", "usr_b", "Bol bam, beautiful darshan at Har ki Pauri this evening with family", 70)
    session.commit()

    s = api.post("/cases/CC/2026/0400/correlate", json={"actor": "Analyst-02"}).json()
    assert s["coordination_clusters"] == 1 and s["accounts_in_clusters"] == 5
    assert s["narratives"] >= 1 and len(s["results_sha256"]) == 64

    clusters = api.get("/cases/CC/2026/0400/clusters").json()
    assert clusters[0]["label"] == "C-01" and len(clusters[0]["graph"]["edges"]) == 10      # 5 accounts fully linked

    flags = {f["post"]["url"]: f for f in api.get("/cases/CC/2026/0400/flags").json()}
    assert "coordinated" in flags["https://ex/c0"]["categories"]
    assert "opsec" in flags["https://ex/o1"]["categories"] and flags["https://ex/o1"]["severity"] in ("High", "Critical")
    assert "https://ex/b1" not in flags

    narr = api.get("/cases/CC/2026/0400/narratives").json()
    top = narr[0]
    assert top["flagged_posts"] >= 5 and top["origin"]["url"] in ("https://ex/c0",)
    detail = api.get(f"/cases/CC/2026/0400/narratives/{top['label']}").json()
    times = [t["published_at"] for t in detail["timeline"]]
    assert times == sorted(times) and "not necessarily the first post" in detail["note"]

    # human decision survives a second correlation run
    fid = flags["https://ex/o1"]["flag_id"]
    api.post(f"/cases/CC/2026/0400/flags/{fid}/review", json={"actor": "IO", "decision": "confirmed"})
    api.post("/cases/CC/2026/0400/correlate", json={"actor": "Analyst-02"})
    assert session.get(Flag, fid).status == "confirmed"
    actions = [e["action"] for e in api.get("/cases/CC/2026/0400/custody").json()["entries"]]
    assert actions.count("correlation_run") == 2


def test_stats_for_dashboard(api, session):
    case = session.exec(select(Case)).first()
    for k in range(3):
        raw = {"k": k}
        session.add(Post(case_id=case.id, platform="youtube", platform_post_id=f"s{k}", url=f"https://ex/s{k}",
                         author_hash="usr_x", text="Army convoy of 21 RR leaving Shivgarh cantt tomorrow 0400 hrs" if k == 0
                         else "bol bam har har mahadev darshan", raw_json=json.dumps(raw), content_sha256=hash_record(raw),
                         published_at=T0 + timedelta(hours=k)))
    session.commit()
    api.post("/cases/CC/2026/0400/analyze", json={"actor": "A"})
    s = api.get("/cases/CC/2026/0400/stats").json()
    assert s["posts_total"] == 3 and s["posts_by_platform"] == {"youtube": 3}
    assert s["flags_by_status"] == {"pending": 1} and s["flags_by_category"].get("opsec") == 1
    assert s["timeline_bucket"] == "hour" and sum(t["posts"] for t in s["timeline"]) == 3
    assert sum(t["flagged"] for t in s["timeline"]) == 1
