from __future__ import annotations

import base64
import json
import re
from typing import Any

import httpx

from .config import LANGUAGE_MAP, Settings, get_settings
from .models import ChatMessage, UserProfile
from .pdf_utils import (
    MIN_EXTRACTED_TEXT_CHARS,
    DocumentProcessingError,
    extract_pdf_text,
    render_pdf_pages_to_png,
)
from .schemes_store import (
    cosine_similarity,
    get_scheme_by_id,
    load_schemes,
    search_schemes,
)


class AIConfigurationError(Exception):
    """Raised when no AI API key is configured."""


class AIProviderError(Exception):
    """Raised when the upstream AI API fails."""


_EMBEDDING_CACHE: dict[str, list[float]] = {}


def _build_scheme_context(relevant_schemes: list[dict[str, Any]]) -> str:
    all_schemes = load_schemes()
    compact_index = [
        {"id": s["id"], "name": s["name"], "category": s["category"], "summary": s["summary"]}
        for s in all_schemes
    ]
    detailed = [
        {
            "id": s["id"],
            "name": s["name"],
            "ministry": s["ministry"],
            "category": s["category"],
            "benefits": s["benefits"],
            "eligibility": s["eligibility"]["criteria_text"],
            "documents_required": s["documents_required"],
            "application_process": s["application_process"],
            "official_url": s["official_url"],
        }
        for s in relevant_schemes
    ]
    return json.dumps(
        {
            "detailed_relevant_schemes": detailed,
            "all_available_schemes_index": compact_index,
        },
        ensure_ascii=False,
    )


def _target_language_instruction(language_code: str) -> str:
    if not language_code or language_code == "auto":
        return (
            "Detect the language of the user's latest message (including transliterated Indian languages "
            "or native scripts like Hindi, Bengali, Marathi, Tamil, Telugu, Gujarati, Kannada, Malayalam, "
            "Punjabi, Odia, Urdu, or English) and reply in that SAME language."
        )
    lang = LANGUAGE_MAP.get(language_code)
    if lang:
        return f"Reply strictly in {lang['name']} ({lang['native_name']})."
    return f"Reply in the language matching code '{language_code}'."


def _parse_json_response(raw_text: str) -> dict[str, Any]:
    text = raw_text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if fence_match:
        text = fence_match.group(1)
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass
    return {
        "reply": raw_text.strip(),
        "language": "en",
        "recommended_scheme_ids": [],
        "follow_up_questions": [],
    }


async def _call_gemini(
    settings: Settings,
    system_prompt: str,
    contents: list[dict[str, Any]],
    json_mode: bool = True,
) -> str:
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{settings.gemini_model}:generateContent?key={settings.gemini_api_key}"
    )
    gen_config: dict[str, Any] = {"temperature": 0.3}
    if json_mode:
        gen_config["responseMimeType"] = "application/json"

    payload = {
        "system_instruction": {"parts": [{"text": system_prompt}]},
        "contents": contents,
        "generationConfig": gen_config,
    }

    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.post(url, json=payload)
        if resp.status_code >= 400:
            raise AIProviderError(f"Gemini API error ({resp.status_code}): {resp.text[:300]}")
        data = resp.json()

    try:
        return data["candidates"][0]["content"]["parts"][0]["text"]
    except (KeyError, IndexError) as exc:
        raise AIProviderError(f"Unexpected Gemini response format: {data}") from exc


async def _call_openai_compatible(
    url: str,
    api_key: str,
    model: str,
    provider_label: str,
    system_prompt: str,
    messages: list[dict[str, Any]],
    json_mode: bool = True,
    extra_headers: dict[str, str] | None = None,
) -> str:
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    if extra_headers:
        headers.update(extra_headers)
    openai_messages = [{"role": "system", "content": system_prompt}, *messages]
    payload: dict[str, Any] = {
        "model": model,
        "messages": openai_messages,
        "temperature": 0.3,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}

    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.post(url, headers=headers, json=payload)
        if resp.status_code >= 400:
            raise AIProviderError(f"{provider_label} API error ({resp.status_code}): {resp.text[:300]}")
        data = resp.json()

    try:
        return data["choices"][0]["message"]["content"]
    except (KeyError, IndexError) as exc:
        raise AIProviderError(f"Unexpected {provider_label} response format: {data}") from exc


