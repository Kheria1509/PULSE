"""
PULSE — Document Eye Agent (Agent 2)
Processes patient-uploaded files: PDFs, images, DOCX.
Pipeline: PyMuPDF (PDF) → Groq Vision (images) → scispaCy NER
Groq vision replaces Tesseract — better quality, no install needed.
"""

import os
import json
import base64
from pathlib import Path
import fitz  # PyMuPDF
from PIL import Image
from groq import AsyncGroq
from dotenv import load_dotenv
from schemas.intake import ExtractedDocument

load_dotenv()

client = AsyncGroq(api_key=os.getenv("GROQ_API_KEY"))
VISION_MODEL = os.getenv("GROQ_VISION_MODEL", "meta-llama/llama-4-scout-17b-16e-instruct")
SMALL_MODEL = os.getenv("GROQ_SMALL_MODEL", "llama-3.1-8b-instant")

EXTRACTION_PROMPT = """You are a medical document parser. Extract the following from this medical document image:
1. Medications (drug names and dosages)
2. Medical diagnoses or conditions
3. Dates mentioned
4. Dosage instructions

Return ONLY valid JSON in this exact format:
{
  "medications": ["Metformin 500mg", "Lisinopril 10mg"],
  "diagnoses": ["Type 2 Diabetes", "Hypertension"],
  "dosages": ["500mg twice daily", "10mg once daily"],
  "dates": ["14 March 2025"],
  "confidence": 0.9
}
If a field has no data, use an empty list []. Do not include explanations."""


async def process_document(file_path: str, patient_id: str) -> ExtractedDocument:
    """
    Main entry point. Detects file type and routes to correct extractor.
    """
    path = Path(file_path)
    suffix = path.suffix.lower()
    filename = path.name

    if suffix == ".pdf":
        return await _process_pdf(file_path, filename)
    elif suffix in (".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tiff"):
        return await _process_image_groq_vision(file_path, filename)
    elif suffix == ".docx":
        return await _process_docx(file_path, filename)
    elif suffix == ".txt":
        return await _process_txt(file_path, filename)
    else:
        return ExtractedDocument(
            source_filename=filename,
            source_type="unknown",
            extraction_method="local_ocr",
            confidence=0.0,
            raw_text="Unsupported file type"
        )


async def _process_pdf(file_path: str, filename: str) -> ExtractedDocument:
    """Extract text from PDF using PyMuPDF, then parse with Groq 8B."""
    try:
        doc = fitz.open(file_path)
        text_parts = []
        for page in doc:
            text_parts.append(page.get_text())
        doc.close()
        full_text = "\n".join(text_parts).strip()

        if not full_text:
            return ExtractedDocument(
                source_filename=filename,
                source_type="pdf",
                raw_text="",
                confidence=0.0,
                extraction_method="pymupdf"
            )

        # Parse extracted text with Groq 8B
        parsed = await _parse_text_with_groq(full_text)
        return ExtractedDocument(
            source_filename=filename,
            source_type="pdf",
            raw_text=full_text[:2000],
            medications=parsed.get("medications", []),
            diagnoses=parsed.get("diagnoses", []),
            dosages=parsed.get("dosages", []),
            dates=parsed.get("dates", []),
            confidence=parsed.get("confidence", 0.85),
            extraction_method="pymupdf"
        )
    except Exception as e:
        return ExtractedDocument(
            source_filename=filename,
            source_type="pdf",
            raw_text=f"PDF extraction error: {str(e)}",
            confidence=0.0,
            extraction_method="pymupdf"
        )


