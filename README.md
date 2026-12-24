# KASAZMI TECH — AI Lead Finder & Opportunity Radar

A **zero-budget (\$0 mandatory cost)** local web application for discovering business opportunities, auditing public websites, tracking hiring/growth signals, and ranking high-value leads with **Opportunity Radar**.

> **Project Status:** Phase 6 — Public Hiring & Growth Opportunity Discovery complete (free public job JSON APIs + SSRF-safe RSS/Atom feeds, 7-category classifier, expiry checks, and Opportunity Radar integration). No paid APIs or subscriptions required.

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
# If Windows Smart App Control blocks SQLAlchemy's compiled Cython binary (_result_cy),
# install SQLAlchemy in official pure-Python mode instead:
# $env:DISABLE_SQLALCHEMY_CEXT="1"; .\.venv\Scripts\python.exe -m pip install --force-reinstall --no-cache-dir --no-binary sqlalchemy "sqlalchemy>=2.0.35,<2.2"

Copy-Item .env.example .env
# Initialize local SQLite database (backend/data/kasazmi.db) via Alembic
python -m app.db.init_db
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

## Database & Migrations (Phase 2)

- **Local database file:** `backend/data/kasazmi.db` *(excluded from Git by `.gitignore`)*
- **Tables:** `companies`, `company_sources`, `website_audits`, `opportunity_signals`, `opportunity_scores`, `outreach_drafts`, `scan_jobs`, `audit_logs`
- **Apply migrations:**
  ```powershell
  cd backend
  .\.venv\Scripts\python.exe -m app.db.init_db
  ```
- **Company CRUD endpoints:**
  - `POST /api/v1/companies` — create a company (returns `201`, or `409` on duplicate)
  - `GET /api/v1/companies` — list/filter/paginate companies
  - `GET /api/v1/companies/{id}` — retrieve company details + linked record counts
  - `PATCH /api/v1/companies/{id}` — partially update a company
- **Future PostgreSQL / Supabase upgrade:** Set `DATABASE_URL` in `backend/.env` and run Alembic migrations — no frontend or repository code changes needed.

---

## Opportunity Radar (Phase 3 — MOCK Data Mode)

- **Deterministic scoring engine** (`backend/app/services/radar/scoring.py`): transparent 0–100 score using `base_points × confidence × freshness_factor`, capped per category:
  - Publicly hiring web developers: **max 30**
  - No official website found: **max 25**
  - Outdated or problematic website: **max 25**
  - Newly established company: **max 15**
  - Growth or expansion signals: **max 15**
- **Priority tiers:** `Hot` (80–100), `Warm` (55–79), `Watch` (0–54)
- **Duplicate detection** (`backend/app/services/dedup.py`): conservative checks on OSM ID, registry number, non-shared website domain, normalized phone, legal-suffix-stripped name, and location/proximity — always explains *why* two records matched without auto-merging unrelated companies.
- **Seed 18 fictional `MOCK` companies** (uses reserved `.example` domains only):
  ```powershell
  cd backend
  .\.venv\Scripts\python.exe -m app.db.seed_mock
  ```
  *(Or click **Seed 18 Fictional MOCK Companies** directly inside the Opportunity Radar screen!)*
- **Radar API endpoints:**
  - `POST /api/v1/radar/seed-mock` — idempotently seed mock test data
  - `POST /api/v1/radar/recalculate` — recalculate scores without duplicating score rows
  - `GET /api/v1/radar/opportunities` — filter, search, sort (`score_desc` / `newest_signal`)
  - `GET /api/v1/radar/opportunities/{company_id}` — full category & signal breakdown
  - `GET /api/v1/radar/duplicates` — flagged duplicate pairs with plain-English reasons

---

## Live Business Discovery (Phase 4 — OpenStreetMap & Overpass API)

- **Target market & industries:** Initial focus on **Dubai, UAE** (`Business Bay`, `Downtown Dubai`, `Al Quoz`, `Deira`, `Dubai Marina & JLT`, plus Abu Dhabi/Sharjah and custom coordinates) across **Security, Cleaning, Maintenance, Construction, Real Estate, and Logistics**.
- **Interactive Leaflet Map:** Displays accurate coordinates only with `© OpenStreetMap contributors` attribution and clickable marker popups.
- **Caching & rate limiting:** Responses are cached in SQLite (`http_cache`, default 7-day TTL) and throttled (`OVERPASS_MIN_INTERVAL_SECONDS=5`, `OVERPASS_DAILY_MAX_REQUESTS=60`) with retry/backoff and allowlisted HTTPS endpoints only.
- **Honest data handling:**
  - Unavailable fields are stored as `NULL` (never invented).
  - Missing OSM website tags are labeled **"Website not found in available sources"** and create an **unverified Opportunity Radar signal earning `0` points** until verified.
  - Manual edits (`PATCH /api/v1/companies/{id}`) are protected from being overwritten by future Overpass rescans.
  - `REAL` and `MOCK` records are strictly separated.
- **Discovery API endpoints:**
  - `GET /api/v1/discovery/meta` — area presets, industries, ODbL notice & rate-limit stats
  - `POST /api/v1/discovery/discover` — discover & persist real OSM businesses
  - `GET /api/v1/discovery/businesses` — search, filter, paginate (`data_type=real|mock|all`)
  - `GET /api/v1/discovery/businesses/{id}` — business details, sources & Radar signals
  - `POST /api/v1/discovery/save-to-crm` — save selected businesses to CRM
  - `GET /api/v1/discovery/stats` — discovery totals & recent scan jobs

