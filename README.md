# Periscope — Revenue at Risk

A home-health revenue-assurance tool that monitors open Medicare PDGM care periods and surfaces dollars at risk before billing. Built for billing coordinators and revenue-ops teams.

## What it is

Medicare home health reimbursement under PDGM (Patient-Driven Groupings Model) is paid in 30-day periods across 432 case-mix groups. A period paid below its LUPA (Low Utilization Payment Adjustment) threshold gets reimbursed at a flat per-visit rate instead of the full case-mix amount — the national LUPA dollar exposure is ~$877M/yr (CMS CY2023).

Periscope monitors open periods for four flag types:
- **LUPA risk** — projected visit count below the threshold for the case-mix group (2–6 visits, engine-computed)
- **NOA risk** — Notice of Admission not filed within the 5-day regulatory window
- **Face-to-face missing** — required physician attestation absent
- **Plan-of-care missing** — unsigned plan of care

## The deterministic engine vs. Claude split

Every dollar amount, threshold, and risk decision is produced by the Python engine (`src/risk_engine.py`) from CMS-calibrated data. Claude does exactly two things:

1. **Parses unstructured referral fax text** into structured fields (patient name, primary DX, disciplines, payer, etc.)
2. **Drafts corrective-action outreach language** for a flagged period, using the engine-computed facts as ground truth

Claude never computes or returns a dollar amount, LUPA threshold, or risk decision.

## Data philosophy

- Real per-patient data is PHI — Periscope does not fetch or store it
- Two-layer model: (1) real CMS public data from data.cms.gov as the calibration backbone; (2) a calibrated simulator whose distributions match real CMS numbers
- Nothing is random — every payment, threshold, and visit pattern is anchored to real CMS figures

## Running locally

```bash
# Backend
cp .env.example .env           # add ANTHROPIC_API_KEY
pip install -r requirements.txt
python -m src.main             # seeds DB from CMS snapshot
uvicorn src.api.app:app --reload

# Frontend (separate terminal)
cd frontend
cp .env.example .env           # VITE_API_BASE_URL=http://localhost:8000
npm install
npm run dev
```

Open http://localhost:5173.

## Running tests

```bash
pytest tests/ -v
```

22 tests covering LUPA/NOA rules, API endpoints, async draft parallelization, Claude fence-stripping, and CMS formula accuracy.

## Project layout

- `src/cms_client.py` — CMS dataset discovery and provider snapshot pull
- `src/models.py` — SQLAlchemy ORM models
- `src/simulator.py` — calibrated open period generator (distributions match CMS CY2023)
- `src/risk_engine.py` — deterministic risk scoring (no Claude)
- `src/main.py` — CLI orchestration
- `src/api/app.py` — FastAPI routes
- `src/api/claude_worker.py` — Anthropic SDK wrapper (parse referral + draft action only)
- `frontend/src/` — React + Vite + Tailwind UI

## Deployment

### Backend — Railway

1. Connect the repo to a Railway project.
2. Add a Postgres plugin (Railway injects `DATABASE_URL`).
3. Set env vars in Railway:
   - `DB_URL` — paste the Railway Postgres connection string
   - `ANTHROPIC_API_KEY` — your key
   - `FRONTEND_ORIGIN` — https://your-app.vercel.app (for CORS)
4. Railway uses `Procfile`: `uvicorn src.api.app:app --host 0.0.0.0 --port $PORT`
5. Seed the DB once via Railway shell: `python -m src.main`

### Frontend — Vercel

1. Set the Vercel project root to `frontend/` (or configure Build Root in Vercel settings).
2. Set env var: `VITE_API_BASE_URL` = https://your-railway-app.railway.app
3. `vercel.json` configures the SPA rewrite.
4. Build command: `npm run build` — output directory: `dist/`

## Known next steps

- Connect to a real EMR/scheduling system for live period data (replaces the simulator)
- Refine `est_lupa_payment` from CY2026 PDGM per-visit rates
- Beneficiary-level LUPA tracking (MedPAC notes ~18% beneficiary-level rate vs 6.9% period-level)
- Auth layer before any production deployment