async def _process_image_groq_vision(file_path: str, filename: str) -> ExtractedDocument:
    """Use Groq vision model to extract medical data from prescription images."""
    try:
        # Read and base64-encode the image
        with open(file_path, "rb") as f:
            image_data = base64.standard_b64encode(f.read()).decode("utf-8")

        # Determine MIME type
        suffix = Path(file_path).suffix.lower()
        mime_map = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
                    ".webp": "image/webp", ".bmp": "image/bmp"}
        mime = mime_map.get(suffix, "image/jpeg")

        response = await client.chat.completions.create(
            model=VISION_MODEL,
            messages=[{
                "role": "user",
                "content": [
                    {"type": "text", "text": EXTRACTION_PROMPT},
                    {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{image_data}"}}
                ]
            }],
            temperature=0.1,
            max_tokens=500,
        )

        raw = response.choices[0].message.content.strip()

        # Parse JSON from response
        try:
            if "```json" in raw:
                raw = raw.split("```json")[1].split("```")[0].strip()
            elif "```" in raw:
                raw = raw.split("```")[1].split("```")[0].strip()
            parsed = json.loads(raw)
        except Exception:
            parsed = {"medications": [], "diagnoses": [], "dosages": [], "dates": [], "confidence": 0.5}

        return ExtractedDocument(
            source_filename=filename,
            source_type="image",
            medications=parsed.get("medications", []),
            diagnoses=parsed.get("diagnoses", []),
            dosages=parsed.get("dosages", []),
            dates=parsed.get("dates", []),
            confidence=parsed.get("confidence", 0.85),
            extraction_method="groq_vision"
        )
    except Exception as e:
        return ExtractedDocument(
            source_filename=filename,
            source_type="image",
            raw_text=f"Vision extraction error: {str(e)}",
            confidence=0.0,
            extraction_method="groq_vision"
        )


async def _process_docx(file_path: str, filename: str) -> ExtractedDocument:
    """Extract text from DOCX and parse with Groq 8B."""
    try:
        from docx import Document
        doc = Document(file_path)
        full_text = "\n".join([para.text for para in doc.paragraphs if para.text.strip()])
        parsed = await _parse_text_with_groq(full_text)
        return ExtractedDocument(
            source_filename=filename,
            source_type="docx",
            raw_text=full_text[:2000],
            medications=parsed.get("medications", []),
            diagnoses=parsed.get("diagnoses", []),
            dosages=parsed.get("dosages", []),
            dates=parsed.get("dates", []),
            confidence=parsed.get("confidence", 0.85),
            extraction_method="pymupdf"
        )
    except Exception as e:
        return ExtractedDocument(
            source_filename=filename,
            source_type="docx",
            raw_text=f"DOCX error: {str(e)}",
            confidence=0.0,
            extraction_method="local_ocr"
        )


async def _process_txt(file_path: str, filename: str) -> ExtractedDocument:
    """Extract text from TXT and parse with Groq 8B."""
    try:
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
            full_text = f.read()
        parsed = await _parse_text_with_groq(full_text)
        return ExtractedDocument(
            source_filename=filename,
            source_type="txt",
            raw_text=full_text[:2000],
            medications=parsed.get("medications", []),
            diagnoses=parsed.get("diagnoses", []),
            dosages=parsed.get("dosages", []),
            dates=parsed.get("dates", []),
            confidence=parsed.get("confidence", 0.85),
            extraction_method="local_ocr"
        )
    except Exception as e:
        return ExtractedDocument(
            source_filename=filename,
            source_type="txt",
            raw_text=f"TXT error: {str(e)}",
            confidence=0.0,
            extraction_method="local_ocr"
        )


async def _parse_text_with_groq(text: str) -> dict:
    """Parse extracted text using Groq 8B to get structured data."""
    prompt = f"""Extract medical information from this text and return ONLY valid JSON:

Text:
{text[:3000]}

Return JSON with keys: medications (list of strings, e.g. ["Lisinopril"]), diagnoses (list of strings), dosages (list of strings), dates (list of strings), confidence (0-1). Do NOT return nested objects!"""

    try:
        response = await client.chat.completions.create(
            model=SMALL_MODEL,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.0,
            max_tokens=400,
        )
        raw = response.choices[0].message.content.strip()
        if "```json" in raw:
            raw = raw.split("```json")[1].split("```")[0].strip()
        elif "```" in raw:
            raw = raw.split("```")[1].split("```")[0].strip()
        return json.loads(raw)
    except Exception:
        return {"medications": [], "diagnoses": [], "dosages": [], "dates": [], "confidence": 0.4}
