"""
PULSE — Synthesis Agent (Agent 6)
Reads all three lens outputs. Finds agreements and disagreements.
Generates SOAP note + full IntakeSummary. Validates with Pydantic.
"""

import os
import json
import asyncio
from groq import AsyncGroq
from dotenv import load_dotenv
from schemas.intake import (
    IntakeSummary, SOAPNote, OPQRSTFields,
    SymptomLensOutput, HistoryLensOutput, RiskLensOutput
)
from agents.parallel_lenses import run_symptom_lens, run_history_lens, run_risk_lens_full

load_dotenv()
client = AsyncGroq(api_key=os.getenv("GROQ_API_KEY"))
LARGE_MODEL = os.getenv("GROQ_LARGE_MODEL", "llama-3.3-70b-versatile")


async def run_synthesis(
    patient_id: str,
    session_id: str,
    transcript: str,
    opqrst: OPQRSTFields,
    documents: list,
    layer1_flags: list[dict]
) -> IntakeSummary:
    """
    Main synthesis entry point.
    Fires Symptom Lens, History Lens, Risk Lens in parallel via asyncio.gather().
    Then synthesises all three into a SOAP note + IntakeSummary.
    """
    # Bug 2 Fix: extract real chief complaint from first patient message in transcript
    chief_complaint = _extract_chief_complaint(transcript, opqrst)

    # ── Parallel lens execution ───────────────────────────────────────────────
    doc_texts = [f"{d.source_filename}: {d.medications} {d.diagnoses}" for d in documents]
    doc_summary = " | ".join(doc_texts) if doc_texts else ""
    full_transcript = transcript + ("\n\nDocument extractions: " + doc_summary if doc_summary else "")

    symptom_lens, history_lens = await asyncio.gather(
        run_symptom_lens(full_transcript, documents),
        run_history_lens(full_transcript, patient_id, chief_complaint),
    )

    # Run risk lens with actual history
    risk_lens = await run_risk_lens_full(full_transcript, layer1_flags, history_lens)

    # ── Detect disagreements ──────────────────────────────────────────────────
    disagreements = _detect_disagreements(symptom_lens, history_lens, risk_lens)

    # ── Generate SOAP note ────────────────────────────────────────────────────
    soap = await _generate_soap(transcript, symptom_lens, history_lens, risk_lens, disagreements, opqrst)

    # ── Determine specialty ───────────────────────────────────────────────────
    specialty = _recommend_specialty(risk_lens, symptom_lens, chief_complaint)

    # ── Build final IntakeSummary ─────────────────────────────────────────────
    summary = IntakeSummary(
        patient_id=patient_id,
        session_id=session_id,
        chief_complaint=chief_complaint,
        opqrst=opqrst,
        current_medications=history_lens.active_medications or opqrst.medications or [],
        prior_conditions=history_lens.prior_conditions or opqrst.prior_conditions or [],
        allergies=history_lens.allergies,
        symptom_lens=symptom_lens,
        history_lens=history_lens,
        risk_lens=risk_lens,
        documents=documents,
        soap_note=soap,
        recommended_specialty=specialty,
        disagreement_flags=disagreements,
        overall_risk_level=risk_lens.risk_level,
    )

    return summary


def _extract_chief_complaint(transcript: str, opqrst: OPQRSTFields) -> str:
    """Extract first substantive patient message as the chief complaint."""
    lines = transcript.strip().split("\n")
    for line in lines:
        if line.startswith("Patient:"):
            text = line[len("Patient:"):].strip()
            if len(text) > 10:  # skip very short lines like "yes" or "ok"
                return text[:200]
    # Fallback: use first 100 chars of transcript if no patient line found
    return opqrst.quality or transcript[:100]


def _safe_str(value) -> str:
    """Flatten any value (dict, list, etc.) to a plain string for Pydantic."""
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        return "; ".join(f"{k}: {v}" for k, v in value.items())
    if isinstance(value, list):
        return "; ".join(str(i) for i in value)
    return str(value) if value is not None else ""



