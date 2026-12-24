# KASAZMI TECH — AI Lead Finder & Opportunity Radar (v1.0)

A **zero-budget (\$0 mandatory cost)** local-first web application for discovering publicly listed businesses, auditing websites safely, tracking public hiring/growth opportunities, collecting public business contacts with provenance, managing a 10-stage CRM with smart email drafting, and optionally running **local Ollama AI**.

> **Status:** **v1.0 Final (`v1.0-final`) — All 10 Phases Complete.** Local single-user Windows tool. Zero paid APIs, zero subscriptions, and zero automatic unsolicited emails.

---

## Complete Feature Suite (Phases 1–10)

1. **Foundation (Phase 1):** Separate React + TypeScript + Vite + Tailwind CSS frontend (`frontend/`) and Python FastAPI backend (`backend/`) with live health & roadmap endpoints.
2. **Modular Database (Phase 2):** SQLite with SQLAlchemy 2.0 (pure-Python Windows-safe build), foreign keys, WAL mode, and Alembic migrations — ready to swap to PostgreSQL / Supabase via `DATABASE_URL`.
3. **Opportunity Radar — Core Engine (Phase 3):** Transparent `0–100` deterministic scoring (`base_points × confidence × freshness_factor`, capped by category), `Hot`/`Warm`/`Watch` tiers, conservative duplicate detection, and 18 clearly labeled fictional `MOCK` companies (`.example` domains).
4. **Live Business Discovery (Phase 4):** Free OpenStreetMap / Overpass API integration (Dubai/UAE presets + 6 industries), SQLite 7-day caching, rate limiting, interactive Leaflet map, ODbL attribution (`© OpenStreetMap contributors`), and strict `REAL`/`MOCK` separation.
5. **Automatic Website Auditing (Phase 5):** SSRF-safe HTTPX + BeautifulSoup4 + TLS checker + optional Playwright/Lighthouse CLI (missing Lighthouse stays `N/A`, never `0`). Generates corporate PDF reports under `backend/data/audit_reports/` and syncs verified issues to Opportunity Radar.
6. **Public Hiring & Growth Discovery (Phase 6):** Free public job APIs (Remote OK, Arbeitnow, Remotive, Hacker News *Who Is Hiring*) + SSRF/`robots.txt`-checked RSS/Atom feeds classified into 7 digital-demand categories with 45-day expiry and anti-inflation rules.
7. **Public Business Contact Intelligence (Phase 7):** Business-level public contacts only (general/sales/inquiry emails, office phones, explicit WhatsApp Business, contact pages, official social links, structured addresses) with source URLs, 6 verification statuses, verification history, zero email guessing, and manual-edit lock.
8. **CRM & Smart Outreach Management (Phase 8):** Live SQLite dashboard + 4 charts, 10-stage drag-and-drop Kanban board + table, Lead Import from Radar/Discovery, follow-up task reminders, notes, communication timeline, 8 deterministic email templates, versioned drafts, `.txt`/`.eml` (`X-Unsent: 1`) export, consent verification checks, and explicit manual-send confirmation.
9. **Optional Local AI with Ollama (Phase 9):** Loopback-only async Ollama client (`127.0.0.1:11434`) with model detection/selection, company analysis, plain-language Radar explanations (score authority stays deterministic), tone-aware outreach drafts (`formal`/`friendly`/`persuasive`), DB-grounded chat assistant, response history, and full automatic fallback when Ollama is offline.
10. **Final QA, Security Hardening & Packaging (Phase 10):** E2E journey & empty-DB tests, defensive HTTP security headers, production wildcard-CORS rejection, PDF report path-traversal protection, Vite vendor chunking, `start.ps1` Windows launcher, User Guide, and Deployment Guide.

---

## Architecture & Folder Structure

