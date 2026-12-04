from app import custody
from app.evidence import hash_record
from app.models import Case, CustodyEntry
from app.privacy import matches, pseudonymise
from app.query_expansion import expand
from tests.conftest import SINCE, UNTIL


def test_pseudonym_is_stable_and_keyed():
    a = pseudonymise("youtube", "UC_abc", key="k1")
    assert a == pseudonymise("youtube", "uc_ABC ", key="k1")      # normalised
    assert a != pseudonymise("youtube", "UC_abc", key="k2")       # depends on secret
    assert a != pseudonymise("bluesky", "UC_abc", key="k1")       # depends on platform
    assert a.startswith("usr_") and len(a) == 16
    assert matches("youtube", "UC_abc", a, key="k1")


def test_evidence_hash_ignores_key_order_but_detects_changes():
    assert hash_record({"a": 1, "b": "x"}) == hash_record({"b": "x", "a": 1})
    assert hash_record({"a": 1}) != hash_record({"a": 2})


def test_query_expansion_adds_variants_hindi_and_hashtags():
    terms = expand(["Kanwar Yatra"])
    assert terms[0] == "kanwar yatra"
    assert "kanwad yatra" in terms and "कांवड़ यात्रा" in terms
    assert "#kanwaryatra" in terms
    assert len(terms) == len(set(terms))


def _case(session):
    c = Case(case_number="T/1", title="t", examiner="a", keywords="kanwar yatra", date_from=SINCE, date_to=UNTIL)
    session.add(c); session.commit(); session.refresh(c)
    return c


def test_custody_chain_detects_tampering(session):
    c = _case(session)
    for i in range(3):
        custody.log(session, c.id, "Analyst-01", f"step_{i}", {"i": i})
    assert custody.verify_chain(session, c.id) == {"valid": True, "entries": 3,
                                                   "head_hash": custody.entries(session, c.id)[-1].entry_hash}
    e2 = session.get(CustodyEntry, 2)
    e2.details_json = '{"i":99}'                 # someone edits history
    session.add(e2); session.commit()
    result = custody.verify_chain(session, c.id)
    assert result["valid"] is False and result["broken_at_seq"] == 2
