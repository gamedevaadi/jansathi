# janSaathi AI — Multilingual Government Schemes & Universal Assistant

Conversational AI web application that helps citizens discover Indian government schemes, understand eligibility in simple language, scan documents with OCR, and get step-by-step form assistance in their preferred language.

## Features
- **Citizen Accounts (required)**: Email + password signup and login on a dedicated landing page at `/login` and `/signup` (`POST /api/auth/signup`, `POST /api/auth/login`, `POST /api/auth/logout`, `GET /api/auth/me`). Passwords are stored as Argon2id hashes and sessions use an HttpOnly, SameSite=Lax cookie backed by PostgreSQL. The app is members-only: visiting `/` without a valid session redirects to `/login?next=/`, and every feature API returns `401` until you sign in.
- **Multilingual Voice & Chat**: Supports English, Hindi, Bengali, Marathi, Tamil, Telugu, Gujarati, Kannada, Malayalam, Punjabi, Odia, Urdu, and auto-detection, with browser Speech-to-Text input (`🎤 Speak`) and Text-to-Speech (`🔊 Listen` / `Voice On`).
- **Semantic Search**: AI embeddings (`text-embedding-004` / `text-embedding-3-small`) with multilingual synonym expansion fallback (`GET /api/schemes?q=...&semantic=true`).
- **Interactive Eligibility Quiz**: 3-step guided quiz (`POST /api/quiz`) scoring and ranking matching schemes with match percentages and AI summaries.
- **OCR Document Management & Form Assistance**: Upload document images/PDFs or paste text (`POST /api/documents/analyze`) to extract fields, autofill your profile, save to a private browser Document Vault, and generate a document readiness checklist + form-filling guide (`POST /api/form-assist`). PDFs work with every AI provider: text-based PDFs are read directly, and scanned PDFs are rendered page-by-page for vision OCR (works on OpenRouter, OpenAI and Gemini).
- **Universal Gemini AI Assistant**: Toggle between **Schemes Assistant** and **Universal Gemini AI** for general questions, notice translation, and drafting government letters.

## Setup & Run

1. Create `.env` from `.env.example` in the project root and add your API key:
   ```powershell
   Copy-Item .env.example .env
   ```
   Set `GEMINI_API_KEY=...`, `OPENAI_API_KEY=...` (with `AI_PROVIDER=openai`), or `OPENROUTER_API_KEY=...` (with `AI_PROVIDER=openrouter`).

2. Start the FastAPI server from the project root:
   ```powershell
   .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
   ```

3. Open http://127.0.0.1:8000 in your browser. You will be taken to the login
   landing page at `/login`; create a free account to enter the app.

## Database (Neon PostgreSQL)

The scheme catalogue and life events are stored in Neon PostgreSQL and accessed
through SQLAlchemy 2.0 (psycopg 3 driver) with Alembic migrations.

1. Put your Neon connection string in `.env` (git-ignored) — never in code or frontend files:

   ```dotenv
   DATABASE_URL=postgresql://<user>:<password>@<host>/<database>?sslmode=require&channel_binding=require
   ```

   TLS (`sslmode=require`) is enforced automatically if omitted.

2. Create/upgrade the schema (non-destructive; creates `schemes`, `life_events`, `users` and `auth_sessions`):

   ```powershell
   .\.venv\Scripts\alembic.exe upgrade head
   ```

3. Seed the catalogue (idempotent upsert, never deletes existing rows):

   ```powershell
   .\.venv\Scripts\python.exe -m app.seed
   ```

The app also auto-seeds empty tables on startup when the database is reachable.
If `DATABASE_URL` is missing or Neon is temporarily unreachable, the API falls
back to the bundled `data/schemes.json` so the site keeps working; `GET /api/health`
reports `database_configured` / `database_connected` without exposing credentials.

Account data is limited to name, email, password hash and session metadata in
PostgreSQL (`users`, `auth_sessions`). Citizen profile details, scanned documents
and tracked applications continue to stay in the browser's `localStorage`.
If the database is unavailable, account endpoints return HTTP 503 with a friendly
message and the members-only app cannot be entered until the database recovers;
`GET /api/health` stays reachable so uptime checks keep working.

## Document Upload (PDF & Images)

`POST /api/documents/analyze` accepts PNG/JPG/WEBP/GIF images, PDFs and plain text
(up to 8 MB). Supported PDFs are detected by content even when the browser sends
`application/octet-stream`. Corrupt, encrypted or unsupported files return HTTP 400
with a clear message instead of a server error.

## Run Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```
