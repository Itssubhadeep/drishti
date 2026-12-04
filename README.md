# DRISHTI

**An event-centric multi-platform OSINT framework for detecting misinformation, abusive content and OPSEC risks in public social media data.**

MCA cyber security project · Version 0.5.0 (Phase 5: web dashboard)

DRISHTI works like a forensic tool (FTK Imager, Autopsy): **open a case → collect and investigate → seal and report**.
Every collected item is hashed, every action goes into a tamper-evident chain-of-custody log,
and account identities are pseudonymised at ingestion.

---

## What works in this version

| Feature | Status |
|---|---|
| Case management (case number, officer, examiner, scope, date range, public-data declaration) | ✅ |
| Query expansion (spelling variants, Hindi script, hashtags) from `config/expansions.json` | ✅ |
| Parallel search with date filters: **YouTube, Telegram, GDELT, news RSS, Bluesky, Hacker News** | ✅ |
| News RSS as a backup when GDELT is rate-limited (safe XML parsing with defusedxml) | ✅ Phase 2 |
| Telegram public-channel watch list, read-only | ✅ Phase 2 |
| **Manual evidence intake**: Instagram/Facebook/X links, WhatsApp forwards, screenshots, PDFs, exported chats | ✅ Phase 2 |
| Evidence files: type checked by magic bytes, stored by SHA-256 name, read-only, access logged | ✅ Phase 2 |
| Integrity verification of every record, file and the custody chain (`/verify`); sealing refused if anything changed | ✅ Phase 2 |
| One failing source never stops the others | ✅ |
| Privacy: author IDs replaced with keyed HMAC-SHA256 pseudonyms | ✅ |
| Evidence: original API record kept + SHA-256 of its canonical JSON | ✅ |
| De-duplication across repeated searches | ✅ |
| Hash-chained chain-of-custody log with tamper verification | ✅ |
| Case sealing with an evidence manifest hash | ✅ |
| REST API with interactive docs (`/docs`) | ✅ |
| Mastodon, DEV connectors | later |
| Detection: threat/incitement, communal hate, abuse, rumour cues, scams (English, Hinglish, Hindi), evasion-resistant normalisation | ✅ Phase 3 |
| Fact-check knowledge base (Google Fact Check API + PIB Telegram posts) and claim matching | ✅ Phase 3 |
| Explainable 0–100 risk score with reasons; analyst review queue (confirm / dismiss / escalate), all logged | ✅ Phase 3 |
| ML training + baseline-vs-ML evaluation scripts (see `docs/DATASETS_AND_TRAINING.md`) | ✅ Phase 3 |
| **Coordinated behaviour**: near-identical posts or shared links by different accounts within minutes → account graph clusters with evidence | ✅ Phase 4 |
| **Narrative tracing**: stories clustered across languages, earliest collected post, cross-platform spread path | ✅ Phase 4 |
| **OPSEC rules**: unit / rank / location / movement / time combinations (EN, Hinglish, HI) + GPS in images; synthetic evaluation set | ✅ Phase 4 |
| **Web dashboard** (React): cases, overview, review queue, narratives & coordination graphs, evidence intake, report & custody → http://127.0.0.1:8000/ui | ✅ Phase 5 |
| Demo case with synthetic data for presentations (`python -m scripts.seed_demo`) | ✅ Phase 5 |
| PDF report, evidence bundle export, role-based login | Phase 6 |

---

## Setup (Windows, Linux or macOS)

Needs **Python 3.11+**.

```bash
# 1. Create and activate a virtual environment
python -m venv .venv
# Windows:  .venv\Scripts\activate
# Linux/mac: source .venv/bin/activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Configure secrets
cp .env.example .env          # Windows: copy .env.example .env
python -c "import secrets; print(secrets.token_hex(32))"
#   -> paste the output as DRISHTI_PSEUDONYM_KEY in .env
#   -> add your YouTube API key (and optionally a Bluesky app password)

# 4. Run the tests (no internet needed; all APIs are mocked)
python -m pytest -v
```

### Get the API keys
- **YouTube:** Google Cloud Console → new project → *APIs & Services* → enable **YouTube Data API v3** → *Credentials* → *Create API key*.
- **Bluesky (optional):** create an account → *Settings → Privacy and security → App passwords*. Never use your main password.
- **Telegram (optional):** sign in at https://my.telegram.org with a *dedicated research account* → *API development tools* → create an app → copy `api_id` and `api_hash` into `.env`. Add public channel usernames to `config/telegram_channels.json`, then run once: `python -m scripts.telegram_login`.
- **GDELT, news RSS and Hacker News:** no key needed. Edit news feeds in `config/rss_feeds.json`.

---

## Run it

