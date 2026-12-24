"""Safe helpers for reading uploaded PDF documents.

Text-based PDFs are read directly. Scanned/image-only PDFs are rasterised to PNG
pages so vision-capable AI providers (OpenRouter, OpenAI) can analyse them just
like an uploaded photo.
"""

from __future__ import annotations

import io
import logging

logger = logging.getLogger(__name__)

MAX_PDF_TEXT_PAGES = 30
MAX_PDF_IMAGE_PAGES = 3
PDF_RENDER_DPI = 144
PDF_MAX_IMAGE_SIDE = 1800
MIN_EXTRACTED_TEXT_CHARS = 24


class DocumentProcessingError(ValueError):
    """Raised when an uploaded file cannot be read (safe to show to the user)."""


def _open_pdf_reader(data: bytes):
    from pypdf import PdfReader

    if not data.lstrip()[:5].startswith(b"%PDF-"):
        raise DocumentProcessingError("This file is not a valid PDF document.")

    try:
        reader = PdfReader(io.BytesIO(data))
    except Exception:
        raise DocumentProcessingError("Could not read this PDF. It may be corrupted or incomplete.") from None

    if reader.is_encrypted:
        try:
            unlocked = reader.decrypt("")
        except Exception:
            unlocked = 0
        if not unlocked:
            raise DocumentProcessingError(
                "This PDF is password-protected. Remove the password or upload clear images of its pages."
            )
    return reader


def extract_pdf_text(data: bytes, max_chars: int = 16000) -> str:
    """Extract embedded text from a PDF. Returns '' for scanned/image-only PDFs.

    Raises DocumentProcessingError for corrupt, non-PDF, or password-protected files.
    """
    reader = _open_pdf_reader(data)
    chunks: list[str] = []
    total = 0
    try:
        page_count = min(len(reader.pages), MAX_PDF_TEXT_PAGES)
        for index in range(page_count):
            try:
                text = reader.pages[index].extract_text() or ""
            except Exception:
                logger.info("Skipping unreadable PDF page %s during text extraction.", index + 1)
                continue
            text = text.strip()
            if not text:
                continue
            chunks.append(text)
            total += len(text)
            if total >= max_chars:
                break
    except Exception:
        raise DocumentProcessingError("Could not read this PDF. It may be corrupted or incomplete.") from None

    return "\n\n".join(chunks)[:max_chars].strip()


def render_pdf_pages_to_png(
    data: bytes,
    max_pages: int = MAX_PDF_IMAGE_PAGES,
    dpi: int = PDF_RENDER_DPI,
) -> list[bytes]:
    """Rasterise the first pages of a PDF to PNG bytes for vision-based OCR.

    Returns [] when optional PDF rendering support is unavailable.
    """
    fitz = None
    try:
        import pymupdf as fitz  # type: ignore[no-redef]
    except ImportError:
        try:
            import fitz  # type: ignore[no-redef]
        except ImportError:
            logger.warning("PyMuPDF is not installed; scanned PDF pages cannot be rendered.")
            return []

    if not data.lstrip()[:5].startswith(b"%PDF-"):
        raise DocumentProcessingError("This file is not a valid PDF document.")

    try:
        doc = fitz.open(stream=data, filetype="pdf")
    except Exception:
        raise DocumentProcessingError("Could not read this PDF. It may be corrupted or incomplete.") from None

    images: list[bytes] = []
    try:
        if bool(getattr(doc, "needs_pass", False)):
            raise DocumentProcessingError(
                "This PDF is password-protected. Remove the password or upload clear images of its pages."
            )
        for index in range(min(int(doc.page_count), max_pages)):
            try:
                page = doc.load_page(index)
                zoom = dpi / 72.0
                longest = max(page.rect.width, page.rect.height) * zoom
                if longest > PDF_MAX_IMAGE_SIDE:
                    zoom *= PDF_MAX_IMAGE_SIDE / longest
                pixmap = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
                images.append(pixmap.tobytes("png"))
            except DocumentProcessingError:
                raise
            except Exception:
                logger.info("Skipping PDF page %s during rasterisation.", index + 1)
                continue
    finally:
        try:
            doc.close()
        except Exception:
            pass

    if not images:
        raise DocumentProcessingError(
            "Could not render any pages from this PDF. Try uploading clear PNG/JPG images of the document."
        )
    return images
