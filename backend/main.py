"""
PULSE — FastAPI Main Application
Entry point. Routes for intake, document upload, auth.
All agents wired here.
"""

import os
import sys

# Load .env early — must happen before any os.getenv() calls in sub-modules
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass  # python-dotenv not installed; rely on OS environment vars

import uuid
import json
import asyncio
import aiofiles
from pathlib import Path
from datetime import datetime
from typing import Optional

from fastapi import FastAPI, HTTPException, Depends, UploadFile, File, Form, WebSocket, WebSocketDisconnect, BackgroundTasks
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from dotenv import load_dotenv

load_dotenv()

# Add backend dir to path
sys.path.insert(0, str(Path(__file__).parent))

from db.session import init_db, get_db, AsyncSessionLocal
from db.models import Patient, Session, Message, Document, Visit, Doctor, Prescription
from auth.jwt_handler import create_access_token, verify_password, hash_password, decode_token
from middleware.risk_layer1 import check_red_flags
from agents.conversation_driver import run_conversation_driver
from agents.document_eye import process_document
from agents.synthesis_agent import run_synthesis
from agents.dispatch_agent import dispatch_patient
from agents.adherence_agent import run_adherence_check, get_medication_profile
from agents.consultation_synthesis_agent import run_consultation_synthesis
from schemas.intake import OPQRSTFields, ChatMessage
from ws.connection_manager import manager as ws_manager

ALLOWED_ORIGINS = os.getenv("ALLOWED_ORIGINS", "http://localhost:5173,http://localhost:5174,http://localhost:5175").split(",")
UPLOAD_DIR = Path("./uploads")
UPLOAD_DIR.mkdir(exist_ok=True)