```text
Kasazmi-Tech-Lead-Finder/
├── AGENTS.md                 # Project rules & guardrails
├── README.md                 # Project overview & setup (this file)
├── start.ps1                 # One-click Windows PowerShell launcher
├── .env.example              # Reference environment template (no secrets)
├── .gitignore                # Excludes .env, SQLite DBs, logs, venv, node_modules
├── docs/
│   ├── USER_GUIDE.md         # Step-by-step guide for every feature
│   └── DEPLOYMENT_GUIDE.md   # Production config, hosting caveats, Postgres guide
├── frontend/                 # React 19 + TypeScript + Vite 6 + Tailwind CSS v4 + Leaflet
│   └── src/
│       ├── components/       # ai/, audits/, contacts/, crm/, discovery/, layout/, radar/, ui/
│       ├── pages/            # OpportunityRadar, Discovery, Audits, Opportunities, Contacts, Crm, AiAssistant
│       ├── lib/api.ts        # Typed API client (zero secrets)
│       └── types/            # TypeScript contracts
└── backend/                  # Python FastAPI + SQLAlchemy 2.0 + Alembic + HTTPX + BS4 + fpdf2
    ├── app/
    │   ├── api/v1/           # health, companies, radar, discovery, audits, opportunities, contacts, crm, ai
    │   ├── core/             # config, logging, rate_limit, ssrf_guard
    │   ├── db/               # base, session, init_db, seed_mock, models/, migrations/, repositories/
    │   ├── schemas/          # Pydantic validation contracts
    │   └── services/         # radar/, connectors/, auditing/, opportunities/, contacts/, outreach/, ai/
    └── tests/                # Full unit, integration, security & E2E pytest suite
```

---

## Technology Stack (Zero-Budget)

- **Frontend:** React 19, TypeScript, Vite 6, Tailwind CSS v4, Lucide Icons, Leaflet
- **Backend:** Python 3.11+ (tested on 3.15.2), FastAPI, Uvicorn, Pydantic v2, SQLAlchemy 2.0, Alembic, HTTPX, BeautifulSoup4, fpdf2
- **Database:** SQLite locally (WAL + foreign keys ON); upgrade-ready for PostgreSQL / Supabase
- **Optional Local AI:** Ollama (`http://127.0.0.1:11434`, zero API keys)
- **Testing:** `pytest` (isolated temporary SQLite DBs + mocked external HTTP), TypeScript `tsc --noEmit`, Vite production build

---

## Installation & Quick Start (Windows PowerShell)

### One-Time Setup
**1. Backend:**
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
# Note: If Windows Smart App Control blocks SQLAlchemy's unsigned Cython binary (_result_cy),
# install SQLAlchemy in official pure-Python mode:
# $env:DISABLE_SQLALCHEMY_CEXT="1"; .\.venv\Scripts\python.exe -m pip install --force-reinstall --no-cache-dir --no-binary sqlalchemy "sqlalchemy>=2.0.35,<2.2"
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -m app.db.init_db
```

**2. Frontend:**
```powershell
cd frontend
npm.cmd install
Copy-Item .env.example .env
```

### Start the App (Easy Way)
From the repository root in PowerShell:
```powershell
.\start.ps1
```
*(Or manually run `.\backend\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --reload` and `npm.cmd --prefix frontend run dev -- --host 127.0.0.1 --port 5173` in two terminals.)*

- **Frontend App:** `http://127.0.0.1:5173/`
- **Interactive API Docs (Swagger):** `http://127.0.0.1:8000/docs`
- **Health Check:** `http://127.0.0.1:8000/api/v1/health`

*(Optional)* Seed 18 clearly labeled fictional `MOCK` companies:
```powershell
.\backend\.venv\Scripts\python.exe -m app.db.seed_mock
```
*(Run from inside `backend/` or click the seed button in Opportunity Radar.)*

---

## Running Tests & Production Build

```powershell
# Backend (unit, integration, SSRF/security, mocked external APIs, E2E journey)
.\backend\.venv\Scripts\python.exe -m pytest backend\tests

# Frontend (TypeScript check + optimized production build)
npm.cmd --prefix frontend run typecheck
npm.cmd --prefix frontend run build
```

---

## Optional Local AI Setup (Ollama — Windows)

