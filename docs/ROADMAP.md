# Roadmap

| Phase | Weeks | Deliverable | Done when |
|---|---|---|---|
| 0 Planning | 1 | Problem statement, synopsis, literature review, requirements (SRS) | synopsis approved |
| **1 Foundation** | 2–3 | **Case management, 4 connectors, privacy, evidence hashing, custody log, API, tests** | ✅ this version |
| **2 More sources** | 4 | **Telegram (watched public channels), news RSS (GDELT backup), manual evidence intake (Instagram/WhatsApp/screenshots), integrity verification** | ✅ v0.2.0 (Mastodon, DEV, replay simulator moved later) |
| **3 Detection** | 5–7 | **Lexicon baseline (EN/Hinglish/HI), fact-check knowledge base + matching, explainable risk score, analyst review queue, ML training/evaluation scripts** | ✅ v0.3.0 code; F1 table after training on HASOC |
| **4 Correlation** | 8–9 | **Near-duplicate + time-window coordination, link co-sharing, account-graph clusters, narrative clustering + origin + spread, OPSEC rules + EXIF GPS, synthetic OPSEC evaluation** | ✅ v0.4.0 |
| 5 Dashboard | 10–11 | React + Tailwind UI from the design: case setup, overview, alert review, narratives, report | full click-through demo |
| 6 Reporting | 11 | PDF case report, evidence bundle ZIP with hash manifest, screenshots, role-based access, audit view | sealed case exported |
| 7 Testing & report | 12 | Security testing, performance, project report, viva demo | submission |
