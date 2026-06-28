"""Helper script — appends My Patients and Visit Timeline endpoints to main.py"""
content = '''

# -- DOCTOR: MY PATIENTS LIST + TIMELINE -----------------------------------------

@app.get("/doctor/patients")
async def get_my_patients(doctor_data: dict = Depends(get_current_doctor)):
    """Returns all patients the doctor has seen with visit count and continuity score."""
    from agents.continuity_agent import compute_continuity_score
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


@app.get("/doctor/patient/{patient_id}/visits")
async def get_patient_timeline(patient_id: str, doctor_data: dict = Depends(get_current_doctor)):
    """Full visit timeline for a patient including SOAP notes, prescriptions, transcript status."""
    doctor_id = doctor_data["sub"]
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(Visit).where(
                Visit.patient_id == patient_id, Visit.doctor_id == doctor_id, Visit.status == "done"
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
            out.append({
                "visit_id": v.id,
                "date": v.created_at.isoformat() if v.created_at else None,
                "chief_complaint": v.chief_complaint,
                "risk_level": getattr(v, "overall_risk_level", "low"),
                "continuity_score": getattr(v, "continuity_score", None),
                "visit_type": getattr(v, "visit_type", "new"),
                "soap_note": soap,
                "prescriptions": [{"drug": rx.drug_name, "dosage": rx.dosage, "frequency": rx.frequency, "duration": rx.duration} for rx in rxs],
                "disagreement_flags": flags,
                "has_transcript": bool(getattr(v, "consultation_transcript", None)),
                "has_master_record": bool(getattr(v, "master_record_json", None)),
            })
        return {"patient_id": patient_id, "visits": out, "total": len(out)}
'''

with open("backend/main.py", "a", encoding="utf-8") as f:
    f.write(content)
print("Endpoints appended successfully.")
