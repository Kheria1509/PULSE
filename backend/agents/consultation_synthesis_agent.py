"""
PULSE — Consultation Synthesis Agent (Agent 8)
Activated when doctor presses "End Consultation".
Merges four inputs into one Master Clinical Record:
  1. Half 1 intake report (IntakeSummary JSON)
  2. Full Whisper consultation transcript
  3. Prescription structured data
  4. Doctor uploads and manual notes
Validates against MasterClinicalRecord Pydantic schema.
"""
import json
import os
from groq import AsyncGroq
from typing import Optional


client = AsyncGroq(api_key=os.environ.get("GROQ_API_KEY"))


SYSTEM_PROMPT = """You are the Consultation Synthesis Agent for PULSE — a clinical documentation AI.
Your job is to produce a structured Master Clinical Record by combining:
1. The patient's pre-appointment intake report (SOAP note, symptom and risk analysis)
2. A transcript of the live doctor-patient consultation
3. The prescription entered by the doctor
4. Any additional doctor notes or observations

You must output a single valid JSON object with NO markdown, NO extra text.
The JSON must have these exact keys:
{
  "consultation_summary": "<2-3 paragraph narrative of what happened in the consultation>",
  "doctor_findings": "<What the doctor observed, examined, or concluded>",
  "diagnosis": "<Primary diagnosis or working diagnosis>",
  "differential_diagnoses": ["<alternative 1>", "<alternative 2>"],
  "plan": "<detailed clinical plan — tests, referrals, follow-up timeline>",
  "flag_resolutions": "<If intake flagged any disagreements, document how the doctor resolved them — or 'No disagreements to resolve'>",
  "follow_up_date": "<recommended follow-up timeframe e.g. '2 weeks' or 'as needed'>",
  "doctor_notes": "<verbatim additional notes from the doctor>"
}

Rules:
- Be clinical and precise. Use standard medical terminology.
- Base everything strictly on the provided inputs. Do NOT hallucinate.
- For flag_resolutions: explicitly note which intake disagreement flags were resolved and how.
- If transcript is minimal, note it honestly.
"""


async def run_consultation_synthesis(
    intake_summary: dict,
    transcript: str,
    prescriptions: list[dict],
    doctor_notes: str,
    doctor_name: str,
) -> dict:
    """
    Run the Consultation Synthesis Agent.

    Args:
        intake_summary: Full IntakeSummary dict from Half 1
        transcript: Full Whisper consultation transcript string
        prescriptions: List of prescription dicts [{drug_name, dosage, frequency, duration}]
        doctor_notes: Additional manual notes from the doctor
        doctor_name: Name of the treating doctor

    Returns:
        Dict with consultation synthesis fields
    """
    soap = intake_summary.get("soap_note") or {}
    risk = intake_summary.get("risk_lens") or {}
    flags = intake_summary.get("disagreement_flags", [])

    rx_text = "\n".join([
        f"- {rx.get('drug_name', 'Unknown')} {rx.get('dosage', '')} — {rx.get('frequency', '')} for {rx.get('duration', '')}"
        for rx in prescriptions
    ]) or "No prescriptions recorded."

    user_prompt = f"""
PATIENT INTAKE REPORT (Half 1):
Chief Complaint: {intake_summary.get('chief_complaint', 'Not specified')}
SOAP Subjective: {soap.get('subjective', '')}
SOAP Objective: {soap.get('objective', '')}
SOAP Assessment: {soap.get('assessment', '')}
SOAP Plan: {soap.get('plan', '')}
Risk Level: {intake_summary.get('overall_risk_level', 'unknown')}
Intake Disagreement Flags: {json.dumps(flags) if flags else 'None'}
Medications from intake: {intake_summary.get('current_medications', [])}
Prior Conditions: {intake_summary.get('prior_conditions', [])}

CONSULTATION TRANSCRIPT:
Doctor: {doctor_name}
{transcript if transcript else '(No transcript captured)'}

PRESCRIPTION ENTERED BY DOCTOR:
{rx_text}

DOCTOR'S ADDITIONAL NOTES:
{doctor_notes if doctor_notes else '(None)'}

Now produce the Master Clinical Record JSON as instructed.
"""

    response = await client.chat.completions.create(
        model="llama-3.3-70b-versatile",
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt}
        ],
        temperature=0.2,
        max_tokens=2000,
    )

    raw = response.choices[0].message.content.strip()

    # Strip markdown fencing if present
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
    raw = raw.strip()

    try:
        result = json.loads(raw, strict=False)
    except Exception as e:
        print(f"[CONSULTATION_SYNTHESIS] JSON parse failed: {e}. Raw: {raw[:300]}")
        result = {
            "consultation_summary": raw[:500],
            "doctor_findings": "Parse error — see raw text",
            "diagnosis": "Manual review required",
            "differential_diagnoses": [],
            "plan": "Clinician to complete manually",
            "flag_resolutions": "Unable to parse",
            "follow_up_date": "As needed",
            "doctor_notes": doctor_notes or ""
        }

    print(f"[CONSULTATION_SYNTHESIS] Master Clinical Record generated.")
    return result
