"""
PULSE — Three Parallel Lenses (Agents 3, 4, 5)
Runs via asyncio.gather() after intake is complete.
"""

import os
import json
from groq import AsyncGroq
from dotenv import load_dotenv
from rag.chromadb_client import retrieve_medical_kb, retrieve_patient_history
from schemas.intake import SymptomLensOutput, HistoryLensOutput, RiskLensOutput, SymptomEntry, RiskFlag

load_dotenv()
client = AsyncGroq(api_key=os.getenv("GROQ_API_KEY"))
LARGE_MODEL = os.getenv("GROQ_LARGE_MODEL", "llama-3.3-70b-versatile")
SMALL_MODEL = os.getenv("GROQ_SMALL_MODEL", "llama-3.1-8b-instant")


# ── AGENT 3: Symptom Lens ─────────────────────────────────────────────────────

async def run_symptom_lens(transcript: str, document_data: list) -> SymptomLensOutput:
    """
    Asks: What is physically happening to this body right now?
    Local scispaCy NER first → Groq 70B for ambiguous terms → ICD-10 RAG lookup.
    """
    # Try local NER first
    local_symptoms = _local_ner_symptoms(transcript)

    # RAG: get ICD-10 context for the transcript
    chief_complaint = transcript[:200]
    icd_context = retrieve_medical_kb(chief_complaint, n_results=4)
    icd_text = "\n".join([r["content"] for r in icd_context])

    prompt = f"""You are a medical symptom analyst. Analyze this patient intake transcript and extract ALL symptoms.

Patient transcript:
{transcript}

ICD-10 reference context:
{icd_text}

Local NER found these symptom terms (pre-verified):
{json.dumps(local_symptoms)}

Return ONLY valid JSON:
{{
  "symptoms": [
    {{"name": "chest pain", "body_part": "chest", "severity": 7, "onset": "2 hours ago",
      "character": "crushing", "aggravating_factors": ["exertion"], "relieving_factors": ["rest"]}}
  ],
  "icd10_candidates": ["R07.9", "I20.9"],
  "confidence": 0.87,
  "method_used": "hybrid"
}}"""

    try:
        resp = await client.chat.completions.create(
            model=LARGE_MODEL,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.1, max_tokens=800
        )
        raw = _extract_json(resp.choices[0].message.content)
        data = json.loads(raw)
        symptoms = [SymptomEntry(**s) for s in data.get("symptoms", [])]
        return SymptomLensOutput(
            symptoms=symptoms,
            icd10_candidates=data.get("icd10_candidates", []),
            confidence=data.get("confidence", 0.7),
            method_used=data.get("method_used", "hybrid")
        )
    except Exception as e:
        return SymptomLensOutput(confidence=0.0)


def _local_ner_symptoms(text: str) -> list[str]:
    """Run scispaCy NER locally. Returns list of found symptom terms."""
    try:
        import spacy
        nlp = spacy.load("en_ner_bc5cdr_md")
        doc = nlp(text[:5000])
        return [ent.text for ent in doc.ents if ent.label_ in ("DISEASE", "CHEMICAL")]
    except Exception:
        return []


# ── AGENT 4: History Lens ─────────────────────────────────────────────────────

async def run_history_lens(
    transcript: str, patient_id: str, chief_complaint: str
) -> HistoryLensOutput:
    """
    Asks: What past context changes how we read these symptoms?
    Semantic search over ChromaDB patient_history.
    """
    prior_records = retrieve_patient_history(patient_id, chief_complaint, n_results=5)
    snomed_context = retrieve_medical_kb(f"clinical concept {chief_complaint}", n_results=3)

    prior_text = "\n---\n".join([r["content"] for r in prior_records]) if prior_records else "No prior visits found."
    snomed_text = "\n".join([r["content"] for r in snomed_context])

    prompt = f"""You are a clinical historian. Review the patient's current intake and prior records.

Current intake transcript:
{transcript[:1500]}

Prior visit records from ChromaDB:
{prior_text[:2000]}

SNOMED clinical context:
{snomed_text}

Return ONLY valid JSON:
{{
  "prior_conditions": ["Type 2 Diabetes", "Hypertension"],
  "active_medications": ["Metformin 500mg", "Lisinopril 10mg"],
  "allergies": ["Penicillin"],
  "prior_visits_summary": "Patient has 2 prior visits for cardiac monitoring since bypass surgery in 2021.",
  "relevant_prior_episodes": ["Chest pain episode March 2024 — ruled out ACS"],
  "snomed_concepts": ["73211009", "38341003"]
}}"""

    try:
        resp = await client.chat.completions.create(
            model=LARGE_MODEL,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.0, max_tokens=600
        )
        data = json.loads(_extract_json(resp.choices[0].message.content))
        return HistoryLensOutput(**data)
    except Exception:
        return HistoryLensOutput(prior_visits_summary="History retrieval failed.")


# ── AGENT 5: Risk Lens (Full Pass) ────────────────────────────────────────────

async def run_risk_lens_full(
    transcript: str,
    layer1_results: list[dict],
    history: HistoryLensOutput
) -> RiskLensOutput:
    """
    Full conversation-level risk assessment.
    Layer 1 results (YAML) + Groq 8B soft-flag pass + NICE guideline RAG.
    """
    nice_context = retrieve_medical_kb(
        f"red flag criteria risk assessment {transcript[:200]}", n_results=4
    )
    nice_text = "\n".join([r["content"] for r in nice_context])

    history_summary = f"Conditions: {history.prior_conditions}. Medications: {history.active_medications}."

    prompt = f"""You are a clinical risk assessor. Review this patient intake for safety concerns.

Patient transcript:
{transcript[:2000]}

Patient history:
{history_summary}

NICE guideline red-flag criteria:
{nice_text}

Layer 1 YAML flags already triggered: {[r.get('category') for r in layer1_results if r.get('halt')]}

Look for:
- Indirect suicidal language ("I don't see the point", "what's the use")
- Medication overdose signals ("I've been taking more than prescribed")
- Atypical presentations of serious conditions
- Pattern combinations that suggest higher risk than chief complaint implies

Return ONLY valid JSON:
{{
  "risk_level": "moderate",
  "flags": [
    {{"flag_type": "medication_concern", "description": "Patient mentioned taking double dose",
      "severity": "warning", "source": "groq_8b"}}
  ],
  "reasoning": "Patient's history combined with symptom character warrants review.",
  "nice_guideline_refs": ["NICE CG95 — chest pain red flags"],
  "layer1_triggered": false,
  "layer1_category": null
}}"""

    try:
        resp = await client.chat.completions.create(
            model=SMALL_MODEL,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.0, max_tokens=600
        )
        data = json.loads(_extract_json(resp.choices[0].message.content))
        flags = [RiskFlag(**f) for f in data.get("flags", [])]
        return RiskLensOutput(
            risk_level=data.get("risk_level", "low"),
            flags=flags,
            reasoning=data.get("reasoning", ""),
            nice_guideline_refs=data.get("nice_guideline_refs", []),
            layer1_triggered=any(r.get("halt") for r in layer1_results),
            layer1_category=next((r.get("category") for r in layer1_results if r.get("halt")), None)
        )
    except Exception:
        return RiskLensOutput(risk_level="low", reasoning="Risk lens failed — manual review recommended.")


def _extract_json(text: str) -> str:
    """Extract JSON block from LLM response."""
    if "```json" in text:
        return text.split("```json")[1].split("```")[0].strip()
    if "```" in text:
        return text.split("```")[1].split("```")[0].strip()
    start = text.find("{")
    end = text.rfind("}") + 1
    return text[start:end] if start >= 0 else "{}"
