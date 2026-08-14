"""
ZUMEN-style AI-OCR service for engineering drawings.

Hybrid approach:
1. Extract embedded text from PDF with PyMuPDF.
2. Render the first page to a PNG image.
3. Send image + extracted text to a vision-capable LLM via OpenRouter
   to produce structured fields: part_number, item_name, material,
   sheet_thickness, customer_name, drawing_date.
"""
import base64
import io
import json
import logging
import os
from typing import Any, Dict, Optional, Tuple

import httpx
import pymupdf

logger = logging.getLogger(__name__)

_API_URL = "https://openrouter.ai/api/v1/chat/completions"
_DEFAULT_MODEL = "google/gemma-4-31b-it:free"

# ZUMEN fields we want to extract
OCR_FIELDS = [
    "part_number",
    "item_name",
    "material",
    "sheet_thickness",
    "customer_name",
    "drawing_date",
]

_SYSTEM_PROMPT = """\
You are an AI-OCR engine for engineering drawings. Given a drawing image and any \
embedded text extracted from it, identify the following fields and return them as a JSON object.

Return ONLY a JSON object with these exact keys and no extra text or markdown:
{
  "part_number": "...",
  "item_name": "...",
  "material": "...",
  "sheet_thickness": "...",
  "customer_name": "...",
  "drawing_date": "...",
  "confidence": {
    "part_number": 0.95,
    "item_name": 0.88,
    "material": 0.92,
    "sheet_thickness": 0.75,
    "customer_name": 0.90,
    "drawing_date": 0.85
  }
}

Rules:
- Use empty string "" if a field is not visible or uncertain.
- Confidence values must be a number between 0.0 and 1.0.
- part_number is often labeled as "Part No", "P/N", "Drawing No", or "Model".
- item_name is often the title block description or "Name".
- material may be "S45C", "SS400", "Aluminum 6061", etc.
- sheet_thickness is a dimension like "t=2.0" or "THK 3.0"; include units if shown.
- customer_name is the company name in the title block.
- drawing_date is the date in the title block; preserve the original format.
"""


def _b64_image_jpeg(jpeg_bytes: bytes) -> str:
    return f"data:image/jpeg;base64,{base64.b64encode(jpeg_bytes).decode('utf-8')}"


def _compress_to_jpeg(png_bytes: bytes, quality: int = 75, max_size: int = 1024) -> bytes:
    """Resize PNG bytes to a JPEG with max dimension capped."""
    from PIL import Image
    img = Image.open(io.BytesIO(png_bytes))
    if img.mode in ("RGBA", "P"):
        img = img.convert("RGB")
    # Cap max dimension to reduce data URL size
    img.thumbnail((max_size, max_size), Image.Resampling.LANCZOS)
    out = io.BytesIO()
    img.save(out, format="JPEG", quality=quality, optimize=True)
    return out.getvalue()


def _extract_pdf_text_and_image(file_bytes: bytes) -> Tuple[str, bytes]:
    """Open a PDF, extract embedded text, and render the first page to a small JPEG."""
    doc = pymupdf.open(stream=file_bytes, filetype="pdf")
    try:
        page = doc[0]
        text = page.get_text()
        # Render page at 96 DPI and cap dimensions to keep data URL small
        mat = pymupdf.Matrix(96 / 72, 96 / 72)
        pix = page.get_pixmap(matrix=mat)
        # Convert to JPEG for smaller data URL
        img_bytes = _compress_to_jpeg(pix.tobytes("png"), quality=75, max_size=1024)
        return text, img_bytes
    finally:
        doc.close()


def _image_to_jpeg_bytes(file_bytes: bytes) -> Tuple[Optional[str], bytes]:
    """Normalize image input (PNG/JPG) to a compressed JPEG. Returns (None, jpeg_bytes)."""
    try:
        from PIL import Image
        img = Image.open(io.BytesIO(file_bytes))
        if img.mode in ("RGBA", "P"):
            img = img.convert("RGB")
        img.thumbnail((1024, 1024), Image.Resampling.LANCZOS)
        out = io.BytesIO()
        img.save(out, format="JPEG", quality=75, optimize=True)
        return None, out.getvalue()
    except Exception:
        return None, file_bytes


def _extract_json(text: str) -> Optional[Dict[str, Any]]:
    """Extract the first valid JSON object from text, stripping markdown fences."""
    import re
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if fenced:
        text = fenced.group(1)
    depth = 0
    start = None
    for i, ch in enumerate(text):
        if ch == "{":
            if start is None:
                start = i
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0 and start is not None:
                candidate = text[start : i + 1]
                try:
                    return json.loads(candidate)
                except json.JSONDecodeError:
                    start = None
                    depth = 0
    return None


