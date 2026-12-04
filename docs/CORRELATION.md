# Phase 4: correlation (coordination, narratives, OPSEC)

Run it after collecting (and optionally manual intake):

```powershell
python -m scripts.correlate_case --case CC/2026/0005
```
or `POST /cases/{case}/correlate` with `{"actor": "Analyst-02"}`, then
`GET /cases/{case}/clusters`, `GET /cases/{case}/narratives`, `GET /cases/{case}/narratives/N-01`.

Each run replaces the previous clusters and narratives, re-scores every post
(human review decisions are never changed) and writes a `correlation_run`
custody entry containing the settings used and a SHA-256 of the results.

## 1. Coordinated behaviour

| Step | Method |
|---|---|
| Candidate pairs | Posts by **different accounts** within **15 minutes** (`DRISHTI_COORDINATION_WINDOW_MINUTES`) |
| Text link | TF-IDF character 3–5-grams, cosine similarity ≥ **0.80** (`DRISHTI_COORDINATION_SIMILARITY`); posts under 6 words are skipped for this check |
| Link link | Same uncommon URL (big platforms excluded) |
| Grouping | Account graph (NetworkX); connected groups of ≥ **3** accounts (`DRISHTI_COORDINATION_MIN_ACCOUNTS`) |
| Score 0–1 | 0.35 × mean similarity + 0.25 × time tightness + 0.2 × graph density + 0.2 × size |
| Excluded | News feeds (GDELT/RSS syndicate identical text by design), fact-check reference posts |

Effect on risk score: +15 to +30 points, reason "Part of coordinated cluster C-01 …".

**Limitation:** a cluster is a lead, not proof of a bot network or intent. Real people also copy viral
messages. The evidence list (accounts, platforms, time span, similarity, density) is what the analyst judges.

## 2. Narratives and origin

| Step | Method |
|---|---|
| Representation | TF-IDF words (1–2-grams, Hindi-aware tokens, case keywords removed) + character 3–5-grams → SVD (100 dims) |
| Clustering | Agglomerative, average linkage, cosine; similarity ≥ **0.25** (`DRISHTI_NARRATIVE_SIMILARITY`), ≥ 3 posts |
| Label | Top key terms + the post closest to the cluster centre |
| Origin | Earliest **collected** post in the cluster |
| Spread | Platforms in order of first appearance, with counts |

**Limitation:** "origin" means earliest in DRISHTI's collection, not necessarily the first post on the internet.
Narratives use at most the newest 3000 posts per run (memory limit on a laptop).

## 3. OPSEC rules (`config/opsec_rules.json`)

* A post is considered **only if it has a military anchor**: words like army, jawan, regiment, छावनी, or a formation pattern like "21 RR". This keeps Kanwar camps, Shiv Sena rallies and "major traffic jam" out.
* Categories: unit, rank, location, movement, time (English, Hinglish, Hindi; regular expressions for "0400 hrs", "18th", "21 RR").
* Points: 3+ categories = 65, 2 with unit/rank = 45, 2 others = 30.
* Images (manual intake): GPS EXIF present = +40 (+20 with a text signal). Coordinates are never shown.

### Evaluation

```powershell
python -m scripts.opsec_eval
```
Builds `data/opsec_synthetic.csv` (240 invented posts: clear leaks, hard negatives that share words with leaks,
and hard positives with no military word) and reports precision/recall. Typical output:

| Kind | Flagged |
|---|---|
| Clear leaks (positive) | 100/100 |
| Hard negatives (Kanwar camp, Shiv Sena, "major", army fan posts) | 0/120 |
| Hard positives without any military word | 0/20 (known limitation) |

Synthetic results are a **sanity check**, not real-world accuracy; say so in the report. Real evaluation needs
posts labelled by the organisation itself.