async def _call_provider_text(
    settings: Settings,
    provider: str,
    system_prompt: str,
    messages: list[dict[str, Any]],
    json_mode: bool = True,
) -> str:
    if provider == "gemini":
        contents = [
            {
                "role": "model" if m["role"] == "assistant" else "user",
                "parts": [{"text": m["content"]}] if isinstance(m["content"], str) else m["content"],
            }
            for m in messages
        ]
        return await _call_gemini(settings, system_prompt, contents, json_mode=json_mode)
    if provider == "openrouter":
        return await _call_openai_compatible(
            url="https://openrouter.ai/api/v1/chat/completions",
            api_key=settings.openrouter_api_key,
            model=settings.openrouter_model,
            provider_label="OpenRouter",
            system_prompt=system_prompt,
            messages=messages,
            json_mode=json_mode,
            extra_headers={"X-Title": "JanSathi AI"},
        )
    return await _call_openai_compatible(
        url="https://api.openai.com/v1/chat/completions",
        api_key=settings.openai_api_key,
        model=settings.openai_model,
        provider_label="OpenAI",
        system_prompt=system_prompt,
        messages=messages,
        json_mode=json_mode,
    )


async def _embed_texts(settings: Settings, texts: list[str]) -> list[list[float]] | None:
    """Compute embeddings via Gemini or OpenAI; returns None if unavailable."""
    provider = settings.active_provider
    if provider not in ("gemini", "openai") or not texts:
        return None
    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            if provider == "gemini":
                url = (
                    "https://generativelanguage.googleapis.com/v1beta/models/"
                    f"text-embedding-004:batchEmbedContents?key={settings.gemini_api_key}"
                )
                requests_payload = [
                    {
                        "model": "models/text-embedding-004",
                        "content": {"parts": [{"text": t}]},
                    }
                    for t in texts
                ]
                resp = await client.post(url, json={"requests": requests_payload})
                if resp.status_code >= 400:
                    return None
                data = resp.json()
                return [item["values"] for item in data.get("embeddings", [])]
            else:
                url = "https://api.openai.com/v1/embeddings"
                headers = {"Authorization": f"Bearer {settings.openai_api_key}"}
                resp = await client.post(
                    url,
                    headers=headers,
                    json={"model": "text-embedding-3-small", "input": texts},
                )
                if resp.status_code >= 400:
                    return None
                data = resp.json()
                return [item["embedding"] for item in data.get("data", [])]
    except Exception:
        return None


async def semantic_search_schemes(
    query: str,
    category: str | None = None,
    limit: int = 8,
) -> tuple[list[dict[str, Any]], str]:
    """Perform semantic search using embeddings with multilingual keyword fallback."""
    schemes = load_schemes()
    cat = (category or "").strip().lower()
    candidates = [s for s in schemes if not cat or cat == "all" or s["category"].lower() == cat]
    if not query.strip():
        return candidates, "catalog"

    settings = get_settings()
    provider = settings.active_provider
    if provider:
        missing = [s for s in candidates if f"{provider}:{s['id']}" not in _EMBEDDING_CACHE]
        if missing:
            texts = [
                f"{s['name']} | {s['category']} | {s['summary']} | {' '.join(s.get('tags', []))}"
                for s in missing
            ]
            vecs = await _embed_texts(settings, texts)
            if vecs and len(vecs) == len(missing):
                for s, vec in zip(missing, vecs):
                    _EMBEDDING_CACHE[f"{provider}:{s['id']}"] = vec

        q_vecs = await _embed_texts(settings, [query])
        if q_vecs and len(q_vecs) == 1:
            q_vec = q_vecs[0]
            scored = []
            for s in candidates:
                s_vec = _EMBEDDING_CACHE.get(f"{provider}:{s['id']}")
                if s_vec:
                    sim = cosine_similarity(q_vec, s_vec)
                    scored.append((sim, s))
            if scored:
                scored.sort(key=lambda item: item[0], reverse=True)
                filtered = [s for sim, s in scored if sim >= 0.25][:limit]
                if filtered:
                    return filtered, f"semantic-{provider}"

    return search_schemes(category=category, query=query)[:limit], "keyword-multilingual"


