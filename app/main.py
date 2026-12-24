from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .ai_engine import (
    AIConfigurationError,
    AIProviderError,
    analyze_document_ocr,
    generate_chat_reply,
    generate_eligibility_explanation,
    generate_form_assistance,
    generate_quiz_summary,
    semantic_search_schemes,
)
from .config import STATIC_DIR, SUPPORTED_LANGUAGES, get_settings
from .database import database_status, dispose_engine
from .models import (
    ChatRequest,
    ChatResponse,
    EligibilityRequest,
    EligibilityResponse,
    FormAssistRequest,
    FormAssistResponse,
    QuizRequest,
    QuizResponse,
)
from .schemes_store import (
    evaluate_detailed_eligibility,
    find_relevant_schemes,
    get_scheme_by_id,
    list_categories,
    list_life_events,
    run_eligibility_quiz,
    search_schemes,
)
from .seed import seed_if_empty

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Verify database connectivity and auto-seed empty tables on startup."""
    status = database_status()
    if status["configured"] and status["connected"]:
        try:
            seeded = seed_if_empty()
            if seeded:
                logger.info("Seeded empty database tables: %s", seeded)
        except Exception as exc:
            logger.warning(
                "Database auto-seed skipped (%s). Run 'alembic upgrade head' and 'python -m app.seed'.",
                type(exc).__name__,
            )
    elif status["configured"]:
        logger.warning("Database is unreachable at startup; serving bundled scheme data until it recovers.")
    yield
    dispose_engine()


app = FastAPI(
    title="JanSahayak AI — Multilingual Government Schemes & Universal Assistant",
    version="1.1.0",
    description="Conversational AI with multilingual voice, semantic search, eligibility quiz, OCR document analysis, and universal Gemini AI mode.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/", include_in_schema=False)
async def serve_index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/health")
async def health() -> dict:
    settings = get_settings()
    provider = settings.active_provider
    model = None
    if provider == "gemini":
        model = settings.gemini_model
    elif provider == "openai":
        model = settings.openai_model
    elif provider == "openrouter":
        model = settings.openrouter_model
    database = database_status()
    return {
        "status": "ok",
        "ai_configured": provider is not None,
        "active_provider": provider,
        "model": model,
        "database_configured": database["configured"],
        "database_connected": database["connected"],
    }


@app.get("/api/languages")
async def get_languages() -> dict:
    return {"languages": SUPPORTED_LANGUAGES}


@app.get("/api/life-events")
async def get_life_events() -> dict:
    return {"life_events": list_life_events()}


@app.get("/api/schemes")
async def get_schemes(
    category: str | None = Query(default=None),
    q: str | None = Query(default=None),
    life_event: str | None = Query(default=None),
    semantic: bool = Query(default=False),
) -> dict:
    if semantic and q:
        schemes, search_mode = await semantic_search_schemes(query=q, category=category)
        if life_event:
            ev = life_event.strip().lower()
            schemes = [s for s in schemes if ev in [e.lower() for e in s.get("life_events", [])]]
    else:
        schemes = search_schemes(category=category, query=q, life_event=life_event)
        search_mode = "life-event" if life_event and not q else ("keyword-multilingual" if q else "catalog")
    return {
        "total": len(schemes),
        "search_mode": search_mode,
        "categories": list_categories(),
        "schemes": schemes,
    }


@app.get("/api/schemes/{scheme_id}")
async def get_scheme(scheme_id: str) -> dict:
    scheme = get_scheme_by_id(scheme_id)
    if not scheme:
        raise HTTPException(status_code=404, detail="Scheme not found")
    return scheme


@app.post("/api/chat", response_model=ChatResponse)
async def chat(request: ChatRequest) -> ChatResponse:
    relevant = find_relevant_schemes(request.message, profile=request.profile, limit=5)
    try:
        result = await generate_chat_reply(
            user_message=request.message,
            language=request.language,
            history=request.history,
            profile=request.profile,
            relevant_schemes=relevant,
            mode=request.mode,
        )
    except AIConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except AIProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    recommended_schemes = [
        s for sid in result["recommended_scheme_ids"] if (s := get_scheme_by_id(sid)) is not None
    ]

    return ChatResponse(
        reply=result["reply"],
        language=result["language"],
        provider=result["provider"],
        mode=result.get("mode", request.mode),
        recommended_schemes=recommended_schemes,
        follow_up_questions=result["follow_up_questions"],
    )


@app.post("/api/eligibility", response_model=EligibilityResponse)
async def check_eligibility(request: EligibilityRequest) -> EligibilityResponse:
    scheme = get_scheme_by_id(request.scheme_id)
    if not scheme:
        raise HTTPException(status_code=404, detail="Scheme not found")

    likely_eligible, reasons, conditions, needs_verification = evaluate_detailed_eligibility(scheme, request.profile)
    ai_explanation = await generate_eligibility_explanation(
        scheme=scheme,
        profile=request.profile,
        likely_eligible=likely_eligible,
        reasons=reasons,
        language=request.language,
    )

    return EligibilityResponse(
        scheme_id=scheme["id"],
        scheme_name=scheme["name"],
        likely_eligible=likely_eligible,
        reasons=reasons,
        conditions=conditions,
        needs_verification=needs_verification,
        next_steps=scheme.get("application_process", []),
        ai_explanation=ai_explanation,
    )


@app.post("/api/quiz", response_model=QuizResponse)
async def eligibility_quiz(request: QuizRequest) -> QuizResponse:
    matches = run_eligibility_quiz(request.profile, goals=request.goals)
    ai_summary = await generate_quiz_summary(request.profile, matches, request.language)
    return QuizResponse(matches=matches, ai_summary=ai_summary)


@app.post("/api/documents/analyze")
async def analyze_document(
    language: str = Form(default="auto"),
    raw_text: str = Form(default=""),
    file: UploadFile | None = File(default=None),
) -> dict:
    file_bytes: bytes | None = None
    mime_type: str | None = None

    if file is not None:
        file_bytes = await file.read()
        if len(file_bytes) > 8 * 1024 * 1024:
            raise HTTPException(status_code=413, detail="File too large (max 8 MB).")
        mime_type = file.content_type or "application/octet-stream"
        if mime_type.startswith("text/") and not raw_text:
            raw_text = file_bytes.decode("utf-8", errors="ignore")
            file_bytes = None

    if not file_bytes and not raw_text.strip():
        raise HTTPException(status_code=400, detail="Upload an image/PDF or paste document text.")

    try:
        return await analyze_document_ocr(
            file_bytes=file_bytes,
            mime_type=mime_type,
            raw_text=raw_text.strip() or None,
            language=language,
        )
    except AIConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except AIProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/api/form-assist", response_model=FormAssistResponse)
async def form_assist(request: FormAssistRequest) -> FormAssistResponse:
    scheme = get_scheme_by_id(request.scheme_id)
    if not scheme:
        raise HTTPException(status_code=404, detail="Scheme not found")

    avail = {d.lower() for d in request.available_documents}
    checklist = []
    for doc in scheme.get("documents_required", []):
        doc_lower = doc.lower()
        have_it = any(a in doc_lower or doc_lower in a for a in avail)
        checklist.append({"document": doc, "ready": have_it})

    prefilled, form_guide = await generate_form_assistance(
        scheme=scheme,
        profile=request.profile,
        extracted_fields=request.extracted_fields,
        available_documents=request.available_documents,
        language=request.language,
    )

    return FormAssistResponse(
        scheme_id=scheme["id"],
        scheme_name=scheme["name"],
        document_checklist=checklist,
        form_guide=form_guide,
        prefilled_summary=prefilled,
    )
