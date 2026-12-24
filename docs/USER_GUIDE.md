# KASAZMI TECH — User Guide (v1.0)

A beginner-friendly walkthrough of every module in **KASAZMI TECH – AI Lead Finder & Opportunity Radar**.

> **Zero-Budget Rule:** Everything runs locally on your computer with **\$0 mandatory cost**. Optional local **Ollama AI** enhances analysis and email tones, but the entire app works even if Ollama is not installed.

---

## 1. Foundation Overview
- Shows live backend connectivity, database engine status (`sqlite (connected)`), current data mode (`mock` or `live`), and the 10-phase roadmap loaded directly from FastAPI (`/api/v1/roadmap`).

## 2. Opportunity Radar (Core Feature)
- Open **Opportunity Radar** in the sidebar.
- Click **Seed 18 Fictional MOCK Companies** if you want clearly labeled test data to explore scoring rules (`.example` domains only — never mixed with real leads).
- Filter by **industry**, **location**, **priority tier** (`Hot 80–100`, `Warm 55–79`, `Watch 0–54`), or **minimum score**; sort by highest score or newest signals.
- Click any company row to inspect the **Scoring Breakdown & Details** panel:
  - Category caps: Hiring Dev (`30`), No Website (`25`), Outdated Website (`25`), Newly Established (`15`), Growth Signal (`15`).
  - Every signal displays `base_points × confidence × freshness_factor` and its exact source URL.
  - Unverified live signals (such as missing OSM website tags) earn **`0` points** until verified.
  - Click **Explain Opportunity (AI)** or **Analyze Company (AI)** for plain-language insights (Phase 3 scoring stays completely unchanged).
- Click **Potential Duplicates** to review conservatively matched duplicate pairs with plain-English explanations.

## 3. Live Business Discovery (OpenStreetMap)
- Open **Companies & OSM** in the sidebar.
- Choose a Dubai/UAE area preset (e.g., *Business Bay*, *Downtown Dubai*, *Al Quoz*, *Deira*, *Dubai Marina & JLT*) or custom coordinates, pick industries (*Security, Cleaning, Maintenance, Construction, Real Estate, Logistics*), set radius, and click **Discover Businesses**.
- Results are cached in SQLite for **7 days** (`http_cache`) and rate-limited to respect free public Overpass servers.
- Explore pins on the interactive **Leaflet map** (with mandatory `© OpenStreetMap contributors` ODbL attribution).
- Missing OSM website tags are labeled **"Website not found in available sources"** — never assumed to mean the business definitely lacks a site.
- Select businesses and click **Save to CRM**.

## 4. Automatic Website Auditing
- Open **Website Audits** in the sidebar.
- Select a discovered company with a website URL and click **Start Audit**.
- The backend validates the URL for SSRF/private-IP safety, respects `robots.txt`, checks availability, HTTP redirects, HTTPS/SSL expiry, security headers, SEO tags, mobile viewport hints, mixed content, accessibility basics, and shallow broken internal links.
- Unavailable optional tools (Playwright / Lighthouse CLI) are shown as **`N/A`**, never scored as `0`.
- Filter by **Healthy**, **Needs Improvement**, **Critical**, or **Not Completed**, view historical snapshots, and click **Download PDF Report** for a corporate client-ready report stored locally under `backend/data/audit_reports/`.

## 5. Public Hiring & Growth Opportunities
- Open **Public Opportunities** in the sidebar.
- Scan free public job boards (Remote OK, Arbeitnow, Remotive, Hacker News *Who Is Hiring*) or paste a permitted public RSS/Atom feed URL.
- Signals are classified into **7 categories** (*Developer Hiring, Website Development, Software Development, Website Redesign, E-commerce Development, Business Expansion, Technology Modernization*).
- Vacancies older than **45 days** expire to `0` pts, and ordinary expansion news without explicit digital-service demand earns `0` pts.

## 6. Public Business Contact Intelligence
- Open **Contact Intel** in the sidebar.
- Click **Find Contacts** on any real business (or open its **Profile** and click **Find Public Contacts**).
- Checks existing OSM fields first, then visits the permitted homepage and up to 2 discovered contact/about pages (`robots.txt`-checked, cached 7 days).
- Extracts business-role emails (`general`, `sales`, `inquiry`), office phones, explicit WhatsApp Business links, contact pages, official company social links (`linkedin.com/company/`, etc.), and structured addresses.
- **Privacy Guardrail:** Never guesses email patterns, skips personal emails/profiles, never sends verification emails, and explains that `domain_verified` ≠ confirmed mailbox existence.
- Manually edited or added contacts are locked (`Manual Locked`) so re-enrichment never overwrites your corrections.

## 7. CRM Pipeline & Smart Outreach Drafts
- Open **CRM Pipeline** or **Email Drafts** in the sidebar.
- **Dashboard tab:** Live SQLite KPIs, conversion rate, 4 charts (*Status, Industry, Country, Monthly Discovery*), plus overdue and upcoming follow-ups.
- **Import from Radar:** Pull discovered/scored companies into the CRM without duplicates.
- **Kanban Pipeline tab:** Drag and drop cards across **10 stages** (`New` → `Researching` → `Qualified` → `Contacted` → `Follow-up Required` → `Interested` → `Proposal Sent` → `Negotiation` → `Converted` / `Lost`).
- **Lead Details drawer:** Edit contact info, priority, deduplicated tags, timestamped notes, schedule/complete follow-ups, archive safely, or view the full communication timeline.
- **Outreach Editor:**
  - Choose from **8 templates** and **3 tones** (`Formal`, `Friendly`, `Persuasive`).
  - Click **Generate Template Draft** or **Generate with Local AI** (auto-falls back to templates when Ollama is offline).
  - Edit, preview personalization facts, copy, save multiple versions (`v1`, `v2`, …), and export **`.txt`** or **`.eml`** (`X-Unsent: 1` draft for your email client).
  - **Safety Guardrails:** Approval requires checking permission/consent (`consent_verified`). Emails are **never** sent automatically — click **Record Manually Sent** only after you send the email yourself.

## 8. Local AI Assistant (Optional Ollama)
- Open **AI Assistant (`OPT`)** in the sidebar.
- Shows live Ollama status, installed models dropdown, and setup guidance.
- Ask questions grounded strictly in your local SQLite database (or run **Analyze Company**, **Explain Opportunity**, and **Generate Outreach** quick actions).
- Review and delete saved entries inside **Generated History**.

---

## Safe Daily Workflow Tip
Always keep `REAL` and `MOCK` records separated using the data filter dropdowns, verify linked source URLs before reaching out, respect recipient consent/privacy laws, and back up `backend/data/kasazmi.db` regularly.
