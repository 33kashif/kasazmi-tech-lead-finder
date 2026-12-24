# KASAZMI TECH — AI Lead Finder & Opportunity Radar

A **zero-budget (\$0 mandatory cost)** local web application for discovering business opportunities, auditing public websites, tracking hiring/growth signals, and ranking high-value leads with **Opportunity Radar**.

> **Project Status:** Phase 1 — Foundation (React + TypeScript + Vite + Tailwind CSS frontend and Python FastAPI backend).  
> No paid API keys, subscriptions, or cloud hosting are required.

---

## Architecture Overview

- **Frontend (`frontend/`):** React + TypeScript + Vite + Tailwind CSS (runs locally on `http://localhost:5173`)
- **Backend (`backend/`):** Python + FastAPI (runs locally on `http://127.0.0.1:8000`)
- **Database (Phase 2):** SQLite initially, designed with a modular SQLAlchemy 2.0 layer so PostgreSQL / Supabase can be added later via `DATABASE_URL`
- **Intelligence (Phase 3 & 9):** Deterministic Python scoring engine first; optional local **Ollama** integration later (works 100% without AI installed)

Frontend and backend are strictly separated: browser code never holds secrets or calls external paid APIs.

---

## Quick Start (Windows PowerShell)

### 1. Start the Backend (FastAPI)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
# If PowerShell blocks activation, run instead:
# .\.venv\Scripts\python.exe -m pip install -e ".[dev]"
# .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload

python -m pip install -e ".[dev]"
Copy-Item .env.example .env
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

- Health check: `http://127.0.0.1:8000/api/v1/health`
- Interactive API docs (Swagger): `http://127.0.0.1:8000/docs`

### 2. Start the Frontend (React + Vite)

Open a second PowerShell terminal:

```powershell
cd frontend
# On Windows PowerShell with restricted script policy, use npm.cmd instead of npm
npm.cmd install
Copy-Item .env.example .env
npm.cmd run dev
```

- App URL: `http://localhost:5173`

### 3. Run Phase 1 Tests

**Backend:**
```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest
```

**Frontend (TypeScript check + production build):**
```powershell
cd frontend
npm.cmd run typecheck
npm.cmd run build
```

---

## Folder Structure

```text
Kasazmi-Tech-Lead-Finder/
├── AGENTS.md           # Project rules
├── README.md           # This guide
├── .env.example        # Combined reference config (no secrets)
├── .gitignore          # Blocks .env, SQLite DBs, venv, node_modules
├── frontend/           # React + TypeScript + Vite + Tailwind CSS
└── backend/            # Python FastAPI REST API + pytest tests
```

---

## Phased Roadmap

1. **Phase 1 (Complete):** Frontend & FastAPI backend foundation + health check
2. **Phase 2:** SQLite database (modular, PostgreSQL/Supabase-ready)
3. **Phase 3:** Opportunity Radar core using clearly labeled mock test data
4. **Phase 4:** OpenStreetMap / Overpass business discovery (cached, ODbL attributed)
5. **Phase 5:** Website auditing (SSRF-safe HTTPX, Playwright, Lighthouse, optional free PSI)
6. **Phase 6:** Public developer hiring & announcement discovery
7. **Phase 7:** Public business contact intelligence
8. **Phase 8:** Local CRM & email drafts (human approval required, no auto-send)
9. **Phase 9:** Optional local Ollama AI enhancer
10. **Phase 10:** Full QA testing & optional compliant deployment

---

## Rules & Privacy

- All mock/test data is clearly labeled (`MOCK`).
- Source URLs will be stored for all discovered business details.
- Never invent real company information or email addresses.
- Never commit `.env` files, API keys, or local `.db` files to GitHub.
- No automated unsolicited emails — human permission and approval always required.
