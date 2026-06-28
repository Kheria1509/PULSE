"""
PULSE — Dispatch Agent (Agent 7)
Takes the structured intake report, identifies the right specialty,
finds all available online doctors of that specialty, and sends a
compact patient summary to all of them simultaneously via WebSocket.
First doctor to accept gets the patient — all others expire immediately.
"""
import asyncio
from typing import Optional


SPECIALTY_MAP = {
    # Maps common chief complaint specialty recommendations to normalized names
    "Cardiology":         "Cardiology",
    "Cardiac":            "Cardiology",
    "Heart":              "Cardiology",
    "ENT":                "ENT",
    "Ear Nose Throat":    "ENT",
    "Orthopedics":        "Orthopedics",
    "Orthopaedics":       "Orthopedics",
    "Orthopedic":         "Orthopedics",
    "Neurology":          "Neurology",
    "Neurological":       "Neurology",
    "Dermatology":        "Dermatology",
    "Skin":               "Dermatology",
    "General Practice":   "General Practice",
    "General":            "General Practice",
    "GP":                 "General Practice",
}

DISPATCH_TIMEOUT_SECONDS = 120  # Auto-expire after 2 minutes with no acceptance


def normalize_specialty(raw: str) -> str:
    """Map LLM-generated specialty recommendation to a normalized DB specialty name."""
    if not raw:
        return "General Practice"
    for key, value in SPECIALTY_MAP.items():
        if key.lower() in raw.lower():
            return value
    return "General Practice"


async def dispatch_patient(
    visit_id: str,
    patient_id: str,
    intake_summary: dict,
    db_session,
    ws_manager,
) -> dict:
    """
    Main dispatch flow:
    1. Extract specialty from intake_summary
    2. Query DB for all is_available=True doctors of that specialty
    3. Filter by is_online=True (connected via WebSocket)
    4. If no online doctors, mark as unrouted
    5. Broadcast patient request to all matched doctors
    6. Return dispatch result

    Args:
        visit_id: The visit ID to dispatch
        patient_id: The patient's ID
        intake_summary: Dict representation of the IntakeSummary
        db_session: Active AsyncSession
        ws_manager: DoctorConnectionManager singleton
    """
    from sqlalchemy import select, update
    from db.models import Doctor, Visit

    # 1. Identify specialty
    raw_specialty = intake_summary.get("recommended_specialty", "General Practice")
    specialty = normalize_specialty(raw_specialty)
    print(f"[DISPATCH] Specialty identified: '{raw_specialty}' → '{specialty}'")

    # 2. Get all available doctors of that specialty
    result = await db_session.execute(
        select(Doctor).where(Doctor.specialty == specialty, Doctor.is_available == True)
    )
    all_doctors = result.scalars().all()

    if not all_doctors:
        print(f"[DISPATCH] No doctors found for specialty '{specialty}'. Trying General Practice.")
        result = await db_session.execute(
            select(Doctor).where(Doctor.specialty == "General Practice", Doctor.is_available == True)
        )
        all_doctors = result.scalars().all()

    if not all_doctors:
        # Mark visit as unrouted
        await db_session.execute(
            update(Visit).where(Visit.id == visit_id).values(dispatch_status="unrouted")
        )
        await db_session.commit()
        print(f"[DISPATCH] No doctors available for {visit_id}. Marked as unrouted.")
        return {"status": "unrouted", "reason": "No doctors available", "specialty": specialty}

    # 3. Identify online vs offline subsets
    online_doctor_ids = set(ws_manager.get_online_doctors())
    online_matched  = [d for d in all_doctors if d.id in online_doctor_ids]
    offline_matched = [d for d in all_doctors if d.id not in online_doctor_ids]

    if online_matched:
        print(f"[DISPATCH] {len(online_matched)} online, {len(offline_matched)} offline for {specialty}.")
    else:
        print(f"[DISPATCH] No online doctors for {specialty}. All {len(all_doctors)} will see it on next login.")

    # Build the compact patient summary payload
    soap = intake_summary.get("soap_note") or {}
    risk = intake_summary.get("risk_lens") or {}
    payload = {
        "patient_id": patient_id,
        "visit_id": visit_id,
        "chief_complaint": intake_summary.get("chief_complaint", "Not specified"),
        "overall_risk_level": intake_summary.get("overall_risk_level", "low"),
        "specialty": specialty,
        "recommended_specialty": specialty,
        "risk_flags": len(risk.get("flags", [])) if isinstance(risk, dict) else 0,
        "soap_subjective_preview": (soap.get("subjective", "") or "")[:200],
        "medications": intake_summary.get("current_medications", []),
        "prior_conditions": intake_summary.get("prior_conditions", []),
        "has_disagreement_flags": len(intake_summary.get("disagreement_flags", [])) > 0,
    }

    # 4. Real-time WS push — only to doctors who are currently connected
    #    Offline doctors will see the visit via GET /doctor/inbox/pending on next login.
    all_doctor_ids    = [d.id for d in all_doctors]
    online_doctor_ids_list = [d.id for d in online_matched]

    if online_matched:
        # Send live notification to online doctors only, but register ALL in pending_requests
        # so expiry is broadcast to everyone when one accepts.
        await ws_manager.broadcast_patient_request(visit_id, all_doctor_ids, payload)
        print(f"[DISPATCH] Real-time WS → {len(online_matched)} online doctor(s): {online_doctor_ids_list}")
        if offline_matched:
            print(f"[DISPATCH] {len(offline_matched)} offline doctor(s) will see it via persistent inbox.")
    else:
        # No one online — still register all doctors so the first one to log in sees it
        ws_manager.pending_requests[visit_id] = set(all_doctor_ids)
        print(f"[DISPATCH] All {len(all_doctors)} doctors offline — registered for persistent inbox.")

    # 5. Update DB — mark as dispatched AND write specialty so pending inbox filter works
    await db_session.execute(
        update(Visit).where(Visit.id == visit_id).values(
            dispatch_status="dispatched",
            recommended_specialty=specialty,
        )
    )
    await db_session.commit()

    print(f"[DISPATCH] Visit {visit_id} dispatched. specialty={specialty}, total_eligible={len(all_doctors)}")
    return {
        "status": "dispatched",
        "specialty": specialty,
        "doctors_notified_live": len(online_matched),
        "doctors_pending_inbox": len(offline_matched),
        "doctor_names": [d.name for d in all_doctors],
    }