async def generate_chat_reply(
    user_message: str,
    language: str,
    history: list[ChatMessage],
    profile: UserProfile | None,
    relevant_schemes: list[dict[str, Any]],
    mode: str = "schemes",
) -> dict[str, Any]:
    settings = get_settings()
    provider = settings.active_provider
    if not provider:
        raise AIConfigurationError(
            "No AI API key configured. Add GEMINI_API_KEY, OPENAI_API_KEY, or OPENROUTER_API_KEY to .env and retry."
        )

    profile_text = json.dumps(profile.model_dump(exclude_none=True), ensure_ascii=False) if profile else "{}"
    scheme_context = _build_scheme_context(relevant_schemes)
    lang_instruction = _target_language_instruction(language)

    if mode == "universal":
        system_prompt = f"""You are JanSahayak Universal AI, a versatile, friendly, multilingual AI assistant powered by {provider.upper()}.
Your capabilities:
1. Answer any question clearly — civic services, government procedures, drafting formal letters/applications, translating notices, financial/education advice, or general knowledge.
2. When the user's question relates to Indian government welfare or citizen schemes, also reference relevant schemes from the catalog below.
3. {lang_instruction}
4. Use clean Markdown formatting with short bullet points.

User Profile (if provided): {profile_text}
Scheme Knowledge Base (for reference when relevant):
{scheme_context}

Return a valid JSON object:
{{
  "reply": "Markdown-formatted helpful answer in the user's language",
  "language": "2-letter ISO code of the reply language (e.g., en, hi, ta, bn, mr, te)",
  "recommended_scheme_ids": ["optional matching scheme ids from catalog, or empty list"],
  "follow_up_questions": ["2-3 short helpful follow-up questions in the user's language"]
}}"""
    else:
        system_prompt = f"""You are JanSahayak AI, a helpful, trustworthy Indian Government Schemes & Citizen Services Assistant.
Your mission:
1. Help citizens discover relevant government schemes based on their needs and profile.
2. Explain eligibility requirements, benefits, required documents, and step-by-step application procedures in simple, clear language.
3. {lang_instruction}
4. Ground your recommendations in the provided scheme catalog JSON. Include official portal URLs when available. If the user asks about a scheme outside the catalog, you may give high-level guidance while advising them to verify on myscheme.gov.in.
5. Keep answers structured with short bullet points so anyone can understand easily.

User Profile (if provided): {profile_text}

Scheme Knowledge Base:
{scheme_context}

Return a valid JSON object with these exact keys:
{{
  "reply": "Markdown-formatted helpful answer in the user's language",
  "language": "2-letter ISO code of the reply language (e.g., en, hi, ta, bn, mr, te)",
  "recommended_scheme_ids": ["list of matching scheme ids from the catalog, e.g. pm-kisan"],
  "follow_up_questions": ["2-3 short helpful follow-up questions in the user's language"]
}}"""

    messages = [{"role": m.role, "content": m.content} for m in history[-10:]]
    messages.append({"role": "user", "content": user_message})
    try:
        raw = await _call_provider_text(settings, provider, system_prompt, messages)
    except AIProviderError:
        scheme_lines = []
        for scheme in relevant_schemes[:5]:
            name = scheme.get("name") or scheme.get("short_name") or scheme.get("id", "Scheme")
            summary = scheme.get("summary")
            official_url = scheme.get("official_url")
            line = f"- **{name}**"
            if summary:
                line += f": {summary}"
            if official_url:
                line += f" — [Official information]({official_url})"
            scheme_lines.append(line)

        if scheme_lines:
            reply = (
                "The AI provider is currently unavailable. Here are the closest matches from the local scheme catalog:\n\n"
                + "\n".join(scheme_lines)
            )
        else:
            reply = (
                "The AI provider is currently unavailable, and no close local scheme match was found. "
                "Please verify current options on https://www.myscheme.gov.in/"
            )
        return {
            "reply": reply,
            "language": language if language != "auto" else "en",
            "provider": "fallback",
            "mode": mode,
            "recommended_scheme_ids": [
                sid for scheme in relevant_schemes
                if (sid := scheme.get("id")) and get_scheme_by_id(sid)
            ],
            "follow_up_questions": ["What state do you live in?", "What is your main need?", "What documents do you have?"],
        }

    parsed = _parse_json_response(raw)
    valid_ids = [
        sid for sid in parsed.get("recommended_scheme_ids", []) if isinstance(sid, str) and get_scheme_by_id(sid)
    ]
    return {
        "reply": parsed.get("reply", ""),
        "language": parsed.get("language", language if language != "auto" else "en"),
        "provider": provider,
        "mode": mode,
        "recommended_scheme_ids": valid_ids,
        "follow_up_questions": [
            str(q) for q in parsed.get("follow_up_questions", [])[:3] if isinstance(q, str)
        ],
    }


