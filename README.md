# janSaathi AI — Multilingual Government Schemes & Citizen Assistant

Conversational AI web application that helps Indian citizens discover government schemes, check eligibility in plain language, scan documents with OCR, and get step-by-step form assistance — in their preferred language.

Live demo: https://jansathi-roan.vercel.app · 12 central schemes · 9 life events · 12 Indian languages

## What janSaathi does

Most citizens miss benefits they already qualify for — not because the scheme failed, but because the path to it did. janSaathi starts from a citizen's real situation (a daughter starting college, a farmer's income, a small business need) instead of asking them to know scheme names by heart.

**janSaathi AI guides citizens through the whole journey:**

| Stage | What happens |
|---|---|
| **Discover** | Pick from 9 life events or use semantic search in 12 Indian languages to find the schemes that fit your situation |
| **Check** | A 3-step quiz scores eligibility and explains every match with reasons |
| **Prepare** | Scan Aadhaar, income certificates, ration cards and more with AI OCR; documents stay on your device |
| **Apply** | Document readiness checklist, official portal links, deadlines, status checks and rejection guidance |
| **Track** | Keep track of applications in your private browser vault |

## Features

- **Citizen accounts (members-only)** — Email + password signup/login at `/login` and `/signup`. Accounts are required: anonymous visitors are redirected to `/login`, and every feature API returns `401` until you sign in. Passwords are hashed with Argon2id; sessions use an HttpOnly, SameSite=Lax cookie (`jansathi_session`, 30 days) backed by PostgreSQL.
- **Multilingual voice & chat** — English, Hindi, Bengali, Marathi, Tamil, Telugu, Gujarati, Kannada, Malayalam, Punjabi, Odia, Urdu plus auto-detect. Browser Speech-to-Text input and Text-to-Speech read-aloud let citizens use the app without typing.
- **Semantic scheme search** — AI embeddings (`text-embedding-004` / `text-embedding-3-small`) with multilingual keyword fallback, so search keeps working even if the AI provider is down.
- **Interactive eligibility quiz** — 3-step guided quiz scoring and ranking matching schemes with match percentages, reasons, and plain-language AI summaries.
- **OCR document management** — Upload document images/PDFs (up to 8 MB) or paste text. Extracted fields are shown for review before they fill your profile. Text PDFs are read directly; scanned PDFs are page-rendered for vision OCR.
- **Form assistance** — Per-scheme document readiness checklist, prefilled form summary, step-by-step filling guide, official portal links, deadlines and rejection guidance.
- **Universal AI assistant** — Toggle between Schemes Assistant and a general Gemini AI mode for notices, letter drafting and civic questions.
- **Graceful fallbacks** — If the AI provider is unreachable, the app replies with the closest matches from the local catalogue plus official links. If Neon is unreachable, it serves the bundled `data/schemes.json`.

## Quick start

### 1. Clone and enter the folder

```powershell
git clone https://github.com/gamedevaadi/jansathi.git
cd jansathi
```

### 2. Create the environment file

```powershell
Copy-Item .env.example .env
```

Edit `.env` and add at least one AI API key:

```dotenv
AI_PROVIDER=gemini
GEMINI_API_KEY=your_key_here
DATABASE_URL=postgresql://<user>:<password>@<host>/<database>?sslmode=require&channel_binding=require
```

You can also use OpenAI (`OPENAI_API_KEY` + `AI_PROVIDER=openai`) or OpenRouter (`OPENROUTER_API_KEY` + `AI_PROVIDER=openrouter`). Without a key, chat and OCR features fall back to local catalogue matches.

### 3. Install dependencies

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 4. Set up the database (Neon PostgreSQL)

```powershell
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\python.exe -m app.seed
```

Migrations are non-destructive and create `schemes`, `life_events`, `users` and `auth_sessions`. Seeding is idempotent.

### 5. Run the server

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

### 6. Open the app

Go to http://127.0.0.1:8000. You'll be taken to the login landing page at `/login`; create a free account to enter the app.

## Using the website (citizen guide)

