# Architecture

## Data flow

```
             ┌────────────── CASE (case no., officer, scope, dates, declaration) ──────────────┐
             │                                                                                   │
 keywords ─► Query expansion ─► Collector (asyncio fan-out) ─┬─► YouTube Data API v3             │
             (variants, Hindi,                               ├─► GDELT DOC 2.0 (news)            │
              hashtags)                                      ├─► Bluesky searchPosts             │
                                                             └─► Hacker News (Algolia)           │
                                                                       │                          │
                                         normalise to common schema (RawItem → Post)             │
                                         ├─ keep only items inside the case date range           │
                                         ├─ author ID → HMAC-SHA256 pseudonym                     │
                                         ├─ raw record → canonical JSON → SHA-256                 │
                                         └─ de-duplicate (case, platform, post id)               │
                                                                       │                          │
                                         SQLite / PostgreSQL  ◄────────┘                          │
                                                                       │                          │
                              Chain-of-custody log (hash-chained) ◄── every action ◄─────────────┘
                                                                       │
            Phase 3 ✅: normalise → lexicon + fact-check match + ML model → risk score with reasons
                        → Flag (pending) → analyst confirms / dismisses / escalates → custody log
            Phase 4 ✅: coordination clusters (account graph) · narratives + origin + spread · OPSEC rules + GPS
                        → feed back into the risk score ("coordinated", "opsec" categories)
            Phase 5+:  React dashboard · analyst review · PDF report · sealed evidence bundle
```

## Common schema (`Post`)

| Field | Meaning |
|---|---|
| `platform`, `platform_post_id`, `url` | where it came from |
| `author_hash` | `usr_` + 12 hex of HMAC-SHA256(key, platform:author_id) |
| `title`, `text`, `language` | content |
| `published_at`, `collected_at` | when it was posted / captured (UTC) |
| `matched_query` | which search term found it |
| `raw_json` | the untouched API record (evidence) |
| `content_sha256` | SHA-256 of `raw_json` in canonical form |
| `risk_score`, `labels` | filled by analysis modules later |

## Security design decisions

| Decision | Reason |
|---|---|
| HMAC (keyed) pseudonyms, not plain hashes | plain hashes of handles can be reversed by guessing; HMAC needs the secret key |
| Canonical JSON before hashing | the same record always produces the same hash |
| Hash-chained custody log | editing or deleting any entry breaks every later hash; `verify_chain` finds the exact entry |
| Seal = manifest hash of all evidence hashes | one value proves the whole evidence set is unchanged |
| Secrets only in `.env`, never in code or git | standard secret hygiene |
| Sealed cases reject new collection | evidence set is frozen after review |
| Connectors isolated, errors captured per source | one API failing (quota, outage) never stops a case |
| Read-only API use, honest User-Agent | passive mode; no posting, liking or following |
| Uploaded file type decided by magic bytes, not extension | a renamed .exe cannot be stored as a "screenshot" |
| Evidence files named by their SHA-256, never by the uploaded name | blocks path traversal (`../../`) and name collisions |
| Evidence files written once and set read-only | accidental edits are prevented; deliberate edits are caught by `/verify` |
| Downloading an evidence file writes a custody entry | every access to evidence is accountable |
| Sealing runs a full integrity check first | a case with altered evidence cannot be sealed |
| RSS parsed with defusedxml | blocks XML bombs and XXE from untrusted feeds |
| Redundant news sources (GDELT + RSS) | GDELT rate-limits shared Indian ISP IPs; news coverage continues via RSS |
| Text normalised before detection (leetspeak, repeated letters, spaced letters, zero-width chars) | defeats common filter-evasion tricks |
| Every flag carries plain-language reasons | analysts and courts can see why something was flagged |
| Human decision required for every flag; re-analysis never overwrites a decision | the system assists, people decide |
| Sealing blocked while flags are pending | no case closes with unreviewed alerts |
| Fact-check matching fitted on claims + posts together | shared topic words ("kanwar yatra") cannot create false matches |
| Fact-check channel posts are used as references, never flagged | PIB debunks repeat the false claim's words |
| Only self-trained model files are loaded | pickle files can execute code |
| OPSEC rules need a military anchor word or unit pattern | stops false alarms on everyday words (camp, major, post, Sena) |
| GPS presence reported, coordinates never shown | finding the leak must not repeat the leak |
| News feeds excluded from coordination | syndicated news is identical by design, not coordination |
| Clusters/narratives are recomputed and hashed into the custody log | every finding traces back to an exact run and its settings |
| "Origin" labelled as earliest *collected* post | honest about coverage limits |
