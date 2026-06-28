"""
PULSE — Additional API endpoints: My Patients + Visit Timeline
Registered in main.py via: app.include_router(patients_router)
"""
import json
from fastapi import APIRouter, Depends
from sqlalchemy import select
from db.session import AsyncSessionLocal
from db.models import Visit, Patient, Prescription
from main import get_current_doctor  # get_current_doctor lives in main.py
from agents.continuity_agent import compute_continuity_score

router = APIRouter(prefix="/doctor", tags=["Doctor Patients"])


@router.get("/patients")
async def get_my_patients(doctor_data: dict = Depends(get_current_doctor)):
    """Returns all patients the doctor has seen with visit count and continuity score."""
    doctor_id = doctor_data["sub"]
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(Visit).where(Visit.doctor_id == doctor_id, Visit.status == "done").order_by(Visit.created_at.desc())
        )
        visits = result.scalars().all()
        patient_map = {}
        for v in visits:
            if v.patient_id not in patient_map:
                patient_map[v.patient_id] = []
            patient_map[v.patient_id].append(v)
        out = []
        for pid, v_list in patient_map.items():
            pat = await db.get(Patient, pid)
            last_v = v_list[0]
            score_data = await compute_continuity_score(pid, last_v.chief_complaint or "", db)
            out.append({
                "patient_id": pid,
                "name": pat.name if pat else pid,
                "visit_count": len(v_list),
                "last_complaint": last_v.chief_complaint,
                "risk_level": getattr(last_v, "overall_risk_level", "low"),
                "continuity_score": score_data.get("score"),
                "last_visit_date": last_v.created_at.isoformat() if last_v.created_at else None,
            })
        return out


@router.get("/patient/{patient_id}/visits")
async def get_patient_timeline(patient_id: str, doctor_data: dict = Depends(get_current_doctor)):
    """Full visit timeline for a patient including SOAP notes, prescriptions, transcript status.
    UPDATED: Removed doctor_id filter to allow doctors to see complete patient history regardless of prior physician."""
    doctor_id = doctor_data["sub"]
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(Visit).where(
                Visit.patient_id == patient_id,
                Visit.status == "done"
            ).order_by(Visit.created_at.desc())
        )
        visits = result.scalars().all()
        out = []
        for v in visits:
            rx_result = await db.execute(select(Prescription).where(Prescription.visit_id == v.id))
            rxs = rx_result.scalars().all()
            soap = {}
            if hasattr(v, "soap_note_json") and v.soap_note_json:
                try:
                    soap = json.loads(v.soap_note_json)
                except Exception:
                    pass
            flags = []
            if v.intake_summary_json:
                try:
                    intake_d = json.loads(v.intake_summary_json)
                    flags = intake_d.get("disagreement_flags", [])
                except Exception:
                    pass
            # Parse master_record (AI consultation synthesis)
            master_record = {}
            if getattr(v, "master_record_json", None):
                try:
                    master_record = json.loads(v.master_record_json)
                except Exception:
                    pass
            out.append({
                "visit_id": v.id,
                "date": v.created_at.isoformat() if v.created_at else None,
                "completed_at": v.completed_at.isoformat() if getattr(v, "completed_at", None) else None,
                "chief_complaint": v.chief_complaint,
                "risk_level": getattr(v, "overall_risk_level", "low"),
                "continuity_score": getattr(v, "continuity_score", None),
                "visit_type": getattr(v, "visit_type", "new"),
                "visit_completed": getattr(v, "visit_completed", False),
                "soap_note": soap,
                "master_record": master_record,
                "consultation_transcript": getattr(v, "consultation_transcript", None) or "",
                "doctor_post_notes": getattr(v, "doctor_post_notes", None) or "",
                "prescriptions": [
                    {
                        "drug": rx.drug_name,
                        "dosage": rx.dosage,
                        "frequency": rx.frequency,
                        "duration": rx.duration,
                        "instructions": rx.instructions or "",
                    }
                    for rx in rxs
                ],
                "disagreement_flags": flags,
                "has_transcript": bool(getattr(v, "consultation_transcript", None)),
                "has_master_record": bool(master_record),
            })
        return {"patient_id": patient_id, "visits": out, "total": len(out)}
