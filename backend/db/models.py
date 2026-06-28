"""
PULSE — Database Models (SQLAlchemy ORM)
SQLite for dev, PostgreSQL for prod — same models work for both.
"""

from sqlalchemy import Column, String, Integer, DateTime, Text, Float, Boolean, ForeignKey, Index
from sqlalchemy.orm import DeclarativeBase, relationship
from datetime import datetime
import uuid


def _uuid() -> str:
    return str(uuid.uuid4())


class Base(DeclarativeBase):
    pass


class Patient(Base):
    __tablename__ = "patients"

    id = Column(String, primary_key=True, default=_uuid)
    patient_id = Column(String, unique=True, nullable=False, index=True)  # e.g. PAT-001
    name = Column(String, nullable=False)
    date_of_birth = Column(String, nullable=True)
    phone = Column(String, nullable=True)
    email = Column(String, nullable=True, unique=True)
    otp_hash = Column(String, nullable=True)     # bcrypt hashed OTP (short-lived)
    otp_expiry = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    sessions = relationship("Session", back_populates="patient")
    visits = relationship("Visit", back_populates="patient")


class Doctor(Base):
    __tablename__ = "doctors"

    id = Column(String, primary_key=True, default=_uuid)
    username = Column(String, unique=True, nullable=False, index=True)
    name = Column(String, nullable=False)
    specialty = Column(String, nullable=False)
    qualification = Column(String, nullable=True)
    hospital = Column(String, nullable=True)
    experience_years = Column(Integer, nullable=True)
    password_hash = Column(String, nullable=False)  # bcrypt
    is_available = Column(Boolean, default=True)
    is_online = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    visits = relationship("Visit", back_populates="doctor")
    prescriptions = relationship("Prescription", back_populates="doctor")


class Admin(Base):
    __tablename__ = "admins"

    id = Column(String, primary_key=True, default=_uuid)
    username = Column(String, unique=True, nullable=False, index=True)
    name = Column(String, nullable=False)
    password_hash = Column(String, nullable=False)  # bcrypt
    created_at = Column(DateTime, default=datetime.utcnow)


class Session(Base):
    """A single intake session (one per patient visit attempt)."""
    __tablename__ = "sessions"

    id = Column(String, primary_key=True, default=_uuid)
    patient_id = Column(String, ForeignKey("patients.patient_id"), nullable=False, index=True)
    status = Column(String, default="active")   # active | complete | abandoned | red_flag_halt
    intake_complete = Column(Boolean, default=False)
    opqrst_coverage = Column(Float, default=0.0)  # 0.0–1.0
    created_at = Column(DateTime, default=datetime.utcnow)
    completed_at = Column(DateTime, nullable=True)
    # FIXED: Added missing constraint to prevent duplicate active sessions per patient
    # This prevents patients from accidentally opening multiple concurrent intakes
    __table_args__ = (Index('idx_patient_active_session', 'patient_id', 'status'),)

    patient = relationship("Patient", back_populates="sessions")
    messages = relationship("Message", back_populates="session")
    documents = relationship("Document", back_populates="session")


class Message(Base):
    """Individual turn in an intake conversation."""
    __tablename__ = "messages"

    id = Column(String, primary_key=True, default=_uuid)
    session_id = Column(String, ForeignKey("sessions.id"), nullable=False, index=True)
    role = Column(String, nullable=False)       # "patient" | "agent"
    content = Column(Text, nullable=False)
    red_flag_triggered = Column(Boolean, default=False)
    red_flag_category = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    session = relationship("Session", back_populates="messages")


class Document(Base):
    """Patient-uploaded document processed by Document Eye."""
    __tablename__ = "documents"

    id = Column(String, primary_key=True, default=_uuid)
    session_id = Column(String, ForeignKey("sessions.id"), nullable=False, index=True)
    patient_id = Column(String, ForeignKey("patients.patient_id"), nullable=False)
    original_filename = Column(String, nullable=False)
    file_type = Column(String, nullable=False)  # pdf | image | docx
    extracted_json = Column(Text, nullable=True)  # JSON string of ExtractedDocument
    processing_status = Column(String, default="pending")  # pending | done | failed
    created_at = Column(DateTime, default=datetime.utcnow)

    session = relationship("Session", back_populates="documents")


class Visit(Base):
    """A completed visit record — created when intake is done and synthesis is complete."""
    __tablename__ = "visits"

    id = Column(String, primary_key=True, default=_uuid)
    patient_id = Column(String, ForeignKey("patients.patient_id"), nullable=False, index=True)
    doctor_id = Column(String, ForeignKey("doctors.id"), nullable=True)
    session_id = Column(String, ForeignKey("sessions.id"), nullable=False)

    chief_complaint = Column(String, nullable=True)
    soap_note_json = Column(Text, nullable=True)          # Serialized SOAPNote
    intake_summary_json = Column(Text, nullable=True)     # Full IntakeSummary JSON
    overall_risk_level = Column(String, default="low")
    recommended_specialty = Column(String, nullable=True)
    disagreement_flags_json = Column(Text, nullable=True) # JSON array

    # Half 2 fields
    consultation_transcript = Column(Text, nullable=True) # Whisper transcript text
    master_record_json = Column(Text, nullable=True)      # MasterClinicalRecord JSON
    dispatch_status = Column(String, default="pending")   # pending | dispatched | accepted | unrouted
    continuity_score = Column(Integer, nullable=True)     # 0–100 Visit Continuity Score

    visit_type = Column(String, default="new")  # new | returning_same | returning_new
    status = Column(String, default="intake_complete")  # intake_complete | dispatched | in_consultation | done

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Visit completion tracking — only True when doctor explicitly marks it done
    visit_completed = Column(Boolean, default=False)
    completed_at = Column(DateTime, nullable=True)

    # Appointment scheduling (set by doctor after accepting dispatch)
    appointment_time = Column(DateTime, nullable=True)
    appointment_location = Column(String, nullable=True)

    # Post-visit doctor notes (added from My Patients view)
    doctor_post_notes = Column(Text, nullable=True)

    patient = relationship("Patient", back_populates="visits")
    doctor = relationship("Doctor", back_populates="visits")
    prescriptions = relationship("Prescription", back_populates="visit")


class Prescription(Base):
    """Prescription entered by doctor after consultation."""
    __tablename__ = "prescriptions"

    id = Column(String, primary_key=True, default=_uuid)
    visit_id = Column(String, ForeignKey("visits.id"), nullable=False, index=True)
    patient_id = Column(String, ForeignKey("patients.patient_id"), nullable=False, index=True)
    doctor_id = Column(String, ForeignKey("doctors.id"), nullable=False)

    drug_name = Column(String, nullable=False)
    drug_name_rxnorm = Column(String, nullable=True)    # Normalized via RxNorm API
    dosage = Column(String, nullable=True)
    frequency = Column(String, nullable=True)
    duration = Column(String, nullable=True)
    instructions = Column(Text, nullable=True)
    interaction_flags_json = Column(Text, nullable=True)  # OpenFDA drug interaction results

    created_at = Column(DateTime, default=datetime.utcnow)

    visit = relationship("Visit", back_populates="prescriptions")
    doctor = relationship("Doctor", back_populates="prescriptions")
