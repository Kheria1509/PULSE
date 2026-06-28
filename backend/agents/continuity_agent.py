"""
PULSE — Continuity Agent (Agent 10)
Activates on every return visit.
1. compute_continuity_score()  — deterministic 0-100 score, no LLM
2. generate_followup_questions() — one Groq 70B call, generates 3-5 recommended
   follow-up questions for the doctor sidebar (never shown to patient).
"""
import os
import json
from groq import AsyncGroq
from dotenv import load_dotenv

load_dotenv()
client = AsyncGroq(api_key=os.getenv("GROQ_API_KEY"))
LARGE_MODEL = os.getenv("GROQ_LARGE_MODEL", "llama-3.3-70b-versatile")


async def compute_continuity_score(patient_id: str, current_chief_complaint: str, db) -> dict:
    """
    Deterministic continuity score (0–100). No LLM used.
    Inputs: DB visit history for the patient.
    Returns: {"score": int, "factors": list[str]}
    """
    from sqlalchemy import select
    from db.models import Visit, Prescription

    score = 0
    factors = []

    # Load all prior completed visits
    result = await db.execute(
        select(Visit)
        .where(Visit.patient_id == patient_id, Visit.status == "done")
        .order_by(Visit.created_at.asc())
    )
    prior_visits = result.scalars().all()

    if not prior_visits:
        return {"score": 0, "factors": ["No prior completed visits found."]}

    visit_count = len(prior_visits)

    # Factor 1: Number of return visits (up to +30)
    visit_bonus = min(visit_count * 10, 30)
    score += visit_bonus
    factors.append(f"Prior completed visits: {visit_count} (+{visit_bonus})")

    # Factor 2: Check if returning for same condition (+25)
    last_complaint = (prior_visits[-1].chief_complaint or "").lower()
    current_lower = (current_chief_complaint or "").lower()
    overlap_words = set(last_complaint.split()) & set(current_lower.split())
    significant_overlap = {w for w in overlap_words if len(w) > 4}
    if significant_overlap:
        score += 25
        factors.append(f"Condition matches prior visit (shared terms: {', '.join(list(significant_overlap)[:3])}) (+25)")

    # Factor 3: Medication adherence signal from prior transcripts (+20)
    last_visit = prior_visits[-1]
    transcript = (last_visit.consultation_transcript or "").lower()
    adherence_keywords = ["taking as prescribed", "regular", "every day", "on time", "not missed"]
    non_adherence_keywords = ["forgot", "stopped", "ran out", "side effect", "not taking"]
    if any(kw in transcript for kw in adherence_keywords):
        score += 20
        factors.append("Prior transcript shows medication adherence (+20)")
    elif any(kw in transcript for kw in non_adherence_keywords):
        score -= 10
        factors.append("Prior transcript shows non-adherence signal (-10)")

    # Factor 4: Prescriptions present (+10 if patient has been prescribed meds)
    rx_result = await db.execute(
        select(Prescription).where(Prescription.patient_id == patient_id)
    )
    rxs = rx_result.scalars().all()
    if rxs:
        score += 10
        factors.append(f"Active prescription history present ({len(rxs)} prescriptions) (+10)")

    # Factor 5: Follow-up within recommended window — heuristic: within 90 days
    if visit_count >= 2:
        import datetime
        last_date = prior_visits[-1].created_at
        second_last_date = prior_visits[-2].created_at
        if last_date and second_last_date:
            gap_days = (last_date - second_last_date).days
            if gap_days <= 90:
                score += 10
                factors.append(f"Follow-up within 90 days (gap: {gap_days} days) (+10)")
            else:
                score -= 5
                factors.append(f"Follow-up overdue ({gap_days} days since last visit) (-5)")

    # Clamp to 0–100
    score = max(0, min(100, score))
    return {"score": score, "factors": factors}


async def generate_followup_questions(
    patient_id: str,
    medication_profile: list[dict],
    prior_soap: dict,
    current_complaint: str,
) -> list[str]:
    """
    Generate 3-5 recommended follow-up questions for the doctor sidebar.
    One Groq 70B call. These are NEVER shown to the patient.
    """
    meds_text = "\n".join([
        f"- {m['drug_name']} {m.get('dosage', '')} — {m.get('frequency', '')} (prescribed {m.get('prescribed_on', 'unknown')[:10]})"
        for m in medication_profile[:5]
    ]) or "No prior medications on record."

    flags_text = "\n".join([
        f"- {flag['drug_a']} × {flag['drug_b']}: {flag['severity']} — {flag['description'][:100]}"
        for m in medication_profile for flag in m.get("interaction_flags", [])
    ]) or "No interaction flags."

    prior_plan = prior_soap.get("plan", "No prior plan recorded.")

    prompt = f"""You are a clinical assistant helping a doctor prepare for a return visit consultation.
Generate EXACTLY 3 to 5 concise, clinically relevant follow-up questions for the doctor to ask this patient.

Current complaint: {current_complaint}

Prior SOAP Plan: {prior_plan[:400]}

Prior medications:
{meds_text}

Drug interaction flags:
{flags_text}

Rules:
- Questions must be specific and actionable (not generic like "How are you feeling?")
- Include medication compliance questions based on what was prescribed
- Include one question about how the condition has changed since last visit
- If there are interaction flags, include a relevant warning question
- Return ONLY a JSON array of strings: ["Question 1?", "Question 2?", ...]
"""
    try:
        resp = await client.chat.completions.create(
            model=LARGE_MODEL,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.3,
            max_tokens=500,
        )
        raw = resp.choices[0].message.content.strip()
        if "```" in raw:
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        questions = json.loads(raw.strip())
        return questions[:5] if isinstance(questions, list) else []
    except Exception as e:
        print(f"[CONTINUITY] Question generation failed: {e}")
        return [
            "How has your condition changed since your last visit?",
            "Are you taking all your medications as prescribed?",
            "Have you experienced any new symptoms since we last met?",
        ]