async def generate_eligibility_explanation(
    scheme: dict[str, Any],
    profile: UserProfile,
    likely_eligible: bool,
    reasons: list[str],
    language: str,
) -> str | None:
    settings = get_settings()
    provider = settings.active_provider
    if not provider:
        return None

    lang_instruction = _target_language_instruction(language)
    system_prompt = f"""You are JanSahayak AI. Explain clearly in simple words why a citizen is or isn't likely eligible for the scheme below, and what documents/steps they should take next.
{lang_instruction}
Return JSON: {{"reply": "short 3-5 sentence explanation in markdown"}}"""

    user_prompt = json.dumps(
        {
            "scheme_name": scheme["name"],
            "eligibility_rules": scheme["eligibility"]["criteria_text"],
            "documents_required": scheme["documents_required"],
            "citizen_profile": profile.model_dump(exclude_none=True),
            "preliminary_check": {
                "likely_eligible": likely_eligible,
                "reasons": reasons,
            },
        },
        ensure_ascii=False,
    )

    try:
        raw = await _call_provider_text(settings, provider, system_prompt, [{"role": "user", "content": user_prompt}])
        return _parse_json_response(raw).get("reply")
    except Exception:
        return None


async def generate_quiz_summary(
    profile: UserProfile,
    matches: list[dict[str, Any]],
    language: str,
) -> str | None:
    settings = get_settings()
    provider = settings.active_provider
    if not provider or not matches:
        return None

    lang_instruction = _target_language_instruction(language)
    system_prompt = f"""You are JanSahayak AI. Summarize these top matched government schemes for the citizen in 3-4 encouraging, easy-to-understand sentences.
{lang_instruction}
Return JSON: {{"reply": "concise summary in markdown"}}"""

    payload = {
        "profile": profile.model_dump(exclude_none=True),
        "top_matches": [
            {
                "name": m["scheme"]["name"],
                "match_score": m["match_score"],
                "reasons": m["reasons"],
            }
            for m in matches[:4]
        ],
    }
    try:
        text = json.dumps(payload, ensure_ascii=False)
        raw = await _call_provider_text(settings, provider, system_prompt, [{"role": "user", "content": text}])
        return _parse_json_response(raw).get("reply")
    except Exception:
        return None


