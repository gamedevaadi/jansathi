from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.ai_engine import AIProviderError, generate_chat_reply
from app.config import Settings
from app.schemes_store import get_scheme_by_id

pytestmark = pytest.mark.usefixtures("authenticated_app")

client = TestClient(app)


def test_health_endpoint():
    resp = client.get("/api/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert "ai_configured" in data


def test_languages_endpoint():
    resp = client.get("/api/languages")
    assert resp.status_code == 200
    langs = resp.json()["languages"]
    codes = {lang["code"] for lang in langs}
    assert {"auto", "en", "hi", "ta", "bn", "mr", "te"}.issubset(codes)


def test_schemes_search_and_semantic_fallback():
    resp = client.get("/api/schemes?q=किसान&semantic=true")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] >= 1
    assert any(s["id"] == "pm-kisan" for s in data["schemes"])

    detail = client.get("/api/schemes/pm-kisan")
    assert detail.status_code == 200
    scheme = detail.json()
    assert scheme["short_name"] == "PM-KISAN"
    assert "deadlines" in scheme
    assert "status_check" in scheme and "url" in scheme["status_check"]
    assert "if_rejected" in scheme
    assert len(scheme["form_fields_needed"]) >= 1


def test_life_events_discovery():
    resp = client.get("/api/life-events")
    assert resp.status_code == 200
    events = resp.json()["life_events"]
    assert any(e["id"] == "starting_college" and e["scheme_count"] >= 1 for e in events)

    college_resp = client.get("/api/schemes?life_event=starting_college")
    assert college_resp.status_code == 200
    ids = {s["id"] for s in college_resp.json()["schemes"]}
    assert "national-scholarship-portal" in ids


def test_eligibility_check_without_ai():
    with patch("app.main.generate_eligibility_explanation", new=AsyncMock(return_value=None)):
        resp = client.post(
            "/api/eligibility",
            json={
                "scheme_id": "pm-kisan",
                "profile": {"age": 35, "occupation": "farmer"},
                "language": "en",
            },
        )
    assert resp.status_code == 200
    data = resp.json()
    assert data["likely_eligible"] is True
    assert len(data["conditions"]) >= 2
    assert any(c["status"] == "met" for c in data["conditions"])
    assert any(c["status"] == "needs_verification" for c in data["conditions"])
    assert len(data["needs_verification"]) >= 1
    assert len(data["next_steps"]) > 0


def test_interactive_quiz_endpoint():
    with patch("app.main.generate_quiz_summary", new=AsyncMock(return_value="Top schemes found for you.")):
        resp = client.post(
            "/api/quiz",
            json={
                "profile": {
                    "age": 30,
                    "occupation": "farmer",
                    "location_type": "rural",
                    "annual_income_inr": 150000,
                },
                "goals": ["agriculture income"],
                "language": "en",
            },
        )
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["matches"]) >= 1
    assert data["matches"][0]["scheme"]["id"] == "pm-kisan"
    assert data["ai_summary"] == "Top schemes found for you."


def test_ocr_document_analyze_mocked():
    mocked_ocr = {
        "document_type": "Income Certificate",
        "extracted_fields": {"annual_income_inr": "180000", "state": "Maharashtra"},
        "summary": "Valid income certificate showing annual income ₹1,80,000.",
        "verification_tips": ["Ensure Tehsildar signature is visible."],
        "matching_schemes": [],
    }
    with patch("app.main.analyze_document_ocr", new=AsyncMock(return_value=mocked_ocr)):
        resp = client.post(
            "/api/documents/analyze",
            data={"language": "en", "raw_text": "Annual Income: Rs 1,80,000"},
        )
    assert resp.status_code == 200
    data = resp.json()
    assert data["document_type"] == "Income Certificate"
    assert data["extracted_fields"]["annual_income_inr"] == "180000"


def test_form_assist_endpoint():
    with patch("app.main.generate_form_assistance", new=AsyncMock(return_value=({"age": "28"}, "Step 1: Open portal."))):
        resp = client.post(
            "/api/form-assist",
            json={
                "scheme_id": "pm-kisan",
                "profile": {"age": 28, "occupation": "farmer"},
                "available_documents": ["Aadhaar Card"],
                "language": "en",
            },
        )
    assert resp.status_code == 200
    data = resp.json()
    assert data["scheme_id"] == "pm-kisan"
    aadhaar_item = next(i for i in data["document_checklist"] if "Aadhaar" in i["document"])
    assert aadhaar_item["ready"] is True
    assert data["form_guide"] == "Step 1: Open portal."


def test_chat_requires_api_key_when_unconfigured():
    with patch("app.ai_engine.get_settings") as mock_settings:
        mock_settings.return_value.active_provider = None
        resp = client.post(
            "/api/chat",
            json={"message": "What schemes exist for farmers?", "language": "en"},
        )
    assert resp.status_code == 503
    assert "GEMINI_API_KEY" in resp.json()["detail"]


def test_universal_chat_mode_with_mocked_ai():
    mocked_reply = {
        "reply": "Here is a polite application letter to your Gram Panchayat.",
        "language": "en",
        "provider": "gemini",
        "mode": "universal",
        "recommended_scheme_ids": ["pm-awas-yojana-gramin"],
        "follow_up_questions": ["Should I translate this into Hindi?"],
    }
    with patch("app.main.generate_chat_reply", new=AsyncMock(return_value=mocked_reply)):
        resp = client.post(
            "/api/chat",
            json={
                "message": "Draft a letter to my Gram Panchayat for housing help",
                "language": "en",
                "mode": "universal",
            },
        )
    assert resp.status_code == 200
    data = resp.json()
    assert data["mode"] == "universal"
    assert data["recommended_schemes"][0]["id"] == "pm-awas-yojana-gramin"


def test_openrouter_provider_config():
    from app.config import Settings

    s = Settings(
        ai_provider="openrouter",
        gemini_api_key="",
        gemini_model="gemini-2.5-flash",
        openai_api_key="",
        openai_model="gpt-4o-mini",
        openrouter_api_key="sk-or-v1-test",
        openrouter_model="google/gemini-2.5-flash",
    )
    assert s.active_provider == "openrouter"
    with patch("app.main.get_settings", return_value=s):
        resp = client.get("/api/health")
    assert resp.status_code == 200
    assert resp.json()["active_provider"] == "openrouter"
    assert resp.json()["model"] == "google/gemini-2.5-flash"


def test_chat_falls_back_to_catalog_when_provider_fails():
    settings = Settings(
        ai_provider="openrouter",
        gemini_api_key="",
        gemini_model="gemini-2.5-flash",
        openai_api_key="",
        openai_model="gpt-4o-mini",
        openrouter_api_key="invalid-test-key",
        openrouter_model="openrouter/auto",
    )
    scheme = get_scheme_by_id("pm-kisan")
    with (
        patch("app.ai_engine.get_settings", return_value=settings),
        patch(
            "app.ai_engine._call_provider_text",
            new=AsyncMock(side_effect=AIProviderError("User not found")),
        ),
    ):
        result = asyncio.run(
            generate_chat_reply(
                user_message="Schemes for farmers",
                language="en",
                history=[],
                profile=None,
                relevant_schemes=[scheme],
            )
        )

    assert result["provider"] == "fallback"
    assert "PM-KISAN" in result["reply"]
    assert result["recommended_scheme_ids"] == ["pm-kisan"]