async def _generate_soap(
    transcript: str,
    symptom: SymptomLensOutput,
    history: HistoryLensOutput,
    risk: RiskLensOutput,
    disagreements: list[str],
    opqrst: OPQRSTFields
) -> SOAPNote:
    """Generate SOAP note using Groq 70B — one call per intake."""
    disagree_text = "\n".join(disagreements) if disagreements else "All lenses in agreement."

    prompt = f"""You are a senior clinical documentation specialist and physician. Generate a highly detailed, comprehensive, and professional SOAP note from this intake data. Do NOT be concise — expand on all available data to provide a rich clinical picture.

OPQRST Data: {opqrst.model_dump()}

Symptom Lens Output:
Symptoms: {[s.model_dump() for s in symptom.symptoms[:5]]}
ICD-10 Candidates: {symptom.icd10_candidates}

History Lens Output:
Prior Conditions: {history.prior_conditions}
Active Medications: {history.active_medications}
Prior Visits Summary: {history.prior_visits_summary}

Risk Lens Output:
Risk Level: {risk.risk_level}
Flags: {[f.model_dump() for f in risk.flags]}
Reasoning: {risk.reasoning}

Disagreements between lenses:
{disagree_text}

Raw transcript excerpt:
{transcript[:1000]}

Generate a highly detailed professional SOAP note. 
- Subjective: Write a comprehensive narrative of the patient's history of present illness (HPI) including all OPQRST details.
- Objective: List detailed bullet points of all extracted data, prior conditions, and medication history.
- Assessment: Provide a thorough differential diagnosis, analyzing the symptoms against the risk flags and history. If there are disagreements, include them here with ⚠️ markers.
- Plan: Detail a multi-step clinical action plan, including recommended specialty routing, priority level, and next diagnostic steps.

Return ONLY valid JSON:
{{
  "subjective": "Detailed narrative paragraph...",
  "objective": "Detailed objective findings...",
  "assessment": "Thorough assessment and differential diagnosis...",
  "plan": "Multi-step action plan...",
  "disagreement_flags": ["⚠ Disagreement: ..."]
}}"""

    try:
        resp = await client.chat.completions.create(
            model=LARGE_MODEL,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.2, max_tokens=1000
        )
        raw = resp.choices[0].message.content
        if "```json" in raw:
            raw = raw.split("```json")[1].split("```")[0].strip()
        elif "```" in raw:
            raw = raw.split("```")[1].split("```")[0].strip()
        data = json.loads(raw, strict=False)
        # Bug 1 Fix: flatten any nested dict/list the LLM may return into plain strings
        return SOAPNote(
            subjective=_safe_str(data.get("subjective", "")),
            objective=_safe_str(data.get("objective", "")),
            assessment=_safe_str(data.get("assessment", "")),
            plan=_safe_str(data.get("plan", "")),
            disagreement_flags=[_safe_str(f) for f in data.get("disagreement_flags", [])]
        )
    except Exception as e:
        return SOAPNote(
            subjective=transcript[:500],
            objective="Lens outputs available in structured data.",
            assessment=f"Synthesis error: {str(e)}. Manual review required.",
            plan="Route to general practitioner for manual triage.",
            disagreement_flags=disagreements
        )


def _detect_disagreements(
    symptom: SymptomLensOutput,
    history: HistoryLensOutput,
    risk: RiskLensOutput
) -> list[str]:
    """
    Compare lens outputs. Flag meaningful disagreements.
    This is the core transparency mechanism — false confidence is worse than uncertainty.
    """
    flags = []

    # Risk vs Symptom disagreement on severity
    if risk.risk_level in ("high", "critical") and symptom.confidence > 0.7:
        symptom_terms = [s.name.lower() for s in symptom.symptoms]
        high_risk_terms = ["chest", "cardiac", "heart", "stroke", "anaphylaxis"]
        if not any(t in " ".join(symptom_terms) for t in high_risk_terms):
            flags.append(
                f"⚠ Disagreement: Risk Lens flagged '{risk.risk_level}' risk but Symptom Lens did not identify a high-risk presentation. "
                f"Risk reasoning: {risk.reasoning[:200]}"
            )

    # History context changes risk picture
    if history.prior_conditions:
        serious = ["diabetes", "hypertension", "cardiac", "bypass", "copd", "cancer", "renal"]
        has_serious_history = any(
            s in cond.lower() for cond in history.prior_conditions for s in serious
        )
        if has_serious_history and risk.risk_level == "low":
            flags.append(
                f"⚠ Disagreement: History Lens found significant prior conditions ({history.prior_conditions[:3]}) "
                f"but Risk Lens assessed low risk. Consider elevating priority."
            )

    # Risk flags from layer1
    if risk.layer1_triggered:
        flags.append(
            f"⚠ CRITICAL: Layer 1 safety rule triggered ({risk.layer1_category}). "
            f"Emergency instructions were shown to patient. Do not proceed with standard consultation."
        )

    return flags