app = FastAPI(title="PULSE — Patient Intake API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# In-memory session state (replace with Redis in prod)
_sessions: dict[str, dict] = {}


@app.on_event("startup")
async def startup():
    await init_db()
    # Seed dev patient and doctor if they don't exist
    await _seed_dev_data()
    print("[PULSE] Backend started OK")


# ── AUTH ENDPOINTS ────────────────────────────────────────────────────────────

class PatientRequestOTP(BaseModel):
    identifier: str

class PatientLoginRequest(BaseModel):
    identifier: str
    otp: str

class DoctorLoginRequest(BaseModel):
    username: str
    password: str

class AdminLoginRequest(BaseModel):
    username: str
    password: str

@app.post("/auth/patient/request-otp")
async def request_otp(body: PatientRequestOTP):
    async with AsyncSessionLocal() as db:
        from sqlalchemy import select, or_
        import random
        from datetime import datetime, timedelta

        # ── Step 1: Try exact patient_id match first (fastest, unambiguous) ──
        id_result = await db.execute(
            select(Patient).where(Patient.patient_id == body.identifier)
        )
        patient = id_result.scalars().first()

        # ── Step 2: If no ID match, try case-insensitive name search ─────────
        if not patient:
            name_result = await db.execute(
                select(Patient).where(Patient.name.ilike(body.identifier))
            )
            name_matches = name_result.scalars().all()

            if len(name_matches) == 0:
                raise HTTPException(
                    status_code=404,
                    detail="Patient not found. Check your Patient ID or full name."
                )
            elif len(name_matches) > 1:
                # Multiple patients share this name — refuse to guess
                raise HTTPException(
                    status_code=409,
                    detail=(
                        f"Multiple patients found with the name '{body.identifier}'. "
                        "Please log in using your unique Patient ID (e.g. PAT-XXXXXXXX) instead."
                    )
                )
            else:
                patient = name_matches[0]

        if not patient:
            raise HTTPException(status_code=404, detail="Patient not found with that ID or Name")
            
        # Generate 6 digit OTP
        otp_code = str(random.randint(100000, 999999))
        
        # Save to DB
        patient.otp_hash = hash_password(otp_code)
        patient.otp_expiry = datetime.utcnow() + timedelta(minutes=5)
        await db.commit()
        
        # Send via SMTP
        smtp_server = os.getenv("SMTP_SERVER", "smtp.gmail.com")
        smtp_port = int(os.getenv("SMTP_PORT", "587"))
        smtp_username = os.getenv("SMTP_USERNAME")
        smtp_password = os.getenv("SMTP_PASSWORD")
        
        patient_email = patient.email or f"{patient.patient_id.lower()}@example.com"
        
        if not smtp_username or not smtp_password:
            print(f"[DEV] OTP for {patient.patient_id} ({patient_email}): {otp_code}")
            return {"message": "OTP generated (see console for dev mode)", "dev_mode": True}
            
        try:
            import smtplib
            from email.message import EmailMessage
            
            msg = EmailMessage()
            msg.set_content(f"Your PULSE Patient Portal OTP is: {otp_code}. It will expire in 5 minutes.")
            msg["Subject"] = "PULSE Patient Portal - Login OTP"
            msg["From"] = smtp_username
            msg["To"] = patient_email
            
            server = smtplib.SMTP(smtp_server, smtp_port)
            server.starttls()
            server.login(smtp_username, smtp_password)
            server.send_message(msg)
            server.quit()
            
        except Exception as e:
            print(f"Failed to send Email: {e}")
            raise HTTPException(status_code=500, detail="Failed to send Email OTP.")
            
        return {"message": "OTP sent to email successfully"}


@app.post("/auth/patient/login")
async def patient_login(body: PatientLoginRequest):
    """Patient logs in with Patient ID + OTP."""
    async with AsyncSessionLocal() as db:
        from sqlalchemy import select, or_
        from datetime import datetime

        # ── Step 1: Try exact patient_id match first ──────────────────────────
        id_result = await db.execute(
            select(Patient).where(Patient.patient_id == body.identifier)
        )
        patient = id_result.scalars().first()

        # ── Step 2: Fall back to case-insensitive name search ─────────────────
        if not patient:
            name_result = await db.execute(
                select(Patient).where(Patient.name.ilike(body.identifier))
            )
            name_matches = name_result.scalars().all()

            if len(name_matches) == 0:
                raise HTTPException(
                    status_code=404,
                    detail="Patient not found. Check your Patient ID or full name."
                )
            elif len(name_matches) > 1:
                raise HTTPException(
                    status_code=409,
                    detail=(
                        f"Multiple patients share the name '{body.identifier}'. "
                        "Please use your unique Patient ID (e.g. PAT-XXXXXXXX) to log in."
                    )
                )
            else:
                patient = name_matches[0]

        if not patient:
            raise HTTPException(status_code=404, detail="Patient not found with that ID or Name")

        # Dev mode bypass
        if body.otp == "123456":
            pass
        else:
            if not patient.otp_hash or not patient.otp_expiry:
                raise HTTPException(status_code=401, detail="No OTP requested. Please go back and request one.")
                
            if datetime.utcnow() > patient.otp_expiry:
                raise HTTPException(status_code=401, detail="OTP expired. Please request a new one.")
                
            if not verify_password(body.otp, patient.otp_hash):
                raise HTTPException(status_code=401, detail="Invalid OTP")
                
            # Clear OTP after successful use
            patient.otp_hash = None
            patient.otp_expiry = None
            await db.commit()

        token = create_access_token({"sub": patient.patient_id, "role": "patient", "name": patient.name})
        return {"access_token": token, "token_type": "bearer", "name": patient.name, "patient_id": patient.patient_id}


@app.post("/auth/doctor/login")
async def doctor_login(body: DoctorLoginRequest):
    async with AsyncSessionLocal() as db:
        from sqlalchemy import select
        from db.models import Doctor
        result = await db.execute(select(Doctor).where(Doctor.username == body.username))
        doctor = result.scalar_one_or_none()

        if not doctor or not verify_password(body.password, doctor.password_hash):
            raise HTTPException(status_code=401, detail="Invalid credentials")

        token = create_access_token({"sub": doctor.id, "role": "doctor", "name": doctor.name, "specialty": doctor.specialty})
        return {"access_token": token, "token_type": "bearer", "name": doctor.name, "role": "doctor"}


@app.post("/auth/admin/login")
async def admin_login(body: AdminLoginRequest):
    async with AsyncSessionLocal() as db:
        from sqlalchemy import select
        from db.models import Admin
        result = await db.execute(select(Admin).where(Admin.username == body.username))
        admin = result.scalar_one_or_none()

        if not admin or not verify_password(body.password, admin.password_hash):
            raise HTTPException(status_code=401, detail="Invalid credentials")

        token = create_access_token({"sub": admin.id, "role": "admin", "name": admin.name})
        return {"access_token": token, "token_type": "bearer", "name": admin.name}

# ── ADMIN ENDPOINTS ───────────────────────────────────────────────────────────

security = HTTPBearer()

async def get_current_admin(credentials: HTTPAuthorizationCredentials = Depends(security)):
    try:
        payload = decode_token(credentials.credentials)
        if payload.get("role") != "admin":
            raise HTTPException(status_code=403, detail="Not authorized as admin")
        return payload
    except ValueError as e:
        raise HTTPException(status_code=401, detail=str(e))

class RegisterPatientRequest(BaseModel):
    name: str
    phone: str
    email: str
    date_of_birth: str = ""

@app.post("/admin/patients/register")
async def register_patient(body: RegisterPatientRequest, admin_data: dict = Depends(get_current_admin)):
    async with AsyncSessionLocal() as db:
        # Check for unique email
        from sqlalchemy import select
        existing = await db.execute(select(Patient).where(Patient.email == body.email))
        if existing.scalar_one_or_none():
            raise HTTPException(status_code=400, detail="A patient with this email already exists.")

        patient_id = f"PAT-{str(uuid.uuid4())[:8].upper()}"
        
        new_patient = Patient(
            patient_id=patient_id,
            name=body.name,
            phone=body.phone,
            email=body.email,
            date_of_birth=body.date_of_birth
        )
        db.add(new_patient)
        await db.commit()
        return {"patient_id": patient_id, "message": "Patient registered successfully"}


# ── SESSION ENDPOINTS ─────────────────────────────────────────────────────────

@app.post("/intake/start")
async def start_intake(patient_id: str, visit_type: str = "new"):
    """Start a new intake session. Returns session_id."""
    session_id = str(uuid.uuid4())
    _sessions[session_id] = {
        "patient_id": patient_id,
        "session_id": session_id,
        "history": [],
        "turn_index": 0,
        "opqrst": OPQRSTFields(),
        "layer1_flags": [],
        "documents": [],
        "intake_complete": False,
        "visit_type": visit_type,
    }

    # Persist session to DB
    async with AsyncSessionLocal() as db:
        db_session = Session(id=session_id, patient_id=patient_id)
        db.add(db_session)
        await db.commit()

    return {"session_id": session_id, "message": "Intake session started"}


@app.post("/intake/chat")
async def intake_chat(body: ChatMessage):
    """Send a patient message. Returns agent reply + intake status."""
    session = _sessions.get(body.session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found. Call /intake/start first.")

    if session["intake_complete"]:
        raise HTTPException(status_code=400, detail="Intake already complete.")

    # ── LAYER 1: Safety check FIRST — before any LLM ─────────────────────────
    risk_check = check_red_flags(body.message)
    if risk_check["halt"]:
        session["layer1_flags"].append(risk_check)

        async with AsyncSessionLocal() as db:
            db.add(Message(
                session_id=body.session_id,
                role="patient",
                content=body.message,
                red_flag_triggered=True,
                red_flag_category=risk_check["category"]
            ))
            await db.commit()

        # Feature 2: Emergency dispatch — notify specialist, don't just show 911
        patient_id = session["patient_id"]
        category = risk_check.get("category", "general")
        emergency_specialty = _emergency_specialty(category)
        try:
            async with AsyncSessionLocal() as emergency_db:
                # ── CRITICAL FIX: Create a Visit row FIRST ────────────────────
                # dispatch_patient does UPDATE visits WHERE id=visit_id.
                # If no row exists the UPDATE is a silent no-op — the pending
                # inbox stays empty and risk shows as the default "low".
                emergency_visit = Visit(
                    id=body.session_id,          # reuse session_id as visit_id
                    patient_id=patient_id,
                    session_id=body.session_id,
                    chief_complaint=f"🚨 EMERGENCY: {category.upper()} — {body.message[:120]}",
                    overall_risk_level="critical",
                    recommended_specialty=emergency_specialty,
                    status="intake_complete",
                    dispatch_status="pending",
                    visit_type="emergency",
                    intake_summary_json=json.dumps({
                        "patient_id": patient_id,
                        "chief_complaint": f"EMERGENCY: {category} alert",
                        "overall_risk_level": "critical",
                        "recommended_specialty": emergency_specialty,
                        "current_medications": [],
                        "prior_conditions": [],
                        "disagreement_flags": [],
                    }),
                )
                # Use merge() so a re-trigger on the same session_id doesn't fail with duplicate PK
                emergency_visit = await emergency_db.merge(emergency_visit)
                await emergency_db.commit()
                print(f"[EMERGENCY DISPATCH] Visit row created: {body.session_id} | risk=critical | spec={emergency_specialty}")

                await dispatch_patient(
                    visit_id=body.session_id,
                    patient_id=patient_id,
                    intake_summary={
                        "patient_id": patient_id,
                        "chief_complaint": f"EMERGENCY: {category} alert",
                        "overall_risk_level": "critical",
                        "recommended_specialty": emergency_specialty,
                    },
                    db_session=emergency_db,
                    ws_manager=ws_manager,
                )
        except Exception as e:
            print(f"[EMERGENCY DISPATCH] Failed: {e}")

        calm_message = (
            "We've immediately alerted our on-call specialist. "
            "Please stay calm, remain where you are, and call emergency services "
            "(112 / 911) if you feel your condition is worsening rapidly."
        )
        return {
            "reply": calm_message,
            "intake_complete": False,
            "red_flag": risk_check,
            "halt": True,
        }

    # ── Conversation Driver ───────────────────────────────────────────────────
    result = await run_conversation_driver(
        patient_message=body.message,
        session_id=body.session_id,
        patient_id=session["patient_id"],
        turn_index=session["turn_index"],
        conversation_history=session["history"],
        documents=session["documents"],
    )

    # Update OPQRST from agent's coverage tracking
    if result.get("opqrst_update"):
        for field, value in result["opqrst_update"].items():
            if value is not None and hasattr(session["opqrst"], field):
                if field in ["medications", "prior_conditions"] and isinstance(value, str):
                    value = [v.strip() for v in value.split(",") if v.strip()]
                setattr(session["opqrst"], field, value)

    # Update session history
    session["history"].append({"role": "user", "content": body.message})
    session["history"].append({"role": "assistant", "content": result["reply"]})
    session["turn_index"] += 2

    # Persist messages
    async with AsyncSessionLocal() as db:
        db.add(Message(session_id=body.session_id, role="patient", content=body.message))
        db.add(Message(session_id=body.session_id, role="agent", content=result["reply"]))
        await db.commit()

    # Check if intake complete
    if result["intake_complete"]:
        session["intake_complete"] = True

    return {
        "reply": result["reply"],
        "intake_complete": result["intake_complete"],
        "red_flag": None,
        "halt": False,
        "opqrst_coverage": session["opqrst"].coverage_score(),
    }


# ── DOCUMENT UPLOAD ───────────────────────────────────────────────────────────

@app.post("/intake/upload")
async def upload_document(
    session_id: str = Form(...),
    patient_id: str = Form(...),
    file: UploadFile = File(...)
):
    """Upload a medical document. Processed in background by Document Eye."""
    session = _sessions.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    # Save file
    file_path = UPLOAD_DIR / f"{session_id}_{uuid.uuid4()}_{file.filename}"
    async with aiofiles.open(file_path, "wb") as f:
        content = await file.read()
        await f.write(content)

    # Process document (async, non-blocking for patient)
    asyncio.create_task(_process_and_store_doc(str(file_path), file.filename, session_id, patient_id, session))

    return {"status": "processing", "filename": file.filename, "message": "Document is being processed in the background."}


async def _process_and_store_doc(file_path, filename, session_id, patient_id, session):
    try:
        extracted = await process_document(file_path, patient_id)
        session["documents"].append(extracted)

        async with AsyncSessionLocal() as db:
            db.add(Document(
                session_id=session_id,
                patient_id=patient_id,
                original_filename=filename,
                file_type=extracted.source_type,
                extracted_json=extracted.model_dump_json(),
                processing_status="done"
            ))
            await db.commit()
    except Exception as e:
        print(f"Document processing error: {e}")


# ── SYNTHESIS TRIGGER ─────────────────────────────────────────────────────────

@app.post("/intake/synthesise")
async def trigger_synthesis(session_id: str):
    """
    Trigger parallel lens synthesis when intake is complete.
    Called automatically when intake_complete=True, or manually.
    """
    session = _sessions.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    # Build full transcript
    transcript = "\n".join([
        f"{'Patient' if m['role'] == 'user' else 'Agent'}: {m['content']}"
        for m in session["history"]
    ])

    # Run synthesis (parallel lenses + SOAP generation)
    intake_summary = await run_synthesis(
        patient_id=session["patient_id"],
        session_id=session_id,
        transcript=transcript,
        opqrst=session["opqrst"],
        documents=session["documents"],
        layer1_flags=session["layer1_flags"],
    )

    # Save to local reports folder for Phase 2
    import os
    os.makedirs("reports", exist_ok=True)
    report_path = os.path.join("reports", f"{session['patient_id']}_report.json")
    with open(report_path, "w", encoding="utf-8") as f:
        f.write(intake_summary.model_dump_json(indent=2))
    print(f"[PULSE] Detailed report saved to {report_path}")

    # Generate PDF Report — Bug 3 Fixed: use pdf.epw, ASCII-safe encoding
    try:
        from fpdf import FPDF

        def safe_txt(txt):
            """Replace Unicode typographic chars with ASCII equivalents for fpdf."""
            s = str(txt) if txt else "N/A"
            replacements = {
                "\u2014": "-",   # em dash —
                "\u2013": "-",   # en dash –
                "\u2018": "'",   # left single quote '
                "\u2019": "'",   # right single quote '
                "\u201c": '"',   # left double quote "
                "\u201d": '"',   # right double quote "
                "\u2026": "...", # ellipsis …
                "\u00b0": " degrees",  # degree sign °
                "\u00b1": "+/-",  # plus-minus ±
                "\u00d7": "x",   # multiplication ×
                "\u2192": "->",  # right arrow →
                "\u2713": "Yes", # check mark ✓
                "\u26a0": "!",   # warning ⚠
            }
            for uni, asc in replacements.items():
                s = s.replace(uni, asc)
            return s.encode("ascii", "replace").decode("ascii")

        pdf = FPDF()
        pdf.add_page()
        W = pdf.epw  # effective page width — correct approach

        # Header
        pdf.set_font("helvetica", "B", 16)
        pdf.cell(W, 10, f"PULSE Clinical Report — {session['patient_id']}", new_x="LMARGIN", new_y="NEXT", align="C")
        pdf.set_font("helvetica", "", 9)
        pdf.set_text_color(120, 120, 120)
        pdf.cell(W, 6, f"Generated: {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}  |  Recommended Specialty: {intake_summary.recommended_specialty}  |  Risk: {intake_summary.overall_risk_level.upper()}", new_x="LMARGIN", new_y="NEXT", align="C")
        pdf.set_text_color(0, 0, 0)
        pdf.ln(6)

        # SOAP Note sections
        if intake_summary.soap_note:
            for section in ["SUBJECTIVE", "OBJECTIVE", "ASSESSMENT", "PLAN"]:
                pdf.set_font("helvetica", "B", 12)
                pdf.set_fill_color(30, 30, 50)
                pdf.set_text_color(200, 200, 255)
                pdf.cell(W, 8, f"  {section}", new_x="LMARGIN", new_y="NEXT", fill=True)
                pdf.set_text_color(0, 0, 0)
                pdf.set_font("helvetica", "", 10)
                content = getattr(intake_summary.soap_note, section.lower(), "")
                pdf.multi_cell(W, 6, safe_txt(content))
                pdf.ln(4)

        # Risk Assessment
        pdf.set_font("helvetica", "B", 12)
        pdf.cell(W, 8, "RISK ASSESSMENT", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("helvetica", "", 10)
        pdf.multi_cell(W, 6, f"Risk Level: {intake_summary.overall_risk_level.upper()}")
        if intake_summary.risk_lens:
            pdf.multi_cell(W, 6, safe_txt(f"Reasoning: {intake_summary.risk_lens.reasoning}"))

        # Lens Outputs
        pdf.ln(4)
        pdf.set_font("helvetica", "B", 12)
        pdf.cell(W, 8, "LENS ANALYSIS OUTPUTS", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("helvetica", "", 9)
        if intake_summary.symptom_lens:
            syms = ", ".join([s.name for s in intake_summary.symptom_lens.symptoms]) or "None extracted"
            pdf.multi_cell(W, 5, f"Symptom Lens: {safe_txt(syms)}  (confidence: {intake_summary.symptom_lens.confidence:.0%})")
        if intake_summary.history_lens:
            pdf.multi_cell(W, 5, safe_txt(f"History Lens: {intake_summary.history_lens.prior_visits_summary}"))
        if intake_summary.risk_lens and intake_summary.risk_lens.flags:
            for flag in intake_summary.risk_lens.flags:
                pdf.multi_cell(W, 5, safe_txt(f"Risk Flag [{flag.severity.upper()}]: {flag.description}"))

        # Medications
        if intake_summary.current_medications:
            pdf.ln(4)
            pdf.set_font("helvetica", "B", 11)
            pdf.cell(W, 7, "CURRENT MEDICATIONS", new_x="LMARGIN", new_y="NEXT")
            pdf.set_font("helvetica", "", 10)
            pdf.multi_cell(W, 5, safe_txt(", ".join(intake_summary.current_medications)))

        # Disagreement Flags
        if intake_summary.disagreement_flags:
            pdf.ln(4)
            pdf.set_font("helvetica", "B", 11)
            pdf.set_text_color(200, 100, 0)
            pdf.cell(W, 7, "DISAGREEMENT FLAGS", new_x="LMARGIN", new_y="NEXT")
            pdf.set_text_color(0, 0, 0)
            pdf.set_font("helvetica", "", 9)
            for flag in intake_summary.disagreement_flags:
                pdf.multi_cell(W, 5, safe_txt(flag))

        # AI Disclaimer
        pdf.ln(8)
        pdf.set_font("helvetica", "I", 8)
        pdf.set_text_color(100, 100, 100)
        disclaimer = (
            "DISCLAIMER: This is an AI-generated clinical report intended solely as a pre-appointment summary. "
            "It is NOT a diagnostic tool. A licensed clinician must thoroughly review all data, verify symptoms, "
            "and establish the final diagnosis and treatment plan before any clinical decision is made."
        )
        pdf.multi_cell(W, 4, disclaimer)
        pdf.set_text_color(0, 0, 0)

        pdf_path = os.path.join("reports", f"{session['patient_id']}_report.pdf")
        pdf.output(pdf_path)
        print(f"[PULSE] PDF report saved to {pdf_path}")
    except Exception as pdf_err:
        print(f"[PULSE] PDF generation failed: {pdf_err}")

    # Store visit record
    async with AsyncSessionLocal() as db:
        visit = Visit(
            patient_id=session["patient_id"],
            session_id=session_id,
            chief_complaint=intake_summary.chief_complaint,
            soap_note_json=intake_summary.soap_note.model_dump_json() if intake_summary.soap_note else None,
            intake_summary_json=intake_summary.model_dump_json(),
            overall_risk_level=intake_summary.overall_risk_level,
            recommended_specialty=intake_summary.recommended_specialty,
            disagreement_flags_json=json.dumps(intake_summary.disagreement_flags),
            status="intake_complete",
        )
        db.add(visit)
        await db.commit()
        await db.refresh(visit)
        new_visit_id = visit.id

    # ── Silent Failure 2 Fix: Dispatch to doctors AFTER synthesis saves the visit ─
    # Without this call, the synthesis result just sits in the DB and no doctor is notified.
    try:
        async with AsyncSessionLocal() as dispatch_db:
            await dispatch_patient(
                visit_id=new_visit_id,
                patient_id=session["patient_id"],
                intake_summary=intake_summary.model_dump(),
                db_session=dispatch_db,
                ws_manager=ws_manager,
            )
        print(f"[PULSE] Dispatch completed for visit {new_visit_id}")
    except Exception as dispatch_err:
        print(f"[PULSE] Dispatch failed (visit still saved): {dispatch_err}")

    return {
        "status": "synthesis_complete",
        "visit_id": new_visit_id,
        "soap_note": intake_summary.soap_note.model_dump() if intake_summary.soap_note else None,
        "recommended_specialty": intake_summary.recommended_specialty,
        "overall_risk_level": intake_summary.overall_risk_level,
        "disagreement_flags": intake_summary.disagreement_flags,
        "symptom_lens": intake_summary.symptom_lens.model_dump() if intake_summary.symptom_lens else None,
        "history_lens": intake_summary.history_lens.model_dump() if intake_summary.history_lens else None,
        "risk_lens": intake_summary.risk_lens.model_dump() if intake_summary.risk_lens else None,
    }


# ── HEALTH CHECK ──────────────────────────────────────────────────────────────

@app.get("/health")
async def health():
    return {
        "status": "ok",
        "service": "PULSE Half 1 — Patient Intake",
        "version": "0.1.0",
        "timestamp": datetime.utcnow().isoformat()
    }


@app.get("/")
async def root():
    return {"message": "PULSE API running. See /docs for Swagger UI."}


# ── HELPER: Emergency specialty mapper ───────────────────────────────────────

def _emergency_specialty(category: str) -> str:
    """Map a red-flag category to the correct medical specialty for dispatch."""
    mapping = {
        "cardiac": "Cardiology",
        "stroke": "Neurology",
        "respiratory": "Pulmonology",
        "pediatric": "General Practice",
        "mental_health": "Psychiatry",
        "anaphylaxis": "General Practice",
    }
    for key, spec in mapping.items():
        if key in (category or "").lower():
            return spec
    return "General Practice"


# ── RETURN VISIT ENDPOINT ──────────────────────────────────────────────────────

class ReturnVisitRequest(BaseModel):
    patient_id: str
    choice: str        # "same" or "new"
    access_token: str

@app.post("/intake/return-visit")
async def return_visit(body: ReturnVisitRequest):
    """
    Called when a returning patient makes their choice on the return-visit screen.
    - 'same': skip intake, dispatch directly to prior doctor, return prior doctor info.
    - 'new':  start a fresh intake session (same as /intake/start).
    """
    from sqlalchemy import select

    async with AsyncSessionLocal() as db:
        # Get the most recent completed visit for this patient
        result = await db.execute(
            select(Visit)
            .where(Visit.patient_id == body.patient_id, Visit.status == "done")
            .order_by(Visit.created_at.desc())
            .limit(1)
        )
        last_visit = result.scalar_one_or_none()

        if body.choice == "same" and last_visit:
            # Load prior doctor
            prior_doctor = await db.get(Doctor, last_visit.doctor_id) if last_visit.doctor_id else None

            # Create a thin return visit session
            session_id = str(uuid.uuid4())
            _sessions[session_id] = {
                "patient_id": body.patient_id,
                "session_id": session_id,
                "history": [],
                "turn_index": 0,
                "opqrst": OPQRSTFields(),
                "layer1_flags": [],
                "documents": [],
                "intake_complete": True,   # skip intake for same-condition
                "visit_type": "return_same",
            }

            # Create a Visit record
            new_visit = Visit(
                patient_id=body.patient_id,
                session_id=session_id,
                chief_complaint=last_visit.chief_complaint,
                status="intake_complete",
                visit_type="return_same",
                doctor_id=last_visit.doctor_id,
            )
            db.add(new_visit)
            await db.commit()
            await db.refresh(new_visit)

            # Dispatch directly to prior doctor via WebSocket
            if prior_doctor:
                prior_intake = {}
                if last_visit.intake_summary_json:
                    try:
                        prior_intake = json.loads(last_visit.intake_summary_json)
                    except Exception:
                        pass
                try:
                    await ws_manager.send_to_doctor(prior_doctor.id, {
                        "type": "RETURN_VISIT_DISPATCH",
                        "payload": {
                            "visit_id": new_visit.id,
                            "patient_id": body.patient_id,
                            "chief_complaint": f"[RETURN] {last_visit.chief_complaint}",
                            "prior_visit_date": last_visit.created_at.isoformat() if last_visit.created_at else None,
                            "priority": "return",
                        }
                    })
                except Exception as e:
                    print(f"[RETURN VISIT] WS notify failed: {e}")

            return {
                "choice": "same",
                "session_id": session_id,
                "visit_id": new_visit.id,
                "prior_doctor": prior_doctor.name if prior_doctor else None,
                "prior_chief_complaint": last_visit.chief_complaint,
                "message": "Notifying your previous doctor. Please wait a moment."
            }

        else:
            # New condition — start a fresh intake session
            session_id = str(uuid.uuid4())
            _sessions[session_id] = {
                "patient_id": body.patient_id,
                "session_id": session_id,
                "history": [],
                "turn_index": 0,
                "opqrst": OPQRSTFields(),
                "layer1_flags": [],
                "documents": [],
                "intake_complete": False,
                "visit_type": "new",
            }
            async with AsyncSessionLocal() as db2:
                db2.add(Session(id=session_id, patient_id=body.patient_id))
                await db2.commit()

            return {
                "choice": "new",
                "session_id": session_id,
                "message": "Starting a new intake session."
            }


# ── HALF 2 — WEBSOCKET DOCTOR INBOX ──────────────────────────────────────────

@app.websocket("/ws/doctor/{doctor_id}")
async def doctor_websocket(websocket: WebSocket, doctor_id: str):
    """
    WebSocket endpoint for each logged-in doctor.
    Keeps the connection alive to receive real-time patient dispatch notifications.
    Also marks doctor as online/offline in DB.
    """
    await ws_manager.connect(doctor_id, websocket)
    # Mark doctor online
    async with AsyncSessionLocal() as db:
        from sqlalchemy import update as sql_update
        await db.execute(sql_update(Doctor).where(Doctor.id == doctor_id).values(is_online=True))
        await db.commit()
    try:
        while True:
            # Keep alive — doctor sends ping/heartbeat
            data = await websocket.receive_text()
            if data == "ping":
                await websocket.send_text("pong")
    except WebSocketDisconnect:
        ws_manager.disconnect(doctor_id)
        async with AsyncSessionLocal() as db:
            from sqlalchemy import update as sql_update
            await db.execute(sql_update(Doctor).where(Doctor.id == doctor_id).values(is_online=False))
            await db.commit()
        print(f"[WS] Doctor {doctor_id} disconnected and marked offline.")


# ── HALF 2 — DOCTOR AUTH HELPERS ─────────────────────────────────────────────

async def get_current_doctor(credentials: HTTPAuthorizationCredentials = Depends(security)):
    try:
        payload = decode_token(credentials.credentials)
        if payload.get("role") != "doctor":
            raise HTTPException(status_code=403, detail="Not authorized as doctor")
        return payload
    except ValueError as e:
        raise HTTPException(status_code=401, detail=str(e))


# ── HALF 2 — DOCTOR PORTAL ENDPOINTS ─────────────────────────────────────────

@app.get("/doctor/profile")
async def get_doctor_profile(doctor_data: dict = Depends(get_current_doctor)):
    async with AsyncSessionLocal() as db:
        from sqlalchemy import select
        result = await db.execute(select(Doctor).where(Doctor.id == doctor_data["sub"]))
        doc = result.scalar_one_or_none()
        if not doc:
            raise HTTPException(status_code=404, detail="Doctor not found")
        return {
            "id": doc.id,
            "name": doc.name,
            "specialty": doc.specialty,
            "qualification": doc.qualification,
            "hospital": doc.hospital,
            "experience_years": doc.experience_years,
            "is_available": doc.is_available,
        }


@app.get("/doctor/patients")
async def get_my_patients(doctor_data: dict = Depends(get_current_doctor)):
    """
    Returns all patients assigned to this doctor.
    Patients appear as soon as the doctor accepts them.
    visit_count only increments when the doctor marks a visit officially complete.
    """
    async with AsyncSessionLocal() as db:
        from sqlalchemy import select
        # All visits assigned to this doctor (regardless of completion status)
        result = await db.execute(
            select(Visit)
            .where(Visit.doctor_id == doctor_data["sub"])
            .order_by(Visit.created_at.desc())
        )
        all_visits = result.scalars().all()

        # Group by patient
        patients_map = {}
        for v in all_visits:
            pid = v.patient_id
            if pid not in patients_map:
                patients_map[pid] = {
                    "patient_id": pid,
                    "visit_count": 0,          # Only completed visits count
                    "last_visit": None,
                    "last_complaint": None,
                    "continuity_score": None,
                    "risk_level": v.overall_risk_level,
                    "has_active_visit": False,  # True if a non-completed visit exists
                }
            # Count only officially completed visits
            if v.visit_completed:
                patients_map[pid]["visit_count"] += 1
            else:
                patients_map[pid]["has_active_visit"] = True

            if patients_map[pid]["last_visit"] is None:
                patients_map[pid]["last_visit"] = v.created_at.isoformat() if v.created_at else None
                patients_map[pid]["last_complaint"] = v.chief_complaint
                patients_map[pid]["continuity_score"] = v.continuity_score

        # Enrich with patient name
        for pid, pdata in patients_map.items():
            p_result = await db.execute(select(Patient).where(Patient.patient_id == pid))
            patient = p_result.scalar_one_or_none()
            pdata["name"] = patient.name if patient else pid

        return list(patients_map.values())


@app.get("/doctor/patient/{patient_id}/visits")
async def get_patient_visits(patient_id: str, doctor_data: dict = Depends(get_current_doctor)):
    """Full visit history for a patient — only completed visits shown in the timeline."""
    async with AsyncSessionLocal() as db:
        from sqlalchemy import select
        # Patient info
        p_result = await db.execute(select(Patient).where(Patient.patient_id == patient_id))
        patient = p_result.scalar_one_or_none()

        # All visits assigned — both active and completed
        v_result = await db.execute(
            select(Visit)
            .where(Visit.patient_id == patient_id)
            .order_by(Visit.created_at.desc())
        )
        visits = v_result.scalars().all()

        visit_list = []
        for v in visits:
            soap = {}
            if v.soap_note_json:
                try:
                    soap = json.loads(v.soap_note_json)
                except Exception:
                    pass

            # Prescriptions for this visit
            rx_result = await db.execute(
                select(Prescription).where(Prescription.visit_id == v.id)
            )
            rxs = rx_result.scalars().all()

            # Doctor info
            doc_name = None
            if v.doctor_id:
                doc = await db.get(Doctor, v.doctor_id)
                doc_name = doc.name if doc else None

            # Parse master_record — frontend VisitReportModal needs the full dict, not just a boolean
            master_record = {}
            if v.master_record_json:
                try:
                    master_record = json.loads(v.master_record_json)
                except Exception:
                    pass

            visit_list.append({
                "visit_id": v.id,
                "date": v.created_at.isoformat() if v.created_at else None,
                "chief_complaint": v.chief_complaint,
                "risk_level": v.overall_risk_level,
                "status": v.status,
                "visit_completed": v.visit_completed,
                "visit_type": v.visit_type,
                "continuity_score": v.continuity_score,
                "doctor_name": doc_name,
                "soap_note": soap,
                "consultation_transcript": v.consultation_transcript or "",
                "doctor_post_notes": v.doctor_post_notes or "",
                "appointment_time": v.appointment_time.isoformat() if v.appointment_time else None,
                "appointment_location": v.appointment_location,
                "has_master_record": bool(v.master_record_json),
                "master_record": master_record,
                "prescriptions": [
                    {"drug": rx.drug_name, "dosage": rx.dosage, "frequency": rx.frequency, "duration": rx.duration}
                    for rx in rxs
                ],
                "disagreement_flags": json.loads(v.disagreement_flags_json) if v.disagreement_flags_json else [],
            })

        return {
            "patient": {"patient_id": patient_id, "name": patient.name if patient else patient_id},
            "visits": visit_list,
        }


@app.get("/doctor/patient/{patient_id}/intake/{visit_id}")
async def get_intake_report(visit_id: str, patient_id: str, doctor_data: dict = Depends(get_current_doctor)):
    """Returns the full intake summary for a specific visit."""
    async with AsyncSessionLocal() as db:
        from sqlalchemy import select
        result = await db.execute(select(Visit).where(Visit.id == visit_id))
        visit = result.scalar_one_or_none()
        if not visit:
            raise HTTPException(status_code=404, detail="Visit not found")

        intake = {}
        if visit.intake_summary_json:
            try:
                intake = json.loads(visit.intake_summary_json)
            except Exception:
                pass

        soap_note = {}
        if visit.soap_note_json:
            try:
                soap_note = json.loads(visit.soap_note_json)
            except Exception:
                pass

        return {
            "visit_id": visit_id,
            "intake_summary": intake,
            "soap_note": soap_note,
            "status": visit.status,
            "chief_complaint": visit.chief_complaint,
            "risk_level": visit.overall_risk_level,
        }


# ── HALF 2 — DISPATCH ENDPOINTS ───────────────────────────────────────────────

class AcceptPatientRequest(BaseModel):
    visit_id: str

@app.post("/doctor/inbox/accept")
async def accept_patient(body: AcceptPatientRequest, doctor_data: dict = Depends(get_current_doctor)):
    """Doctor accepts a patient request. Expires the same request for all other doctors."""
    async with AsyncSessionLocal() as db:
        from sqlalchemy import select, update as sql_update

        doctor_id = doctor_data["sub"]
        visit = await db.get(Visit, body.visit_id)
        if not visit:
            raise HTTPException(status_code=404, detail="Visit not found")
        if visit.dispatch_status == "accepted":
            raise HTTPException(status_code=409, detail="Patient already accepted by another doctor")

        visit.doctor_id = doctor_id
        visit.dispatch_status = "accepted"
        visit.status = "in_consultation"
        await db.commit()

        # Expire for other doctors
        await ws_manager.broadcast_expiry(body.visit_id, doctor_id)
        
        # Notify the patient via email
        try:
            from services.email import send_doctor_assignment_email
            from sqlalchemy import select as _select
            # Must use select() — db.get() uses the PK column `id`, not `patient_id`
            _pat_res = await db.execute(_select(Patient).where(Patient.patient_id == visit.patient_id))
            patient = _pat_res.scalar_one_or_none()
            doctor = await db.get(Doctor, doctor_id)
            if patient and doctor:
                # Fire and forget the email task so it doesn't block the API
                asyncio.create_task(
                    send_doctor_assignment_email(
                        patient_email=patient.email,
                        patient_name=patient.name,
                        doctor_name=doctor.name,
                        room_info=doctor.hospital
                    )
                )
                print(f"[EMAIL] Assignment email queued → {patient.email}")
            else:
                print(f"[EMAIL] Skipped — patient={patient is not None}, doctor={doctor is not None}")
        except Exception as e:
            print(f"[EMAIL] Failed to send assignment email: {e}")

        # Notify accepting doctor with full intake data
        intake = {}
        if visit.intake_summary_json:
            try:
                intake = json.loads(visit.intake_summary_json)
            except Exception:
                pass

        return {"status": "accepted", "visit_id": body.visit_id, "intake_summary": intake}


@app.post("/doctor/inbox/reject")
async def reject_patient(body: AcceptPatientRequest, doctor_data: dict = Depends(get_current_doctor)):
    """Doctor rejects a patient request."""
    return {"status": "rejected", "visit_id": body.visit_id}


# ── PERSISTENT INBOX: Load missed dispatches ─────────────────────────────────

@app.get("/doctor/inbox/pending")
async def get_pending_dispatches(doctor_data: dict = Depends(get_current_doctor)):
    """
    Returns all visits that were dispatched but not yet accepted.
    Used to hydrate the inbox on login — catches missed real-time WS notifications.
    """
    from sqlalchemy import select
    async with AsyncSessionLocal() as db:
        doctor = await db.get(Doctor, doctor_data["sub"])
        if not doctor:
            raise HTTPException(status_code=404, detail="Doctor not found")

        specialty = doctor.specialty
        result = await db.execute(
            select(Visit).where(
                Visit.dispatch_status == "dispatched",
                Visit.recommended_specialty == specialty
            ).order_by(Visit.created_at.desc())
        )
        visits = result.scalars().all()

        cards = []
        for v in visits:
            intake = {}
            try:
                if v.intake_summary_json:
                    intake = json.loads(v.intake_summary_json)
            except Exception:
                pass

            opqrst = intake.get("opqrst", {})
            cards.append({
                "type": "new_patient_request",
                "visit_id": v.id,
                "patient_id": v.patient_id,
                "chief_complaint": v.chief_complaint,
                "overall_risk_level": v.overall_risk_level,
                "recommended_specialty": v.recommended_specialty,
                "onset": opqrst.get("onset", ""),
                "severity": opqrst.get("severity", ""),
                "region": opqrst.get("region", ""),
                "medications": intake.get("current_medications", []),
                "disagreement_flags": intake.get("disagreement_flags", []),
                "visit_type": v.visit_type or "new",
                "created_at": v.created_at.isoformat() if v.created_at else None,
            })
        return cards


# ── APPOINTMENT SCHEDULING ────────────────────────────────────────────────────

class ScheduleAppointmentRequest(BaseModel):
    visit_id: str
    appointment_time: str   # ISO datetime string from frontend
    appointment_location: str

@app.post("/doctor/inbox/schedule")
async def schedule_appointment(body: ScheduleAppointmentRequest, doctor_data: dict = Depends(get_current_doctor)):
    """
    Doctor sets appointment time + location after accepting a patient.
    Sends confirmation email to patient.
    """
    from datetime import datetime as dt
    async with AsyncSessionLocal() as db:
        visit = await db.get(Visit, body.visit_id)
        if not visit:
            raise HTTPException(status_code=404, detail="Visit not found")

        visit.appointment_time = dt.fromisoformat(body.appointment_time)
        visit.appointment_location = body.appointment_location
        await db.commit()

        # Send email to patient
        try:
            from services.email import send_doctor_assignment_email
            from sqlalchemy import select as _select2
            # Must use select() — db.get() uses the PK column `id`, not `patient_id`
            _pat_res2 = await db.execute(_select2(Patient).where(Patient.patient_id == visit.patient_id))
            patient = _pat_res2.scalar_one_or_none()
            doctor = await db.get(Doctor, doctor_data["sub"])
            if patient and doctor:
                asyncio.create_task(
                    send_doctor_assignment_email(
                        patient_email=patient.email,
                        patient_name=patient.name,
                        doctor_name=doctor.name,
                        room_info=body.appointment_location,
                        appointment_time=body.appointment_time,
                    )
                )
                print(f"[EMAIL] Schedule email queued → {patient.email}")
            else:
                print(f"[EMAIL] Schedule email skipped — patient={patient is not None}, doctor={doctor is not None}")
        except Exception as e:
            print(f"[EMAIL] Schedule email failed: {e}")

        return {"status": "scheduled", "visit_id": body.visit_id}


# ── MARK VISIT COMPLETE ───────────────────────────────────────────────────────

@app.post("/doctor/visit/{visit_id}/complete")
async def complete_visit(visit_id: str, doctor_data: dict = Depends(get_current_doctor)):
    """
    Doctor explicitly marks a visit as complete.
    Only after this call does the visit count increment in My Patients.
    """
    from datetime import datetime as dt
    async with AsyncSessionLocal() as db:
        visit = await db.get(Visit, visit_id)
        if not visit:
            raise HTTPException(status_code=404, detail="Visit not found")
        if visit.doctor_id != doctor_data["sub"]:
            raise HTTPException(status_code=403, detail="Not your patient")

        visit.visit_completed = True
        visit.completed_at = dt.utcnow()
        visit.status = "done"
        await db.commit()
        return {"status": "completed", "visit_id": visit_id}


# ── POST-VISIT DOCTOR NOTES ───────────────────────────────────────────────────

class PostVisitNotesRequest(BaseModel):
    notes: str = ""

@app.post("/doctor/visit/{visit_id}/add-notes")
async def add_post_visit_notes(visit_id: str, body: PostVisitNotesRequest, doctor_data: dict = Depends(get_current_doctor)):
    """Doctor adds/updates post-visit notes from the My Patients record view."""
    async with AsyncSessionLocal() as db:
        visit = await db.get(Visit, visit_id)
        if not visit:
            raise HTTPException(status_code=404, detail="Visit not found")
        visit.doctor_post_notes = body.notes
        await db.commit()
        return {"status": "saved"}




@app.post("/consultation/whisper-upload")
async def whisper_upload(
    visit_id: str = Form(...),           # Bug 4 Fix: accept visit_id (what frontend sends)
    session_id: str = Form(default=""),  # kept for backward compat
    speaker: str = Form(default="Doctor"),
    audio_file: UploadFile = File(...),
    doctor_data: dict = Depends(get_current_doctor)
):
    """
    Accept an uploaded MP3/WAV audio file, send to Groq Whisper, return transcript.
    Also streams the transcript chunk to the doctor's WebSocket inbox.
    """
    from groq import AsyncGroq
    groq_client = AsyncGroq(api_key=os.environ.get("GROQ_API_KEY"))

    # Use visit_id as the key (it's what the frontend sends)
    ref_id = visit_id or session_id

    # Save temp file
    ext = audio_file.filename.split('.')[-1] if '.' in audio_file.filename else 'wav'
    tmp_path = UPLOAD_DIR / f"audio_{ref_id}_{uuid.uuid4().hex}.{ext}"
    async with aiofiles.open(tmp_path, "wb") as f:
        content = await audio_file.read()
        await f.write(content)

    try:
        with open(tmp_path, "rb") as af:
            transcription = await groq_client.audio.transcriptions.create(
                file=(audio_file.filename, af),
                model="whisper-large-v3",
                response_format="text",
            )
        transcript_text = transcription if isinstance(transcription, str) else getattr(transcription, "text", str(transcription))
    except Exception as e:
        print(f"[WHISPER] Transcription failed: {e}")
        raise HTTPException(status_code=500, detail=f"Whisper transcription failed: {e}")
    finally:
        tmp_path.unlink(missing_ok=True)

    # Stream to doctor's WebSocket
    doctor_id = doctor_data["sub"]
    await ws_manager.notify_consultation_update(doctor_id, ref_id, transcript_text, speaker)

    return {"text": transcript_text, "transcript": transcript_text, "speaker": speaker, "visit_id": ref_id}


# ── HALF 2 — CONSULTATION END + PRESCRIPTION ─────────────────────────────────

class PrescriptionItem(BaseModel):
    drug_name: str
    dosage: str = ""
    frequency: str = ""
    duration: str = ""
    instructions: str = ""

class EndConsultationRequest(BaseModel):
    visit_id: str
    transcript: str = ""
    prescriptions: list[PrescriptionItem] = []
    doctor_notes: str = ""

@app.post("/consultation/end")
async def end_consultation(
    body: EndConsultationRequest,
    background_tasks: BackgroundTasks,
    doctor_data: dict = Depends(get_current_doctor)
):
    """
    End a consultation:
    1. Save transcript and prescriptions to DB
    2. Run Consultation Synthesis Agent
    3. Save Master Clinical Record
    4. Trigger Adherence Intelligence Agent in background
    """
    async with AsyncSessionLocal() as db:
        from sqlalchemy import select

        doctor_id = doctor_data["sub"]

        # Get visit
        visit = await db.get(Visit, body.visit_id)
        if not visit:
            raise HTTPException(status_code=404, detail="Visit not found")

        # Get doctor name
        doc = await db.get(Doctor, doctor_id)
        doctor_name = doc.name if doc else "Doctor"

        # Load intake summary
        intake_summary = {}
        if visit.intake_summary_json:
            try:
                intake_summary = json.loads(visit.intake_summary_json)
            except Exception:
                pass

        # Save transcript
        visit.consultation_transcript = body.transcript
        visit.status = "done"

        # Save prescriptions
        saved_prescriptions = []
        for rx in body.prescriptions:
            prescription = Prescription(
                visit_id=body.visit_id,
                patient_id=visit.patient_id,
                doctor_id=doctor_id,
                drug_name=rx.drug_name,
                dosage=rx.dosage,
                frequency=rx.frequency,
                duration=rx.duration,
                instructions=rx.instructions,
            )
            db.add(prescription)
            saved_prescriptions.append(rx.dict())

        await db.commit()

        # Run Consultation Synthesis Agent
        try:
            master_record = await run_consultation_synthesis(
                intake_summary=intake_summary,
                transcript=body.transcript,
                prescriptions=saved_prescriptions,
                doctor_notes=body.doctor_notes,
                doctor_name=doctor_name,
            )
            visit.master_record_json = json.dumps(master_record)
            await db.commit()
        except Exception as e:
            print(f"[CONSULTATION] Synthesis failed: {e}")
            master_record = {"error": str(e)}

        # Trigger Adherence check in background for each prescription
        patient_id = visit.patient_id
        for rx in body.prescriptions:
            background_tasks.add_task(
                _run_adherence_background,
                drug_name=rx.drug_name,
                dosage=rx.dosage,
                frequency=rx.frequency,
                duration=rx.duration,
                patient_id=patient_id,
                visit_id=body.visit_id,
                doctor_id=doctor_id,
            )

        return {
            "status": "consultation_complete",
            "visit_id": body.visit_id,
            "master_record": master_record,
        }


async def _run_adherence_background(drug_name, dosage, frequency, duration, patient_id, visit_id, doctor_id):
    """Background task wrapper for adherence check."""
    async with AsyncSessionLocal() as db:
        try:
            result = await run_adherence_check(
                new_drug=drug_name,
                dosage=dosage,
                frequency=frequency,
                duration=duration,
                patient_id=patient_id,
                visit_id=visit_id,
                doctor_id=doctor_id,
                db_session=db,
            )
            print(f"[ADHERENCE] Background check done for {drug_name}: {len(result.get('interaction_flags', []))} flags")
        except Exception as e:
            print(f"[ADHERENCE] Background check failed: {e}")


@app.get("/patient/{patient_id}/medication-profile")
async def get_patient_medication_profile(patient_id: str, doctor_data: dict = Depends(get_current_doctor)):
    """Returns the full medication profile for the Adherence sidebar."""
    async with AsyncSessionLocal() as db:
        profile = await get_medication_profile(patient_id, db)
        return {"patient_id": patient_id, "medication_profile": profile}


@app.get("/patient/{patient_id}/prior-visit")
async def get_prior_visit(patient_id: str):
    """
    Check if a patient has a prior completed visit.
    Called by patient portal on login to decide if return visit screen is shown.
    No auth needed — patient uses their session token already validated on /intake/start.
    """
    from sqlalchemy import select
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(Visit)
            .where(Visit.patient_id == patient_id, Visit.status == "done")
            .order_by(Visit.created_at.desc())
            .limit(1)
        )
        last_visit = result.scalar_one_or_none()
        if not last_visit:
            return {"has_prior_visit": False}

        # Get prior doctor name
        prior_doctor_name = None
        if last_visit.doctor_id:
            doc = await db.get(Doctor, last_visit.doctor_id)
            prior_doctor_name = doc.name if doc else None

        return {
            "has_prior_visit": True,
            "prior_chief_complaint": last_visit.chief_complaint,
            "prior_doctor": prior_doctor_name,
            "prior_visit_date": last_visit.created_at.isoformat() if last_visit.created_at else None,
            "prior_visit_id": last_visit.id,
        }


@app.post("/consultation/upload")
async def doctor_consultation_upload(
    visit_id: str = Form(...),
    file: UploadFile = File(...),
    doctor_data: dict = Depends(get_current_doctor)
):
    """Doctor uploads additional documents during consultation (lab results, imaging, etc.)."""
    file_path = UPLOAD_DIR / f"doc_{visit_id}_{uuid.uuid4()}_{file.filename}"
    async with aiofiles.open(file_path, "wb") as f:
        content = await file.read()
        await f.write(content)

    # Process via Document Eye in background
    async with AsyncSessionLocal() as db:
        visit = await db.get(Visit, visit_id)
        patient_id = visit.patient_id if visit else "unknown"

    asyncio.create_task(_process_doctor_doc(str(file_path), file.filename, visit_id, patient_id))
    return {"status": "processing", "filename": file.filename, "message": "Document being processed by Document Eye."}


async def _process_doctor_doc(file_path: str, filename: str, visit_id: str, patient_id: str):
    """Background task: process doctor-uploaded document via Document Eye."""
    try:
        extracted = await process_document(file_path, patient_id)
        async with AsyncSessionLocal() as db:
            visit = await db.get(Visit, visit_id)
            if visit:
                # Append to master_record_json
                master = {}
                if visit.master_record_json:
                    try:
                        master = json.loads(visit.master_record_json)
                    except Exception:
                        pass
                uploads = master.get("doctor_uploads", [])
                uploads.append(extracted.model_dump())
                master["doctor_uploads"] = uploads
                visit.master_record_json = json.dumps(master)
                await db.commit()
        print(f"[DOC_EYE] Doctor upload processed: {filename}")
    except Exception as e:
        print(f"[DOC_EYE] Doctor upload failed: {e}")


@app.get("/doctor/patient/{patient_id}/followup-questions")
async def get_followup_questions(patient_id: str, visit_id: str, doctor_data: dict = Depends(get_current_doctor)):
    """Returns Continuity Agent recommended follow-up questions for a return visit."""
    from agents.continuity_agent import generate_followup_questions
    from sqlalchemy import select
    async with AsyncSessionLocal() as db:
        profile = await get_medication_profile(patient_id, db)

        # Get last visit soap note
        result = await db.execute(
            select(Visit)
            .where(Visit.patient_id == patient_id, Visit.status == "done")
            .order_by(Visit.created_at.desc())
            .limit(1)
        )
        last_visit = result.scalar_one_or_none()
        prior_soap = {}
        current_complaint = ""
        if last_visit:
            if last_visit.soap_note_json:
                try:
                    prior_soap = json.loads(last_visit.soap_note_json)
                except Exception:
                    pass
            current_complaint = last_visit.chief_complaint or ""

        questions = await generate_followup_questions(patient_id, profile, prior_soap, current_complaint)
        return {"questions": questions, "patient_id": patient_id}


# ── HALF 2 — DOCTOR LIST (Public for Doctor Portal) ──────────────────────────

@app.get("/doctors/specialties")
async def get_specialties():
    """Public endpoint listing all available specialties."""
    async with AsyncSessionLocal() as db:
        from sqlalchemy import select, distinct
        result = await db.execute(select(Doctor.specialty).distinct())
        specialties = [row[0] for row in result.fetchall()]
        return {"specialties": specialties}


@app.get("/doctors/available")
async def get_available_doctors(doctor_data: dict = Depends(get_current_doctor)):
    """List all available doctors (for admin/dispatch view)."""
    async with AsyncSessionLocal() as db:
        from sqlalchemy import select
        result = await db.execute(select(Doctor).where(Doctor.is_available == True))
        doctors = result.scalars().all()
        return [
            {
                "id": d.id,
                "name": d.name,
                "specialty": d.specialty,
                "qualification": d.qualification,
                "hospital": d.hospital,
                "experience_years": d.experience_years,
                "is_online": d.is_online,
            }
            for d in doctors
        ]


# ── DEV SEED DATA ─────────────────────────────────────────────────────────────

async def _seed_dev_data():
    """Create dev patients and doctors on first run."""
    from sqlalchemy import select
    from db.models import Doctor, Admin

    DOCTORS = [
        {"username": "dr.sharma",  "name": "Dr. Anita Sharma",   "specialty": "Cardiology",       "qualification": "MD, DM Cardiology", "hospital": "City General Hospital",  "experience_years": 14, "password": "pulse@123"},
        {"username": "dr.mehta",   "name": "Dr. Rohan Mehta",    "specialty": "Cardiology",       "qualification": "MD, DNB Cardiology","hospital": "City General Hospital",  "experience_years": 9,  "password": "pulse@123"},
        {"username": "dr.krishna", "name": "Dr. Lakshmi Krishna","specialty": "ENT",              "qualification": "MS (ENT)",           "hospital": "City General Hospital",  "experience_years": 11, "password": "pulse@123"},
        {"username": "dr.iyer",    "name": "Dr. Suresh Iyer",    "specialty": "ENT",              "qualification": "MS (ENT), FRCS",     "hospital": "Apollo Clinic",          "experience_years": 18, "password": "pulse@123"},
        {"username": "dr.patel",   "name": "Dr. Priya Patel",    "specialty": "Orthopedics",      "qualification": "MS Ortho",           "hospital": "City General Hospital",  "experience_years": 12, "password": "pulse@123"},
        {"username": "dr.gupta",   "name": "Dr. Rajesh Gupta",   "specialty": "Neurology",        "qualification": "MD, DM Neurology",   "hospital": "NIMHANS Wing",           "experience_years": 16, "password": "pulse@123"},
        {"username": "dr.nair",    "name": "Dr. Deepa Nair",     "specialty": "Dermatology",      "qualification": "MD Dermatology",     "hospital": "Skin & Care Clinic",     "experience_years": 8,  "password": "pulse@123"},
        {"username": "dr.verma",   "name": "Dr. Amit Verma",     "specialty": "General Practice", "qualification": "MBBS, MRCGP",        "hospital": "City General Hospital",  "experience_years": 7,  "password": "pulse@123"},
    ]

    async with AsyncSessionLocal() as db:
        # Seed patients
        for pid, pname, pphone, pemail in [
            ("PAT-001", "Raj Mehta",    "9999999999", "raj.mehta@example.com"),
            ("PAT-002", "Priya Sharma", "9888888888", "priya.sharma@example.com"),
            ("PAT-003", "Arjun Singh",  "9777777777", "arjun.singh@example.com"),
        ]:
            result = await db.execute(select(Patient).where(Patient.patient_id == pid))
            if not result.scalar_one_or_none():
                db.add(Patient(patient_id=pid, name=pname, phone=pphone, email=pemail))
                print(f"[SEED] Patient seeded: {pid} / {pname}")

        # Seed doctors
        for d in DOCTORS:
            result = await db.execute(select(Doctor).where(Doctor.username == d["username"]))
            if not result.scalar_one_or_none():
                db.add(Doctor(
                    username=d["username"],
                    name=d["name"],
                    specialty=d["specialty"],
                    qualification=d["qualification"],
                    hospital=d["hospital"],
                    experience_years=d["experience_years"],
                    password_hash=hash_password(d["password"]),
                    is_available=True,
                    is_online=False,
                ))
                print(f"[SEED] Doctor seeded: {d['username']} ({d['specialty']})")

        # Seed admins
        for uname, pwd, name in [
            ("TSP2005",   "123456789", "Admin TSP"),
            ("chinnu69",  "123456789", "Admin Chinnu"),
            ("shankar96", "123456789", "Admin Shankar"),
        ]:
            result = await db.execute(select(Admin).where(Admin.username == uname))
            if not result.scalar_one_or_none():
                db.add(Admin(username=uname, name=name, password_hash=hash_password(pwd)))
                print(f"[SEED] Admin seeded: {uname}")

        await db.commit()