def _normalize_ocr_result(raw: Dict[str, Any]) -> Dict[str, Any]:
    """Ensure the LLM result has all required fields and sane confidence."""
    result: Dict[str, Any] = {}
    for field in OCR_FIELDS:
        val = raw.get(field)
        result[field] = str(val).strip() if val else ""

    confidence = raw.get("confidence") or {}
    if not isinstance(confidence, dict):
        confidence = {}
    result["confidence"] = {}
    for field in OCR_FIELDS:
        c = confidence.get(field)
        try:
            c = float(c)
        except (TypeError, ValueError):
            c = 0.5 if result[field] else 0.0
        result["confidence"][field] = max(0.0, min(1.0, c))

    return result


def extract_from_drawing(file_bytes: bytes, filename: str) -> Dict[str, Any]:
    """Run hybrid OCR on a PDF or image drawing and return structured fields."""
    ext = (os.path.splitext(filename)[1] or "").lower()
    is_pdf = ext == ".pdf"

    extracted_text = ""
    image_jpeg_bytes = b""

    if is_pdf:
        try:
            extracted_text, image_jpeg_bytes = _extract_pdf_text_and_image(file_bytes)
        except Exception as exc:
            logger.warning("PDF text/image extraction failed: %s", exc)
    else:
        # Assume image input (png, jpg, jpeg)
        _, image_jpeg_bytes = _image_to_jpeg_bytes(file_bytes)

    # Build prompt with extracted text
    user_text = "Extract the drawing fields from this image."
    if extracted_text and extracted_text.strip():
        user_text += f"\n\nEmbedded text from the PDF:\n{extracted_text.strip()[:3000]}"

    # Call vision LLM
    result = _call_vision_llm(image_jpeg_bytes, user_text)
    if result is None:
        # Fallback: return empty structured result
        result = {field: "" for field in OCR_FIELDS}
        result["confidence"] = {field: 0.0 for field in OCR_FIELDS}

    return _normalize_ocr_result(result)


def _call_vision_llm(image_jpeg_bytes: bytes, user_text: str) -> Optional[Dict[str, Any]]:
    api_key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not api_key:
        logger.warning("OPENROUTER_API_KEY not set — skipping OCR LLM")
        return None

    model = os.environ.get("OPENROUTER_MODEL", _DEFAULT_MODEL)
    max_tokens = int(os.environ.get("OPENROUTER_MAX_TOKENS", "2048"))
    temperature = float(os.environ.get("OPENROUTER_TEMPERATURE", "0.1"))

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "HTTP-Referer": "https://drawsync.local",
        "X-Title": "DrawSync AI-OCR",
    }

    b64 = _b64_image_jpeg(image_jpeg_bytes)
    payload = {
        "model": model,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "messages": [
            {"role": "system", "content": _SYSTEM_PROMPT},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": user_text},
                    {"type": "image_url", "image_url": {"url": b64}},
                ],
            },
        ],
    }

    try:
        with httpx.Client(timeout=60.0) as client:
            resp = client.post(_API_URL, headers=headers, json=payload)

        if resp.status_code != 200:
            logger.warning("OpenRouter OCR returned HTTP %s: %s", resp.status_code, resp.text[:300])
            return None

        data = resp.json()
        content = data["choices"][0]["message"]["content"]
        logger.debug("OpenRouter OCR raw response: %s", content[:500])

        raw = _extract_json(content)
        if raw is None:
            logger.warning("OpenRouter OCR response contained no parseable JSON")
            return None
        return raw

    except httpx.TimeoutException:
        logger.warning("OpenRouter OCR request timed out")
        return None
    except Exception as exc:
        logger.warning("OpenRouter OCR call failed: %s", exc)
        return None


def render_page_thumbnail(file_bytes: bytes, filename: str) -> Optional[bytes]:
    """Return a small JPEG thumbnail of the first page or image."""
    ext = (os.path.splitext(filename)[1] or "").lower()
    try:
        if ext == ".pdf":
            doc = pymupdf.open(stream=file_bytes, filetype="pdf")
            try:
                page = doc[0]
                mat = pymupdf.Matrix(100 / 72, 100 / 72)
                pix = page.get_pixmap(matrix=mat)
                return _compress_to_jpeg(pix.tobytes("png"), quality=60, max_size=400)
            finally:
                doc.close()
        else:
            from PIL import Image
            img = Image.open(io.BytesIO(file_bytes))
            if img.mode in ("RGBA", "P"):
                img = img.convert("RGB")
            img.thumbnail((400, 400))
            out = io.BytesIO()
            img.save(out, format="JPEG", quality=60, optimize=True)
            return out.getvalue()
    except Exception as exc:
        logger.warning("Thumbnail render failed: %s", exc)
        return None