def _recommend_specialty(risk: RiskLensOutput, symptom: SymptomLensOutput, chief_complaint: str = "") -> str:
    """
    Rule-based specialty recommendation.
    Searches:
      1. Symptom names (from SymptomLens)
      2. ICD-10 candidates (L90 → Dermatology, M → Ortho, etc.)
      3. Chief complaint free text
    Falls back to General Practice if no match.
    """
    # Build a single searchable text blob from all available signals
    symptom_terms = " ".join([s.name.lower() for s in symptom.symptoms])
    icd_terms     = " ".join(symptom.icd10_candidates or []).lower()
    cc_terms      = (chief_complaint or "").lower()
    full_text     = f"{symptom_terms} {icd_terms} {cc_terms}"

    mapping = [
        # ── Dermatology ────────────────────────────────────────────────────────
        (["skin", "rash", "acne", "scar", "eczema", "psoriasis", "dermat",
          "hyperpigment", "melanin", "lesion", "mole", "pigment", "pore",
          "sebaceous", "follicul", "hives", "urticaria", "l90", "l81", "l70",
          "l71", "l72", "l73", "atrophic", "comedone", "tretinoin", "retinoid",
          "tranexamic", "azelaic", "topical", "fitzpatrick"], "Dermatology"),

        # ── Cardiology ─────────────────────────────────────────────────────────
        (["chest", "heart", "cardiac", "palpitat", "arrhythmia", "coronary",
          "angina", "myocard", "infarct", "i21", "i25", "i48",
          "hypertension", "blood pressure", "bp "], "Cardiology"),

        # ── Orthopedics ────────────────────────────────────────────────────────
        (["joint", "bone", "fracture", "knee", "ortho", "musculo",
          "tendon", "ligament", "sprain", "arthritis", "meniscus",
          "osteo", "back pain", "spine", "lumbar", "cervical", "m17", "m54",
          "shoulder", "hip", "ankle"], "Orthopedics"),

        # ── Neurology ──────────────────────────────────────────────────────────
        (["headache", "migraine", "neurol", "stroke", "seizure", "epilepsy",
          "tremor", "parkinson", "multiple sclerosis", "vertigo",
          "numbness", "tingling", "g40", "g43", "g35"], "Neurology"),

        # ── Pulmonology ────────────────────────────────────────────────────────
        (["breath", "respiratory", "lung", "asthma", "copd", "cough",
          "wheez", "pneumon", "bronch", "j18", "j45", "j44"], "Pulmonology"),

        # ── Gastroenterology ───────────────────────────────────────────────────
        (["abdom", "stomach", "bowel", "colon", "gastro", "liver", "hepat",
          "nausea", "vomit", "diarrhea", "constipat", "ibs", "crohn",
          "k57", "k58", "k21"], "Gastroenterology"),

        # ── Psychiatry ─────────────────────────────────────────────────────────
        (["mental", "anxiety", "depress", "psychi", "mood", "bipolar",
          "schizo", "ptsd", "f32", "f41", "f20"], "Psychiatry"),

        # ── ENT ────────────────────────────────────────────────────────────────
        (["ear", "nose", "throat", "tonsil", "sinus", "hear", "tinnitus",
          "vertigo", "h61", "h65", "j32", "j35"], "ENT"),

        # ── Ophthalmology ──────────────────────────────────────────────────────
        (["eye", "vision", "ophthal", "retina", "cataract", "glaucom",
          "h25", "h26", "h40"], "Ophthalmology"),

        # ── Endocrinology ──────────────────────────────────────────────────────
        (["diabetes", "thyroid", "hormonal", "endocrin", "insulin",
          "pcos", "adrenal", "e11", "e05", "e28"], "Endocrinology"),

        # ── Urology ────────────────────────────────────────────────────────────
        (["urin", "kidney", "bladder", "urolog", "renal", "n18", "n20"], "Urology"),

        # ── Gynecology ─────────────────────────────────────────────────────────
        (["gynec", "uterus", "ovarian", "menstrual", "period", "pelvic",
          "n80", "n94"], "Gynecology"),
    ]

    for keywords, specialty in mapping:
        if any(kw in full_text for kw in keywords):
            return specialty

    if risk.risk_level in ("high", "critical"):
        return "Emergency Medicine"

    return "General Practice"