async def analyze_document_ocr(
    file_bytes: bytes | None,
    mime_type: str | None,
    raw_text: str | None,
    language: str,
) -> dict[str, Any]:
    """Extract structured citizen details from an uploaded document image/PDF or text."""
    settings = get_settings()
    provider = settings.active_provider
    if not provider:
        raise AIConfigurationError(
            "No AI API key configured. Add GEMINI_API_KEY, OPENAI_API_KEY, or OPENROUTER_API_KEY to ai/.env to use OCR Document Analysis."
        )

    lang_instruction = _target_language_instruction(language)
    all_schemes = [
        {"id": s["id"], "name": s["short_name"], "documents_required": s["documents_required"]}
        for s in load_schemes()
    ]

    system_prompt = f"""You are JanSahayak OCR & Document Assistant.
Analyze the citizen's uploaded document (image, PDF, or text).
1. Identify the document type (e.g., Aadhaar Card, Income Certificate, Ration Card, Land Record, Bank Passbook, Birth Certificate, PAN Card, Caste Certificate, Other).
2. Extract helpful non-sensitive fields for filling government scheme forms (e.g., full_name, age, gender, annual_income_inr, state, location_type, occupation). Never output full Aadhaar/PAN numbers — mask them (e.g., XXXX-1234).
3. Explain what this document is useful for and check if anything looks incomplete or unclear. {lang_instruction}
4. List scheme IDs from the catalog that require or accept this document.

Catalog: {json.dumps(all_schemes, ensure_ascii=False)}

Return valid JSON:
{{
  "document_type": "string",
  "extracted_fields": {{
    "full_name": "optional string",
    "age": "optional integer or empty",
    "gender": "optional female/male/other",
    "annual_income_inr": "optional integer or empty",
    "state": "optional string",
    "location_type": "optional rural/urban",
    "occupation": "optional string"
  }},
  "summary": "Plain-language explanation in the target language",
  "verification_tips": ["1-3 helpful tips about validity or attestation"],
  "matching_scheme_ids": ["list of scheme ids"]
}}"""

    # Normalise uploads into text and/or images that every provider can consume.
    # - Text-based PDFs: extract embedded text (works with OpenRouter/OpenAI/Gemini).
    # - Scanned PDFs on OpenRouter/OpenAI: rasterise the first pages and send them as
    #   images for vision OCR instead of rejecting the upload.
    # - Gemini: PDFs and images are sent natively as inlineData as before.
    document_text = (raw_text or "").strip()
    inline_file: tuple[str, bytes] | None = None
    inline_images: list[tuple[str, bytes]] = []
    max_text_chars = 16000

    if file_bytes and mime_type:
        if mime_type == "application/pdf":
            if provider == "gemini":
                inline_file = (mime_type, file_bytes)
            else:
                pdf_text = extract_pdf_text(file_bytes)
                if pdf_text:
                    document_text = (
                        f"{document_text}\n\n{pdf_text}".strip()[:max_text_chars]
                        if document_text
                        else pdf_text[:max_text_chars]
                    )
                if len(pdf_text) < MIN_EXTRACTED_TEXT_CHARS:
                    try:
                        pages = render_pdf_pages_to_png(file_bytes)
                    except DocumentProcessingError:
                        # If the citizen also pasted usable text, fall back to it.
                        if len(document_text) < MIN_EXTRACTED_TEXT_CHARS:
                            raise
                        pages = []
                    inline_images = [("image/png", page) for page in pages]
        elif mime_type in {"image/png", "image/jpeg", "image/jpg", "image/webp", "image/gif"}:
            if provider == "gemini":
                inline_file = (mime_type, file_bytes)
            else:
                inline_images = [(mime_type, file_bytes)]
        else:
            raise DocumentProcessingError(
                "Unsupported file type. Upload a PDF or PNG/JPG/WEBP image, or paste the document text."
            )

    if provider == "gemini":
        parts: list[dict[str, Any]] = []
        if inline_file:
            file_mime, file_data = inline_file
            b64 = base64.b64encode(file_data).decode("ascii")
            parts.append({"inlineData": {"mimeType": file_mime, "data": b64}})
        for image_mime, image_bytes in inline_images:
            b64 = base64.b64encode(image_bytes).decode("ascii")
            parts.append({"inlineData": {"mimeType": image_mime, "data": b64}})
        if document_text:
            parts.append({"text": f"Document text:\n{document_text}"})
        if not parts:
            raise DocumentProcessingError("No document content provided.")
        parts.append({"text": "Extract document type, citizen fields, and scheme matches."})
        raw = await _call_gemini(settings, system_prompt, [{"role": "user", "parts": parts}])
    else:
        content_parts: list[dict[str, Any]] = []
        if document_text:
            content_parts.append({"type": "text", "text": f"Document text:\n{document_text}"})
        for image_mime, image_bytes in inline_images:
            b64 = base64.b64encode(image_bytes).decode("ascii")
            content_parts.append(
                {"type": "image_url", "image_url": {"url": f"data:{image_mime};base64,{b64}"}}
            )
        if not content_parts:
            raise DocumentProcessingError("No readable content found in the uploaded document.")
        content_parts.append({"type": "text", "text": "Extract document type, citizen fields, and scheme matches."})
        raw = await _call_provider_text(settings, provider, system_prompt, [{"role": "user", "content": content_parts}])

    parsed = _parse_json_response(raw)
    cleaned_fields = {
        str(k): str(v)
        for k, v in (parsed.get("extracted_fields") or {}).items()
        if v not in (None, "", "null")
    }
    valid_ids = [
        sid for sid in parsed.get("matching_scheme_ids", []) if isinstance(sid, str) and get_scheme_by_id(sid)
    ]
    return {
        "document_type": parsed.get("document_type", "Government Document"),
        "extracted_fields": cleaned_fields,
        "summary": parsed.get("summary", ""),
        "verification_tips": [str(t) for t in parsed.get("verification_tips", [])[:4]],
        "matching_schemes": [
            s for sid in valid_ids if (s := get_scheme_by_id(sid)) is not None
        ],
    }


