# TestApp (`TestApplication`) — Mock Tests, Govt Jobs & Study Portal

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-18.3-61DAFB?logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-5.7-3178C6?logo=typescript&logoColor=white)
![TailwindCSS](https://img.shields.io/badge/Tailwind_CSS-3.4-06B6D4?logo=tailwindcss&logoColor=white)

**TestApp** is a full-stack, mobile-friendly exam preparation platform combining a **bilingual CBT Mock Test & Leaderboard Engine** with a **Govt Jobs, Admit Cards, Results & PYQ Portal**, built on a frosted **Dark / Light Glass UI** and powered by **FastAPI + React + Turso + MongoDB + Firebase**.

---

## Key Features

### 1. Exam Engine & Learning Tools
- **Dual Modes:** Real timed **CBT Exam Mode** (server-side answer stripping & grading) and **Practice Mode** with instant explanations.
- **Bilingual + Rich Formatting:** Instant **English / Hindi** toggle, KaTeX math rendering (`remark-math` + `rehype-katex`), and Markdown tables.
- **Unlimited Nested Exam Folders:** Organize tests hierarchically up to 9 levels deep (e.g., `SSC JE › Civil Engineering › Tier-1 Full Mocks`) with breadcrumbs and subtree test counts.
- **Deduplicated History & 7-Day Mistake Vault:** Tracks attempt numbers cleanly, computes overall accuracy across unique tests, and auto-expires older auto-saved wrong answers after 7 days.
- **Protected Leaderboards & Analytics:** Global, exam-folder, and per-test rankings accessible only to signed-in users.

### 2. Govt Jobs, Admit Cards, Results & Study Portal
- **Live Breaking Ticker:** Clickable marquee strip on the dashboard highlighting the latest breaking alerts.
- **Sarkari-Style 3-Column Overview Grid:** Separate live columns for **Latest Jobs** (with `NEW` badge & last dates), **Admit Cards**, and **Results & Answer Keys**.
- **Dedicated Notification Detail Page:** Structured 2-column Important Dates + Fee & Age Limit cards, Vacancy Breakdown table, verified external links, and a **"Preparation Hub"** cross-integration bar linking directly to matching Mock Tests, PYQs, and Exam Syllabus.
- **Study Material & PYQ Library:** Filterable repository for Previous Year Papers (`PYQ`), Short Notes (`Notes`), and Current Affairs PDFs.

### 3. Admin Studio & Auto-Update Worker (`/admin/add-post`)
- **Multi-DB Health Monitor:** Real-time latency diagnostics across Turso, MongoDB Atlas, and Firebase Auth / Firestore.
- **Student Moderation:** Click any student to inspect target exam, accuracy, attempted tests, send persistent warnings, ban/unban accounts, or update roles.
- **Auto-Fetcher (RSS + Gemini AI + WhatsApp):**
  - Hourly background worker polls configured Google Alerts RSS / official notice feeds with duplicate filtering.
  - Uses **Gemini API** (with deterministic fallback) to parse notifications cleanly into `status: "draft"`.
  - Notifies the admin directly on **WhatsApp** (`CallMeBot` free personal API, `Meta WhatsApp Cloud API`, or custom webhook) so drafts can be reviewed and published in 1 click.
- **Unified Backup & Restore:** Full JSON export and topological restore across Turso + MongoDB/Firestore.

---

## Multi-Database Architecture

```mermaid
flowchart LR
    Client["React + Vite SPA (Glass UI)"] --> API["FastAPI Backend + TTL Cache + Security Middleware"]
    API --> Turso["Turso Cloud (libSQL) / Local SQLite\nExams Tree, Tests JSON & Settings"]
    API --> Mongo["MongoDB Atlas (Primary User/Portal Store)\nUsers, Attempts, Bookmarks, Updates & PYQs"]
    API --> Firebase["Firebase Auth & Cloud Firestore\nGoogle Sign-In + Async Mirror / Fallback"]
    Worker["Hourly Auto-Updater Worker"] --> RSS["Google Alerts / Official Feeds"]
    Worker --> Gemini["Gemini AI Structured Extractor"]
    Worker --> WhatsApp["WhatsApp Alert (CallMeBot / Meta Cloud)"]
```

| Layer | Technology | Responsibility |
|---|---|---|
| **Exam Catalog & Tests** | **Turso (`libSQL`)** / **SQLite** | Nested `exams` folder tree, `tests`, and runtime `settings` |
| **Users, Portal & Stats** | **MongoDB Atlas** *(fallback: Firestore / SQL)* | `users`, `attempts`, `bookmarks`, `updates`, `study_materials` |
| **Auth & Sync** | **Firebase Auth + Firestore** | Google OAuth verification, onboarding profile, background mirroring |
| **Frontend** | **React 18, TypeScript, Vite, Tailwind CSS** | Glass UI, SWR `localStorage` bootstrap hydration, KaTeX |

---

## Security Highlights
- **Authentication & Session Integrity:** 90-day HMAC-SHA256 signed HTTP-only cookies / Bearer tokens with `token_version` revocation upon password or role changes.
- **Strict Authorization & Anti-Cheat:** Server-enforced RBAC (`admin` vs `member`), IDOR protection on attempts, double-submit blocking, and login-gated leaderboards/history/vault.
- **Browser & Network Hardening:** Same-origin CSRF guard on all mutating `/api/*` requests, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, strict `Content-Security-Policy`, `Cache-Control: no-store` on sensitive routes, and disabled `/docs` & `/openapi.json` by default.
- **Input & SSRF Safety:** Streaming upload size limits (5 MB test upload / 20 MB backup restore), XSS sanitization on question images & Markdown links, and private-IP/loopback blocking on outbound auto-fetch URLs.

---

## Project Structure

```text
TestApplication/
├── backend/
│   ├── routes/
│   │   ├── admin_routes.py         # Multi-DB status, user moderation, backup/restore
│   │   ├── attempt_routes.py       # Start, save answer, submit grading, history & bookmarks
│   │   ├── auth_routes.py          # Login, register, profile onboarding, Firebase Auth
│   │   ├── exam_routes.py          # Nested exam folders, test CRUD, upload & export
│   │   ├── leaderboard_routes.py   # Dashboard bootstrap & auth-gated leaderboards
│   │   └── portal_routes.py        # Govt Jobs, Admit Cards, Results, PYQs & Auto-Fetch APIs
│   ├── auth.py                     # Password hashing, JWT tokens & auth dependencies
│   ├── auto_updater.py             # Hourly RSS/notice scraper, Gemini parser & WhatsApp alerts
│   ├── cache.py                    # Scoped thread-safe TTL cache
│   ├── config.py                   # Environment variable configuration
│   ├── db.py                       # Turso Hrana v2 HTTP client, SQLite driver & DDL migrations
│   ├── firebase_db.py              # Firebase Admin SDK & Firestore integration
│   ├── main.py                     # FastAPI app, security/CSRF middleware, GZip & SPA routing
│   ├── mongo_db.py                 # PyMongo connection pool & indexes
│   ├── parser.py                   # Multi-format JSON & bulk plain-text parser
│   ├── portal_store.py             # Updates & Study Materials CRUD (MongoDB / SQL fallback)
│   ├── security.py                 # Rate limiter, URL/filename/image sanitizers & SSRF checks
│   ├── seed.py                     # Initial exam, demo users & sample portal updates seeding
│   └── store.py                    # Unified SQL/Mongo/Firestore repositories & hierarchy rollups
├── frontend/
│   └── src/
│       ├── components/             # GlassLayout, BreakingTicker, AuthModal, UploadModal, AdminPortalManager, MathText
│       ├── pages/                  # Dashboard, ExamLibrary, ExamPlayer, ResultsView, HistoryPage, MistakeVault, LeaderboardPage, UpdatesPortalPage, StudyMaterialPage, JobDetailPage, AdminStudio
│       ├── utils/safeUrl.ts        # Safe external HTTP/HTTPS link validation
│       ├── api.ts                  # Typed API client
│       ├── firebase.ts             # Firebase Web SDK setup
│       └── types.ts                # Shared TypeScript interfaces
├── demo_tests/                     # Sample bilingual mock test JSON
├── tests/test_app.py               # Automated pytest regression & security test suite
├── Dockerfile                      # Multi-stage Node + Python production container
├── render.yaml                     # Render Free Tier blueprint
├── requirements.txt                # Python dependencies
├── .env.example                    # Environment configuration template
└── run.py                          # Local Uvicorn entrypoint
```

---

## Local Setup & Running

### Prerequisites
- **Python 3.11+**
- **Node.js 20+** and **npm**

### 1. Install Dependencies & Build Frontend
```powershell
python -m venv .venv
.venv\Scripts\pip.exe install -r requirements.txt
npm --prefix frontend install
npm --prefix frontend run build
```

*(On Linux/macOS, use `.venv/bin/pip` and `.venv/bin/python`.)*

### 2. Configure Environment Variables
Copy `.env.example` to `.env` and fill in your credentials (never commit `.env` to Git):

| Variable | Description |
|---|---|
| `TURSO_DATABASE_URL`, `TURSO_AUTH_TOKEN` | Turso database URL & token *(leave blank to use local SQLite)* |
| `MONGODB_URI`, `MONGODB_DB_NAME` | MongoDB Atlas connection string & DB name *(default `testflow`)* |
| `FIREBASE_WEB_CONFIG` / `FIREBASE_API_KEY` | Firebase Web App config for Google Sign-In |
| `FIREBASE_SERVICE_ACCOUNT_JSON` / `FIREBASE_CREDENTIALS_PATH` | Firebase Admin SDK credentials for token verify & Firestore sync |
| `USER_DB_BACKEND` | `auto` (default), `mongodb`, `firestore`, or `sql` |
| `APP_SECRET_KEY` | Long random secret used to sign session tokens |
| `ADMIN_USERNAME` | Optional specific username automatically granted `admin` role on signup |
| `ALLOWED_ORIGINS` | Comma-separated trusted CORS origins *(optional)* |
| `ENABLE_API_DOCS` | Set `true` only if you want Swagger `/docs` enabled (`false` by default) |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | Optional Gemini API key & model for auto-fetched draft formatting |
| `WHATSAPP_PROVIDER`, `WHATSAPP_PHONE`, `CALLMEBOT_APIKEY` | Optional WhatsApp draft alerts (`callmebot`, `meta_cloud`, `webhook`, or `none`) |
| `WHATSAPP_CLOUD_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_WEBHOOK_URL` | Required when using `meta_cloud` or `webhook` provider |
| `AUTO_FETCH_ENABLED`, `AUTO_FETCH_INTERVAL_MINUTES`, `AUTO_FETCH_FEEDS` | Background hourly feed polling settings *(also editable in Admin Studio)* |

### 3. Run the Server
```powershell
.venv\Scripts\python.exe run.py
```
Open **`http://127.0.0.1:8000`**. The first real account registered (or matching `ADMIN_USERNAME`) receives **Admin Studio** access automatically.

---

## Supported Test Upload Formats

`POST /api/tests/upload` (via **Upload Test** modal) supports compact bilingual JSON and plain-text blocks (`Q1)` / `A)`..`D)` / `Ans:`):

```json
{
  "title": "SSC CGL Mock 01",
  "duration_minutes": 60,
  "positive_marks": 2,
  "negative_marks": 0.5,
  "questions": [
    {
      "section": "General Awareness",
      "question": "Which river is traditionally known as the Sorrow of Bihar?",
      "question_hi": "किस नदी को बिहार का शोक कहा जाता है?",
      "options": ["Ganga", "Kosi", "Son", "Gandak"],
      "options_hi": ["गंगा", "कोसी", "सोन", "गंडक"],
      "correct_index": 1,
      "explanation": "Kosi River frequently changes course.",
      "explanation_hi": "कोसी नदी बार-बार अपना मार्ग बदलती है।"
    }
  ]
}
```

---

## Deployment (Render Docker — Free Tier Ready)
1. Push this repository to GitHub (`.env` is excluded via `.gitignore`).
2. Create a **Web Service** on [Render](https://render.com) connected to your repository using the included [Dockerfile](Dockerfile) / [render.yaml](render.yaml).
3. Add your `.env` secrets in the Render **Environment** tab and deploy.
4. Add your live Render or custom domain to **Firebase Console → Authentication → Settings → Authorised domains** for Google Sign-In.

---

## Running Tests
```powershell
.venv\Scripts\pytest.exe -v
```
All **10** automated tests in `tests/test_app.py` cover JSON/text parsing, RBAC, Turso Hrana pipeline encoding, MongoDB + SQLite end-to-end flows, Firebase/Firestore mocking, onboarding & 7-day mistake cleanup, security hardening regressions, Govt Jobs/PYQ portal + WhatsApp auto-updater workflows, and multi-level nested exam folders.
