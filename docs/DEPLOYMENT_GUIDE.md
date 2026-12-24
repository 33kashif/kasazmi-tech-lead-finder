# KASAZMI TECH — Deployment & Production Preparation Guide (v1.0)

> **Important:** Nothing is deployed publicly and no paid hosting, domain, or API service has been purchased or activated. Local Windows development remains the primary zero-budget setup.

---

## 1. Local Production Build Checks

### Frontend Production Build (Static Files)
```powershell
cd frontend
npm.cmd run typecheck
npm.cmd run build
```
Output is written to `frontend/dist/` with vendor code-splitting (`react-vendor`, `leaflet-vendor`, `icons-vendor`).

### Backend Production Mode Configuration
Update `backend/.env` (never commit this file!):
```env
APP_ENV=production
APP_HOST=127.0.0.1
APP_PORT=8000
LOG_LEVEL=INFO
ENABLE_API_DOCS=false
CORS_ORIGINS=https://your-real-frontend-domain.example
DATA_MODE=live
DATABASE_URL=sqlite:///./data/kasazmi.db
OLLAMA_ENABLED=false
```
**Safety validations automatically enforced when `APP_ENV=production`:**
- Wildcard `CORS_ORIGINS=*` is **rejected** at startup.
- Defensive HTTP security headers are attached to every response (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`).
- Setting `ENABLE_API_DOCS=false` disables public `/docs`, `/redoc`, and `/openapi.json`.
- `OLLAMA_BASE_URL` is always restricted to loopback (`127.0.0.1`, `localhost`, `::1`).

---

## 2. Migrating SQLite → PostgreSQL / Supabase (Optional Future Step)
The backend uses pure SQLAlchemy 2.0 + Alembic migrations:
1. Create a PostgreSQL/Supabase database (check current free-tier limits, sleep policies, and commercial terms before choosing).
2. Install the driver in `backend/.venv`:
   ```powershell
   .\backend\.venv\Scripts\python.exe -m pip install psycopg[binary]
   ```
3. Set `DATABASE_URL=postgresql+psycopg://USER:PASSWORD@HOST:5432/DBNAME` in `backend/.env` **only** (never in `frontend/.env`).
4. Run Alembic migrations:
   ```powershell
   cd backend
   .\.venv\Scripts\python.exe -m alembic upgrade head
   ```
5. Verify `/api/v1/health` reports `postgresql (connected)`.

---

## 3. Hosting Options & Commercial-Use Terms Caveat

Hosting provider terms and free-tier quotas change frequently. **Always review the provider's current Terms of Service and Acceptable Use Policy before deploying commercially.**

| Component | Free / Low-Cost Options | Key Limitations & Commercial Considerations |
| --- | --- | --- |
| **Local PC (Recommended Zero-Budget)** | Windows + `start.ps1` | **$0 cost**, full data privacy, supports local SQLite & optional Ollama; accessible only on your machine. |
| **Frontend (`frontend/dist/`)** | Cloudflare Pages, GitHub Pages, Netlify, Vercel | Verify current commercial-use rules (e.g., **Vercel Hobby** restricts commercial usage; GitHub Pages restricts certain commercial/backend sites; **Cloudflare Pages** permits commercial static sites within limits). |
| **Backend (FastAPI)** | Self-hosted VPS, Render Free, Fly.io, Railway | Free container tiers often **sleep on idle**, have ephemeral disks (breaking local SQLite persistence!), low RAM (unsuitable for Playwright/Lighthouse/Ollama), and bandwidth limits. Use PostgreSQL if hosting remotely. |
| **Database** | Local SQLite, Supabase Free, Neon Free | Free cloud DB tiers may pause after inactivity and cap storage/egress. Local SQLite stays fastest and free with zero lock-in. |
| **Local AI (Ollama)** | Local PC only | **Do not expose Ollama port `11434` to the public internet.** Cloud GPU inference is paid and outside the zero-budget architecture. |

---

## 4. Production Security Checklist (Before Any Public Exposure)
- [ ] **Add Authentication & Authorization:** v1.0 is built for single-user **local** operation and has **no login/auth layer**. Never expose the FastAPI backend to the public internet without adding proper authentication (e.g., OAuth/JWT + rate limiting + reverse proxy TLS).
- [ ] **Use HTTPS Everywhere:** Terminate TLS via Caddy, Nginx, or your hosting provider's proxy.
- [ ] **Restrict CORS:** Set exact `https://` origin(s) in `CORS_ORIGINS` (no wildcards).
- [ ] **Keep Secrets Out of Frontend & Git:** Only `VITE_API_BASE_URL` belongs in `frontend/.env`.
- [ ] **Disable `/docs` in Public Prod:** Set `ENABLE_API_DOCS=false`.
- [ ] **Verify Overpass & Website Audit Policies:** Respect rate limits, `robots.txt`, and OpenStreetMap ODbL attribution if publishing derived datasets.
- [ ] **Privacy Compliance:** Follow applicable business-contact & anti-spam laws (UAE PDPL / GDPR / CAN-SPAM) before emailing any prospect.
- [ ] **Back Up Data:** Periodically copy `backend/data/kasazmi.db` and `backend/data/audit_reports/` to encrypted local storage.

---

## 5. Backups & Upgrades
- **SQLite Backup (safe while stopped):** Copy `backend/data/kasazmi.db` (plus `-wal`/`-shm` if present) to a timestamped backup folder.
- **Upgrade Procedure:** Pull latest code → run `backend\.venv\Scripts\python.exe -m app.db.init_db` → rebuild frontend `npm.cmd --prefix frontend run build` → verify `/api/v1/health`.