The app works **100% without Ollama**. To enable optional local AI inference:
1. Install Ollama from `https://ollama.com/download`.
2. Download a model suited to your RAM:
   - **Very low RAM (~1.3 GB):** `ollama pull llama3.2:1b`
   - **8 GB RAM / CPU laptop (~2 GB):** `ollama pull llama3.2:3b` *(or `qwen2.5:3b`)*
   - **16+ GB RAM / GPU (~4.7 GB):** `ollama pull llama3.1:8b` *(or `qwen2.5:7b`)*
3. Ensure Ollama is running (`ollama serve` or system tray icon).
4. Set `OLLAMA_ENABLED=true`, `OLLAMA_BASE_URL=http://127.0.0.1:11434`, `OLLAMA_MODEL=llama3.2:3b`, and `OLLAMA_TIMEOUT=60` in `backend/.env`, then restart FastAPI.
5. Open **AI Assistant** in the sidebar and click **Check Status**.

---

## Troubleshooting

- **`Activate.ps1` / `npm` blocked by PowerShell Execution Policy:** Always call `.\backend\.venv\Scripts\python.exe` and `npm.cmd` directly.
- **`DLL load failed while importing _result_cy`:** Reinstall SQLAlchemy with `DISABLE_SQLALCHEMY_CEXT=1` and `--no-binary sqlalchemy` (see Setup above).
- **Port `8000` or `5173` already in use:** Stop the previous terminal window with `Ctrl+C` or check running processes before running `.\start.ps1`.
- **Overpass API returns HTTP 429 / 504:** Wait briefly and rely on the built-in 7-day SQLite cache; avoid overly broad radii.
- **Website Audit shows `N/A` for performance:** Lighthouse CLI is optional and not installed by default — `N/A` is intentional and never treated as `0`.

---

## Documentation Links
- **[User Guide](docs/USER_GUIDE.md)** — How to use every module safely.
- **[Deployment Guide](docs/DEPLOYMENT_GUIDE.md)** — Production settings, PostgreSQL/Supabase migration, and free-tier commercial-use caveats.

---

## Real-World Customer Discovery Upgrades (Live Dubai Edition)
- **3-State Record Status (`REAL` | `MOCK` | `TEST`):** Stored in `companies.data_status`, defaulted to `REAL` in Discovery/Providers/CSV Export, never silently substituting mock records when a live provider fails.
- **Optional Tavily Search API (`backend/.env` only):** Leave `TAVILY_API_KEY=` blank to run 100% free with OpenStreetMap only, or add a free-tier Tavily key to discover official websites by location, industry, and **business name** (never put API keys in `frontend/.env`).
- **7-Factor Opportunity Fit Score (`0–100`):** Transparent lead-priority score (`No official website: 25`, `Serious website problems: 20`, `Verified new business: 15`, `Public hiring/expansion: 15`, `Target industry relevance: 10`, `Public contact info: 5`, `Evidence freshness & reliability: 10`) — explicitly labeled as a priority heuristic, not a guarantee.
- **Provider Status Page (`Providers` in sidebar):** Live Connected/Disconnected indicators, last success/error timestamps, record/request totals, API usage notes, and fix hints (zero exposed keys).
- **CRM CSV Export:** Formula-injection-safe export via `GET /api/v1/crm/leads/export?format=csv&data_type=real` (or click **Export CSV** in **CRM Pipeline**).

---

## Known Limitations & Honest Security Scope
- **Local Single-User Tool (No Auth Layer):** v1.0 has no user login/RBAC. Do **not** expose the backend publicly without adding authentication and HTTPS.
- **Static HTML Extraction:** JavaScript-only SPAs may hide contacts/metadata unless optional Playwright is installed and enabled.
- **Community & Free API Coverage:** OpenStreetMap and free job boards do not guarantee exhaustive coverage in every city/industry.
- **No Mailbox Verification:** Valid email syntax or `domain_verified` never proves a mailbox accepts mail.
- **In-Memory Rate Limiter:** Request intervals reset on server restart (HTTP cache persists in SQLite).
- **ODbL & Privacy Compliance:** Credit `© OpenStreetMap contributors` where displayed, respect `robots.txt` and website terms, and never send promotional emails without required permission and human approval.
