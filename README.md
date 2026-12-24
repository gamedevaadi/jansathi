# JanSahayak AI — Multilingual Government Schemes & Universal Assistant

Conversational AI web application that helps citizens discover Indian government schemes, understand eligibility in simple language, scan documents with OCR, and get step-by-step form assistance in their preferred language.

## Features
- **Multilingual Voice & Chat**: Supports English, Hindi, Bengali, Marathi, Tamil, Telugu, Gujarati, Kannada, Malayalam, Punjabi, Odia, Urdu, and auto-detection, with browser Speech-to-Text input (`🎤 Speak`) and Text-to-Speech (`🔊 Listen` / `Voice On`).
- **Semantic Search**: AI embeddings (`text-embedding-004` / `text-embedding-3-small`) with multilingual synonym expansion fallback (`GET /api/schemes?q=...&semantic=true`).
- **Interactive Eligibility Quiz**: 3-step guided quiz (`POST /api/quiz`) scoring and ranking matching schemes with match percentages and AI summaries.
- **OCR Document Management & Form Assistance**: Upload document images/PDFs or paste text (`POST /api/documents/analyze`) to extract fields, autofill your profile, save to a private browser Document Vault, and generate a document readiness checklist + form-filling guide (`POST /api/form-assist`).
- **Universal Gemini AI Assistant**: Toggle between **Schemes Assistant** and **Universal Gemini AI** for general questions, notice translation, and drafting government letters.

## Setup & Run

1. Create `ai/.env` from `ai/.env.example` and add your API key:
   ```powershell
   Copy-Item ai\.env.example ai\.env
   ```
   Set `GEMINI_API_KEY=...`, `OPENAI_API_KEY=...` (with `AI_PROVIDER=openai`), or `OPENROUTER_API_KEY=...` (with `AI_PROVIDER=openrouter`).

2. Start the FastAPI server from the `ai` directory:
   ```powershell
   cd ai
   .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
   ```

3. Open http://127.0.0.1:8000 in your browser.

## Run Tests

```powershell
cd ai
.\.venv\Scripts\python.exe -m pytest -v
```