### Option A: command line
```bash
python -m scripts.demo_search --case CC/2026/0001 --keyword "Kanwar Yatra" \
    --from 2026-07-10 --to 2026-07-25 --examiner Analyst-02
```

### Option A2: web dashboard (recommended)
```bash
uvicorn app.main:app --reload
```
Open **http://127.0.0.1:8000** → dashboard. For a demo case: `python -m scripts.seed_demo`. Details: `docs/DASHBOARD.md`.

### Option B: REST API
```bash
uvicorn app.main:app --reload
```
Open **http://127.0.0.1:8000/docs** and try, in order:

1. `POST /cases` – open a case
   ```json
   {"case_number": "CC/2026/0001", "title": "Kanwar Yatra 2026 monitoring",
    "agency": "District Cyber Cell", "investigating_officer": "[Name]",
    "examiner": "Analyst-02", "keywords": ["Kanwar Yatra"], "region": "UP, Uttarakhand",
    "date_from": "2026-07-10T00:00:00Z", "date_to": "2026-07-25T00:00:00Z",
    "public_data_declaration": true}
   ```
2. `POST /cases/CC/2026/0001/search` with `{"actor": "Analyst-02"}`
3. `GET /cases/CC/2026/0001/posts?q=traffic&platform=youtube`
4. `POST /cases/CC/2026/0001/manual` – add an Instagram link, WhatsApp forward or screenshot
   (fields: `submitted_by`, `url`, `text`, `author`, `posted_at`, `notes`, `file`)
5. `GET /cases/CC/2026/0001/evidence/{post_id}/file?actor=IO-1` – download a stored file (logged)
6. `GET /cases/CC/2026/0001/verify` – re-hash every record, file and the custody chain
7. `GET /cases/CC/2026/0001/custody` – full chain-of-custody log
8. `POST /factchecks/import` with `{"actor": "Analyst-02", "case_number": "CC/2026/0001"}` – load fact-checks
9. `POST /cases/CC/2026/0001/analyze` with `{"actor": "Analyst-02"}` – score every new post
10. `GET /cases/CC/2026/0001/flags` – review queue, highest risk first, with reasons
11. `POST /cases/CC/2026/0001/flags/{flag_id}/review` with `{"actor": "Analyst-02", "decision": "confirmed", "note": "..."}`
12. `POST /cases/CC/2026/0001/seal?actor=IO-1` – needs every flag reviewed; verifies, then locks the case

### Option C: analyse from the command line
```bash
python -m scripts.analyze_case --case CC/2026/0001 --factchecks
python -m scripts.correlate_case --case CC/2026/0001      # Phase 4: clusters, narratives, OPSEC
python -m scripts.opsec_eval                              # OPSEC rules on a synthetic test set
```
Phase 4 API: `POST /cases/{case}/correlate`, `GET /cases/{case}/clusters`, `GET /cases/{case}/narratives`,
`GET /cases/{case}/narratives/{label}` (details in `docs/CORRELATION.md`).

---

## Project structure

```
drishti/
├── app/
│   ├── main.py             REST API (FastAPI)
│   ├── collector.py        fans one search out to all sources in parallel
│   ├── connectors/         one file per source (youtube, telegram, gdelt, rss, bluesky, hackernews)
│   ├── intake.py           manual evidence intake + integrity verification
│   ├── analysis/           normalise, lexicon, factcheck, ml, scoring, engine (Phase 3)
│   ├── correlation/        coordination, narratives, opsec, runner (Phase 4)
│   ├── query_expansion.py  keyword variants, Hindi, hashtags
│   ├── privacy.py          HMAC pseudonymisation
│   ├── evidence.py         canonical JSON + SHA-256
│   ├── custody.py          hash-chained chain-of-custody log
│   ├── models.py           Case, Post, CustodyEntry tables + API schemas
│   ├── db.py, config.py
├── config/                 expansions.json, rss_feeds.json, telegram_channels.json, lexicons.json, opsec_rules.json
├── scripts/                demo_search.py, telegram_login.py, analyze_case.py, correlate_case.py, train_classifier.py, evaluate.py, opsec_eval.py
├── frontend/               React dashboard (src/) and its built copy (dist/, served at /ui)
├── tests/                  offline tests with mocked APIs
└── docs/                   architecture, compliance, roadmap
```

## Add a new source
1. Create `app/connectors/<name>.py` with a class extending `Connector` that returns `RawItem`s.
2. Add it to `ALL_CONNECTORS` in `app/connectors/__init__.py`.
3. Add a mocked response in `tests/conftest.py` and a test.

See `docs/ARCHITECTURE.md`, `docs/COMPLIANCE.md` and `docs/ROADMAP.md`.