async def generate_form_assistance(
    scheme: dict[str, Any],
    profile: UserProfile | None,
    extracted_fields: dict[str, str],
    available_documents: list[str],
    language: str,
) -> tuple[dict[str, str], str | None]:
    """Generate a prefilled summary and AI step-by-step form filling guide."""
    prefilled: dict[str, str] = {}
    if profile:
        for k, v in profile.model_dump(exclude_none=True).items():
            if v != "" and v != []:
                prefilled[k] = str(v)
    for k, v in extracted_fields.items():
        if v:
            prefilled[k] = v

    settings = get_settings()
    provider = settings.active_provider
    if not provider:
        return prefilled, None

    lang_instruction = _target_language_instruction(language)
    system_prompt = f"""You are JanSahayak Form Assistant.
Help the citizen fill out the application for {scheme['name']} step by step.
- Tell them exactly what values from their profile/documents go into the form.
- Highlight any missing documents from the required list.
- Keep instructions simple and practical.
{lang_instruction}
Return JSON: {{"reply": "Markdown step-by-step form filling guide"}}"""

    payload = {
        "scheme": {
            "name": scheme["name"],
            "official_url": scheme["official_url"],
            "documents_required": scheme["documents_required"],
            "application_process": scheme["application_process"],
        },
        "citizen_prefilled_data": prefilled,
        "available_documents": available_documents,
    }
    try:
        text = json.dumps(payload, ensure_ascii=False)
        raw = await _call_provider_text(settings, provider, system_prompt, [{"role": "user", "content": text}])
        return prefilled, _parse_json_response(raw).get("reply")
    except Exception:
        return prefilled, None
