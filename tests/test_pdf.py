from __future__ import annotations

import asyncio
import io
import json
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from app.ai_engine import analyze_document_ocr
from app.config import Settings
from app.main import app
from app.pdf_utils import DocumentProcessingError, extract_pdf_text, render_pdf_pages_to_png

pytestmark = pytest.mark.usefixtures("authenticated_app")


def make_text_pdf(text: str = "Government of India Income Certificate Annual Income Rs 180000 State Maharashtra") -> bytes:
    """Build a small valid PDF with a real extractable text stream."""
    stream = f"BT /F1 12 Tf 40 760 Td ({text}) Tj ET".encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = []
    for index, body in enumerate(objects, start=1):
        offsets.append(out.tell())
        out.write(f"{index} 0 obj\n".encode() + body + b"\nendobj\n")
    xref = out.tell()
    out.write(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode())
    for offset in offsets:
        out.write(f"{offset:010d} 00000 n \n".encode())
    out.write(f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    return out.getvalue()


def make_vector_only_pdf() -> bytes:
    """Build a PDF page with drawings but no text layer (like a scanned page)."""
    pymupdf = pytest.importorskip("pymupdf")
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.draw_rect(pymupdf.Rect(60, 60, 520, 300), color=(0.1, 0.2, 0.6), fill=(0.9, 0.93, 1.0), width=2)
    page.draw_circle((300, 500), 80, color=(1, 0.4, 0.1), fill=(1, 0.85, 0.7))
    data = doc.tobytes()
    doc.close()
    return data


def openrouter_settings() -> Settings:
    return Settings(
        ai_provider="openrouter",
        gemini_api_key="",
        gemini_model="gemini-2.5-flash",
        openai_api_key="",
        openai_model="gpt-4o-mini",
        openrouter_api_key="test-key",
        openrouter_model="openrouter/auto",
    )


OCR_JSON = json.dumps(
    {
        "document_type": "Income Certificate",
        "extracted_fields": {"annual_income_inr": "180000", "state": "Maharashtra"},
        "summary": "Valid income certificate showing annual income of Rs 1,80,000.",
        "verification_tips": ["Ensure the issuing authority's seal is visible."],
        "matching_scheme_ids": ["pm-kisan"],
    }
)


def test_extract_pdf_text_from_text_pdf():
    pdf = make_text_pdf()
    text = extract_pdf_text(pdf)
    assert "Income Certificate" in text
    assert "180000" in text


def test_vector_pdf_has_no_text_but_renders_to_png():
    pdf = make_vector_only_pdf()
    assert extract_pdf_text(pdf) == ""
    pages = render_pdf_pages_to_png(pdf)
    assert len(pages) == 1
    assert pages[0].startswith(b"\x89PNG\r\n\x1a\n")


def test_extract_pdf_text_rejects_corrupt_and_non_pdf():
    with pytest.raises(DocumentProcessingError):
        extract_pdf_text(b"this is not a pdf")
    with pytest.raises(DocumentProcessingError):
        extract_pdf_text(b"%PDF-1.4 truncated garbage")


def test_pdf_text_sent_to_openrouter_without_gemini():
    pdf = make_text_pdf()
    mock_call = AsyncMock(return_value=OCR_JSON)
    with (
        patch("app.ai_engine.get_settings", return_value=openrouter_settings()),
        patch("app.ai_engine._call_provider_text", new=mock_call),
    ):
        result = asyncio.run(analyze_document_ocr(pdf, "application/pdf", None, "en"))

    assert result["document_type"] == "Income Certificate"
    assert result["extracted_fields"]["annual_income_inr"] == "180000"
    assert [s["id"] for s in result["matching_schemes"]] == ["pm-kisan"]

    messages = mock_call.call_args.args[3]
    content = messages[0]["content"]
    assert isinstance(content, list)
    text_parts = [part["text"] for part in content if part["type"] == "text"]
    assert any("Annual Income Rs 180000" in text for text in text_parts)
    assert not any(part["type"] == "image_url" for part in content)


def test_scanned_pdf_pages_sent_as_images_to_openrouter():
    pdf = make_vector_only_pdf()
    mock_call = AsyncMock(return_value=OCR_JSON)
    with (
        patch("app.ai_engine.get_settings", return_value=openrouter_settings()),
        patch("app.ai_engine._call_provider_text", new=mock_call),
    ):
        result = asyncio.run(analyze_document_ocr(pdf, "application/pdf", None, "en"))

    assert result["document_type"] == "Income Certificate"
    content = mock_call.call_args.args[3][0]["content"]
    image_parts = [part for part in content if part["type"] == "image_url"]
    assert len(image_parts) == 1
    assert image_parts[0]["image_url"]["url"].startswith("data:image/png;base64,")


def test_document_endpoint_accepts_pdf_sent_as_octet_stream():
    pdf = make_text_pdf()
    client = TestClient(app)
    mock_call = AsyncMock(return_value=OCR_JSON)
    with (
        patch("app.ai_engine.get_settings", return_value=openrouter_settings()),
        patch("app.ai_engine._call_provider_text", new=mock_call),
    ):
        resp = client.post(
            "/api/documents/analyze",
            data={"language": "en", "raw_text": ""},
            files={"file": ("income_certificate.pdf", pdf, "application/octet-stream")},
        )
    assert resp.status_code == 200
    data = resp.json()
    assert data["document_type"] == "Income Certificate"
    assert data["extracted_fields"]["annual_income_inr"] == "180000"
    assert data["matching_schemes"][0]["id"] == "pm-kisan"


def test_document_endpoint_reports_bad_pdf_as_400():
    client = TestClient(app)
    with patch("app.ai_engine.get_settings", return_value=openrouter_settings()):
        resp = client.post(
            "/api/documents/analyze",
            data={"language": "en", "raw_text": ""},
            files={"file": ("broken.pdf", b"%PDF-1.4 truncated garbage", "application/pdf")},
        )
    assert resp.status_code == 400
    assert "PDF" in resp.json()["detail"]


def test_document_endpoint_rejects_unsupported_uploads():
    client = TestClient(app)
    resp = client.post(
        "/api/documents/analyze",
        data={"language": "en", "raw_text": ""},
        files={"file": ("notes.exe", b"not a document", "application/octet-stream")},
    )
    assert resp.status_code == 400
    assert "Unsupported file type" in resp.json()["detail"]

    svg = b"<svg xmlns='http://www.w3.org/2000/svg'><script>alert(1)</script></svg>"
    resp = client.post(
        "/api/documents/analyze",
        data={"language": "en", "raw_text": ""},
        files={"file": ("drawing.svg", svg, "image/svg+xml")},
    )
    assert resp.status_code == 400
    assert "Unsupported file type" in resp.json()["detail"]
