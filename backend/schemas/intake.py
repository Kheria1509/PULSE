"""
PULSE — Pydantic Schemas (Half 1)
All agent output shapes + API request/response models.
"""

from __future__ import annotations
from pydantic import BaseModel, Field
from typing import Optional, Literal
from datetime import datetime


# ── Auth schemas ─────────────────────────────────────────────────────────────

class PatientLoginRequest(BaseModel):
    patient_id: str
    otp: str

class DoctorLoginRequest(BaseModel):
    username: str
    password: str

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: Literal["patient", "doctor"]


# ── Chat / Intake schemas ─────────────────────────────────────────────────────

class ChatMessage(BaseModel):
    patient_id: str
    session_id: str
    message: str

class ChatResponse(BaseModel):
    reply: str
    intake_complete: bool = False
    red_flag: Optional[RedFlagAlert] = None


class RedFlagAlert(BaseModel):
    halt: bool
    category: Optional[str]
    severity: Optional[str]
    instructions: str
    matched_patterns: list[str]

# Fix forward reference
ChatResponse.model_rebuild()


# ── Agent output schemas ──────────────────────────────────────────────────────

class OPQRSTFields(BaseModel):
    """Tracks which intake fields have been covered."""
    onset: Optional[str] = None             # When did it start?
    provocation: Optional[str] = None       # What makes it better/worse?
    quality: Optional[str] = None           # How does it feel? (sharp, dull, burning)
    region: Optional[str] = None            # Where exactly? Does it radiate?
    severity: Optional[int] = None          # 1-10 scale
    timing: Optional[str] = None            # Constant? Intermittent? Getting worse?
    medications: Optional[list[str]] = None # Current medications
    prior_conditions: Optional[list[str]] = None  # Prior conditions

    def coverage_score(self) -> float:
        """Returns 0.0–1.0 representing how complete the intake is."""
        fields = [
            self.onset, self.provocation, self.quality,
            self.region, self.severity, self.timing,
            self.medications, self.prior_conditions
        ]
        filled = sum(1 for f in fields if f is not None)
        return filled / len(fields)

    def is_complete(self, threshold: float = 0.75) -> bool:
        return self.coverage_score() >= threshold


class ExtractedDocument(BaseModel):
    """Output from Document Eye agent."""
    source_filename: str
    source_type: Literal["pdf", "image", "docx", "unknown"]
    medications: list[str] = Field(default_factory=list)
    diagnoses: list[str] = Field(default_factory=list)
    dosages: list[str] = Field(default_factory=list)
    dates: list[str] = Field(default_factory=list)
    raw_text: str = ""
    extraction_method: Literal["local_ocr", "groq_vision", "pymupdf"] = "local_ocr"
    confidence: float = Field(ge=0.0, le=1.0, default=1.0)


class SymptomLensOutput(BaseModel):
    """Output from Symptom Lens agent."""
    symptoms: list[SymptomEntry] = Field(default_factory=list)
    icd10_candidates: list[str] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0, default=0.8)
    method_used: Literal["local_ner", "groq_70b", "hybrid"] = "hybrid"


class SymptomEntry(BaseModel):
    name: str
    body_part: Optional[str] = None
    severity: Optional[int] = Field(None, ge=1, le=10)
    onset: Optional[str] = None
    character: Optional[str] = None  # sharp, dull, burning, crushing
    aggravating_factors: list[str] = Field(default_factory=list)
    relieving_factors: list[str] = Field(default_factory=list)


class HistoryLensOutput(BaseModel):
    """Output from History Lens agent."""
    prior_conditions: list[str] = Field(default_factory=list)
    active_medications: list[str] = Field(default_factory=list)
    allergies: list[str] = Field(default_factory=list)
    prior_visits_summary: str = ""
    relevant_prior_episodes: list[str] = Field(default_factory=list)
    snomed_concepts: list[str] = Field(default_factory=list)


class RiskLensOutput(BaseModel):
    """Output from Risk Lens full-pass agent."""
    risk_level: Literal["low", "moderate", "high", "critical"] = "low"
    flags: list[RiskFlag] = Field(default_factory=list)
    reasoning: str = ""
    nice_guideline_refs: list[str] = Field(default_factory=list)
    layer1_triggered: bool = False
    layer1_category: Optional[str] = None


class RiskFlag(BaseModel):
    flag_type: str
    description: str
    severity: Literal["info", "advisory", "warning", "critical"]
    source: Literal["yaml_rule", "groq_8b", "pattern_match"]


class SOAPNote(BaseModel):
    """Standard SOAP clinical note structure."""
    subjective: str      # Patient's reported symptoms and history
    objective: str       # Objective findings from documents and structured data
    assessment: str      # Assessment from lens synthesis
    plan: str            # Recommended next steps / specialty referral
    disagreement_flags: list[str] = Field(default_factory=list)


class IntakeSummary(BaseModel):
    """Final output of Half 1 — the handoff to Half 2."""
    patient_id: str
    session_id: str
    visit_timestamp: datetime = Field(default_factory=datetime.utcnow)

    # Core intake data
    chief_complaint: str
    opqrst: OPQRSTFields
    current_medications: list[str] = Field(default_factory=list)
    prior_conditions: list[str] = Field(default_factory=list)
    allergies: list[str] = Field(default_factory=list)

    # Lens outputs
    symptom_lens: Optional[SymptomLensOutput] = None
    history_lens: Optional[HistoryLensOutput] = None
    risk_lens: Optional[RiskLensOutput] = None

    # Document extractions
    documents: list[ExtractedDocument] = Field(default_factory=list)

    # Final synthesis
    soap_note: Optional[SOAPNote] = None
    recommended_specialty: Optional[str] = None
    disagreement_flags: list[str] = Field(default_factory=list)
    overall_risk_level: Literal["low", "moderate", "high", "critical"] = "low"

    # Fix nested forward refs
    model_config = {"arbitrary_types_allowed": True}


# Fix forward references
SymptomLensOutput.model_rebuild()
RiskLensOutput.model_rebuild()
