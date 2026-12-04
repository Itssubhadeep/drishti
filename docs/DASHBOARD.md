# Dashboard (Phase 5)

A React single-page app in `frontend/`. The backend serves the built copy (`frontend/dist`) at
**http://127.0.0.1:8000/ui/**, so you only need Python to use it.

## Use it

```powershell
.venv\Scripts\activate
uvicorn app.main:app --reload
```
Open http://127.0.0.1:8000 (it redirects to the dashboard).

### Demo data for presentations (no internet needed)
```powershell
python -m scripts.seed_demo
```
Creates case **DEMO/2026/0001** with invented posts: a coordinated rumour burst, a fake-portal scam sharing one link,
an OPSEC leak with a fictitious unit, a screenshot with GPS data, devotional posts and a DEMO fact-check.
Use a separate database if you do not want demo data next to real cases:
```powershell
$env:DRISHTI_DATABASE_URL="sqlite:///./demo.db"; python -m scripts.seed_demo; uvicorn app.main:app
```

## Screens

| Screen | What the analyst does |
|---|---|
| **Cases** | Open a case (case details, investigator, scope, public-data declaration) or reopen one |
| **Overview** | Collect now / Analyse / Correlate; key figures; activity chart; posts by source; top flags; top narratives |
| **Review queue** | Filter by status, severity, category; read the post, reasons and fact-check match; confirm, escalate or dismiss with a note |
| **Narratives & coordination** | Narrative list, spread path, per-platform timeline with the earliest collected post; cluster graphs with evidence |
| **Evidence & intake** | Search all collected posts with their SHA-256; add Instagram links, WhatsApp forwards and screenshots |
| **Report & custody** | Case summary, integrity check, sealing with manifest hash, full hash-chained custody log |

The examiner name (left sidebar) is sent with every action and recorded in the custody log.
It is not a login; role-based login is Phase 6.

## Change the frontend (optional, needs Node.js 20+)

```powershell
cd frontend
npm install
npm run dev        # http://localhost:5173/ui/ with live reload; API calls go to port 8000
npm run build      # writes frontend/dist, which the backend serves
```

| File | Purpose |
|---|---|
| `src/api.js` | All calls to the backend |
| `src/components/Layout.jsx` | Sidebar, navigation, case header |
| `src/components/ui.jsx` | Pills, KPI cards, buttons with loading state, notifications |
| `src/components/charts.jsx` | Hand-written SVG: activity chart, cluster graph, narrative spread timeline |
| `src/pages/*.jsx` | One file per screen |
| `src/styles.css` | Dark SOC theme (colours from the DRISHTI design) |

Design choices: no chart library (each SVG chart is ~40 lines and easy to explain); hash routing so the
backend can serve the app from one folder; every action shows the backend's own error message.