1. **Sign up / sign in** — Create an account at `/login` or `/signup`. Your session lasts 30 days and is stored in an HttpOnly cookie.
2. **Choose your language** — Pick from 12 Indian languages or auto-detect. You can also speak your question instead of typing it.
3. **Find schemes** — Browse by life event (college, farming, small business, healthcare, girl child, pregnancy & motherhood, retirement, skill training, housing) or type a need such as *"college scholarship"* — the app finds matching schemes like NSP and Sukanya Samriddhi.
4. **Check eligibility** — Run the 3-step quiz for a scheme you're interested in. You'll get a match score with reasons explaining why it fits or what's missing.
5. **Scan documents** — Upload an Aadhaar, income certificate, ration card or other document image/PDF. Review the extracted fields before saving them to your private browser vault.
6. **Get ready to apply** — Open the Application Companion for any scheme to see which documents you already have, which are missing, official portal links, deadlines and what to do if an application is rejected.
7. **Track your benefits** — Use the Benefit Tracker to keep notes on applications you've filed.
8. **Ask anything** — Use the Universal AI assistant for general questions, translating government notices, or drafting formal letters.

### What stays private

- Your account (name, email, password hash, session metadata) lives in PostgreSQL on the server.
- Your profile details, scanned documents and tracked applications stay in your browser's `localStorage` — they are never uploaded to the account database.
- JanSaathi gives guidance, not guarantees. Every scheme carries its official source link so you can verify on the government portal.

## Supported schemes

12 central schemes across 8 categories:

- **Agriculture:** PM-KISAN
- **Education & Scholarships:** NSP Scholarships, Sukanya Samriddhi Yojana
- **Healthcare:** Ayushman Bharat PM-JAY, PM Ujjwala Yojana
- **Housing:** PMAY-Urban, PMAY-Gramin
- **MSME & Business:** PM MUDRA, PM Vishwakarma, PM SVANidhi
- **Pension & Social Security:** Atal Pension Yojana, PM Matru Vandana Yojana

Full details live in `data/schemes.json` (idempotently seeded into Neon on startup).

## Project structure

```
jansathi/
├── app/                  # FastAPI application
│   ├── main.py           # App factory, routes, startup seed
│   ├── auth.py           # Argon2id hashing + server-side sessions
│   ├── auth_routes.py    # /api/auth (signup, login, logout, me)
│   ├── ai_engine.py      # Chat, eligibility, quiz, OCR, form assist
│   ├── schemes_store.py  # Catalogue search + eligibility scoring
│   ├── pdf_utils.py      # PDF text extraction and page rendering
│   ├── config.py         # Settings from .env
│   ├── database.py       # Neon PostgreSQL connection + status
│   ├── db_models.py      # SQLAlchemy models (users, auth_sessions)
│   └── models.py         # Pydantic request/response schemas
├── alembic/              # Database migrations
├── data/
│   └── schemes.json      # Bundled scheme catalogue (fallback source)
├── static/               # Frontend (HTML, CSS, vanilla JS)
│   ├── index.html        # Members-only app dashboard
│   └── auth.html         # Login / signup landing page
├── tests/                # Pytest suite
├── .env.example          # Copy to .env and add your keys
├── alembic.ini
└── requirements.txt
```

## API reference (authenticated)

All feature endpoints require a valid session cookie (`jansathi_session`).

| Endpoint | Method | Purpose |
|---|---|---|
| `/api/auth/signup` | POST | Create account |
| `/api/auth/login` | POST | Sign in |
| `/api/auth/logout` | POST | Sign out |
| `/api/auth/me` | GET | Current user |
| `/api/health` | GET | AI provider + database status |
| `/api/languages` | GET | Supported languages |
| `/api/life-events` | GET | Life events |
| `/api/schemes` | GET | Catalogue search (category, q, life_event, semantic) |
| `/api/schemes/{id}` | GET | Single scheme detail |
| `/api/chat` | POST | Schemes or universal AI assistant |
| `/api/eligibility` | POST | Detailed eligibility check |
| `/api/quiz` | POST | 3-step eligibility quiz |
| `/api/documents/analyze` | POST | OCR document analysis (max 8 MB) |
| `/api/form-assist` | POST | Document checklist + form guide |

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

## Technology stack

- **Backend:** FastAPI, SQLAlchemy 2.0, psycopg 3, Alembic
- **Database:** Neon PostgreSQL (with bundled `schemes.json` fallback)
- **AI:** Gemini, OpenAI or OpenRouter (configurable via `AI_PROVIDER`)
- **Frontend:** Vanilla JavaScript, HTML/CSS, browser Speech-to-Text & Text-to-Speech
- **Security:** Argon2id password hashing, SHA-256 hashed session tokens, HttpOnly SameSite=Lax cookies

## License

MIT — build freely, credit janSaathi.