### OpenStreetMap Licensing & Attribution (ODbL)

- Data retrieved via Overpass API and map tiles are **© OpenStreetMap contributors**, licensed under the **Open Database License (ODbL)** (`https://www.openstreetmap.org/copyright`).
- Every saved OSM business keeps its official `https://www.openstreetmap.org/{type}/{id}` source URL and attribution text.
- **ODbL obligations:** If you publicly redistribute or publish a database derived from OpenStreetMap data, you must credit OpenStreetMap contributors, indicate the ODbL license, and share any publicly used derivative database under ODbL terms (note: *local internal research* still requires attribution when displayed).
- **Completeness notice:** OpenStreetMap is community-maintained and does **not** guarantee complete or up-to-date listings for every industry or city.
- **Public Overpass policy:** Community Overpass servers are meant for light exploratory queries. Avoid heavy bulk scraping; rely on the built-in SQLite cache and small radius scans.

---

## Automatic Website Auditing (Phase 5)

- **Safety-first public auditing (`backend/app/core/ssrf_guard.py`):**
  - Allows only `http://` and `https://` URLs on ports `80`/`443` (blocks credentials in URLs, `localhost`, `.local`/`.internal`, private/loopback/link-local/reserved IPs, and DNS rebinding).
  - Manually validates **every redirect hop** and blocks executable/binary downloads.
  - Respects `robots.txt` and enforces strict request timeouts & body-size caps.
- **Modular auditing engine (`backend/app/services/auditing/`):**
  - **Availability & TLS:** HTTP status, redirect chain, response time, HTTPS & SSL certificate validity/expiry (`tls_checker.py`).
  - **HTML / SEO / Mobile / Accessibility / Tech:** BeautifulSoup analysis for `<title>`, meta description, headings, `alt` attributes, canonical, robots/noindex, `sitemap.xml`, viewport, fixed-width layout clues, mixed HTTP/HTTPS content, basic form labels, and shallow broken internal link checks (`html_analyzer.py`).
  - **Optional Browser & Lighthouse (`optional_runners.py`):** Auto-detects Playwright (off by default via `AUDIT_ENABLE_PLAYWRIGHT=false`) and local Lighthouse CLI (`AUDIT_ENABLE_LIGHTHOUSE=true`). Missing Lighthouse measurements remain **`N/A` (`NULL`)** — never treated as zero!
- **Corporate PDF Reports:** Generated locally with free pure-Python `fpdf2` and saved to `backend/data/audit_reports/audit_report_<audit_id>.pdf` *(gitignored)*.
- **Audit API endpoints:**
  - `POST /api/v1/audits` — queue background audit (`202`, `400` unsafe URL, `409` duplicate active audit)
  - `GET /api/v1/audits` — list & filter (`healthy`, `needs_improvement`, `critical`, `not_completed`)
  - `GET /api/v1/audits/{audit_id}/status` — check background audit progress
  - `GET /api/v1/audits/{audit_id}` — full evidence, check coverage & Opportunity Radar impact
  - `GET /api/v1/audits/company/{company_id}/history` — historical audits (never overwritten)
  - `GET /api/v1/audits/{audit_id}/report` — download corporate PDF audit report

---

## Public Hiring & Growth Opportunities (Phase 6)

- **Permitted free public sources (`backend/app/services/opportunities/connectors.py`):**
  - Remote OK JSON API, Arbeitnow Job Board API, Remotive Software Dev API, Hacker News *Who Is Hiring* (Algolia API), plus any SSRF-validated, `robots.txt`-checked public RSS/Atom feed URL (XML DOCTYPE/ENTITY blocked).
  - **No LinkedIn scraping, login bypass, paywall bypass, or CAPTCHA circumvention.**
  - Responses cached in SQLite (`http_cache`, default 6h TTL) and rate-limited (`3s` min interval, `120 req/day`).
- **7 Classifications (`classifier.py`):** Developer Hiring, Website Development Demand, Software Development Demand, Website Redesign Demand, E-commerce Development Demand, Business Expansion, Technology Modernization.
- **Anti-inflation & freshness rules:**
  - Vacancies older than **45 days** (`OPPORTUNITIES_MAX_AGE_DAYS`) are marked **`expired`** and earn **`0` pts**.
  - Ordinary business expansion news **without** explicit digital-service demand earns **`0` Opportunity Radar points**.
- **API endpoints:** `GET /api/v1/opportunities/meta`, `POST /api/v1/opportunities/scan`, `GET /api/v1/opportunities`, `GET /api/v1/opportunities/{opportunity_id}`.

---

## Phased Roadmap

1. **Phase 1 (Complete):** Frontend & FastAPI backend foundation + health check
2. **Phase 2 (Complete):** SQLite database (modular SQLAlchemy 2.0 + Alembic, PostgreSQL/Supabase-ready)
3. **Phase 3 (Complete):** Opportunity Radar core using clearly labeled mock test data
4. **Phase 4 (Complete):** OpenStreetMap / Overpass business discovery (cached, ODbL attributed, Leaflet map)
5. **Phase 5 (Complete):** Automatic website auditing (SSRF-safe HTTPX, BeautifulSoup, optional Playwright/Lighthouse, PDF reports)
6. **Phase 6 (Complete):** Public hiring & growth opportunity discovery (free job APIs, SSRF-safe RSS, 7 categories)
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
