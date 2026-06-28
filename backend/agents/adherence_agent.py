"""
PULSE — Adherence Intelligence Agent (Agent 9)
Activates after every prescription is stored.
- Normalises drug name via RxNorm API
- Checks new prescription against full medication history using OpenFDA
- Flags interactions with severity and description
- Builds/updates medication profile in DB
"""
import httpx
import asyncio
from typing import Optional


RXNORM_BASE = "https://rxnav.nlm.nih.gov/REST"
OPENFDA_BASE = "https://api.fda.gov/drug"


async def normalize_drug_rxnorm(drug_name: str) -> Optional[str]:
    """
    Normalize a drug name to its RxNorm concept ID (RXCUI).
    Returns the normalized concept name, or original name if not found.
    FIXED: Increased timeout from 8s to 15s to prevent premature termination on slow networks.
    FIXED: Added response validation to prevent KeyError on malformed API responses.
    """
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(
                f"{RXNORM_BASE}/rxcui.json",
                params={"name": drug_name, "search": 1}
            )
            if resp.status_code == 200:
                data = resp.json()
                id_group = data.get("idGroup", {})
                if not id_group:
                    return drug_name
                rxcui = id_group.get("rxnormId", [None])[0]
                if rxcui:
                    # Get display name
                    name_resp = await client.get(f"{RXNORM_BASE}/rxcui/{rxcui}/property.json?propName=RxNorm%20Name")
                    if name_resp.status_code == 200:
                        prop_group = name_resp.json().get("propConceptGroup", {})
                        props = prop_group.get("propConcept", [])
                        if props and isinstance(props, list) and len(props) > 0:
                            return props[0].get("propValue", drug_name)
    except asyncio.TimeoutError:
        print(f"[ADHERENCE] RxNorm lookup timeout for '{drug_name}' - using fallback")
    except Exception as e:
        print(f"[ADHERENCE] RxNorm lookup failed for '{drug_name}': {e}")
    return drug_name


async def check_drug_interactions(drug_name: str, existing_drugs: list[str]) -> list[dict]:
    """
    Check for drug-drug interactions using OpenFDA API (free, no key).
    Returns a list of interaction flags with severity and description.
    """
    flags = []
    if not existing_drugs:
        return flags

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            for existing in existing_drugs:
                if existing.lower() == drug_name.lower():
                    continue

                # OpenFDA drug label search for interactions
                query = f'"{drug_name}" AND "{existing}"'
                try:
                    resp = await client.get(
                        f"{OPENFDA_BASE}/label.json",
                        params={
                            "search": f"drug_interactions:{query}",
                            "limit": 1
                        }
                    )

                    if resp.status_code == 200:
                        results = resp.json().get("results", [])
                        if results and isinstance(results, list):
                            drug_interactions = results[0].get("drug_interactions", [])
                            if drug_interactions and isinstance(drug_interactions, list) and len(drug_interactions) > 0:
                                interaction_text = drug_interactions[0][:400]
                                if interaction_text and isinstance(interaction_text, str):
                                    # Simple severity heuristic based on keywords
                                    text_lower = interaction_text.lower()
                                    if any(w in text_lower for w in ["contraindicated", "avoid", "fatal", "severe", "life-threatening"]):
                                        severity = "severe"
                                    elif any(w in text_lower for w in ["caution", "monitor", "reduce", "increase", "adjust"]):
                                        severity = "moderate"
                                    else:
                                        severity = "mild"

                                    flags.append({
                                        "drug_a": drug_name,
                                        "drug_b": existing,
                                        "severity": severity,
                                        "description": interaction_text,
                                        "source": "OpenFDA"
                                    })
                    elif resp.status_code == 404:
                        pass  # No interaction data found — not an error
                    else:
                        print(f"[ADHERENCE] OpenFDA returned {resp.status_code} for {drug_name} x {existing}")
                except asyncio.TimeoutError:
                    print(f"[ADHERENCE] Timeout checking interactions for {drug_name} x {existing}")
                except Exception as inner_e:
                    print(f"[ADHERENCE] Error checking {drug_name} x {existing}: {inner_e}")

    except Exception as e:
        print(f"[ADHERENCE] OpenFDA check failed: {e}")

    return flags


async def run_adherence_check(
    new_drug: str,
    dosage: str,
    frequency: str,
    duration: str,
    patient_id: str,
    visit_id: str,
    doctor_id: str,
    db_session
) -> dict:
    """
    Full adherence intelligence pipeline:
    1. Normalize drug name via RxNorm
    2. Load full medication history from DB
    3. Run OpenFDA interaction check
    4. Update Prescription record with interaction flags
    5. Return results for doctor portal sidebar
    """
    from sqlalchemy import select
    from db.models import Prescription

    print(f"[ADHERENCE] Running check for '{new_drug}' — patient {patient_id}")

    # Step 1: Normalize
    normalized_name = await normalize_drug_rxnorm(new_drug)
    print(f"[ADHERENCE] Normalized '{new_drug}' → '{normalized_name}'")

    # Step 2: Load existing medications for this patient
    result = await db_session.execute(
        select(Prescription)
        .where(Prescription.patient_id == patient_id)
        .order_by(Prescription.created_at.desc())
    )
    past_prescriptions = result.scalars().all()
    existing_drugs = list(set([p.drug_name for p in past_prescriptions if p.drug_name.lower() != new_drug.lower()]))

    # Step 3: OpenFDA interaction check
    interaction_flags = await check_drug_interactions(normalized_name, existing_drugs)
    if interaction_flags:
        print(f"[ADHERENCE] ⚠ {len(interaction_flags)} interactions found for '{new_drug}'")
    else:
        print(f"[ADHERENCE] ✓ No interactions found for '{new_drug}'")

    # Step 4: Update prescription record with RxNorm name and interaction flags
    import json
    result2 = await db_session.execute(
        select(Prescription)
        .where(Prescription.visit_id == visit_id, Prescription.drug_name == new_drug)
        .order_by(Prescription.created_at.desc())
        .limit(1)
    )
    rx = result2.scalar_one_or_none()
    if rx:
        rx.drug_name_rxnorm = normalized_name
        rx.interaction_flags_json = json.dumps(interaction_flags)
        await db_session.commit()

    return {
        "drug_name": new_drug,
        "drug_name_rxnorm": normalized_name,
        "interaction_flags": interaction_flags,
        "existing_medications": existing_drugs,
        "status": "checked"
    }


async def get_medication_profile(patient_id: str, db_session) -> list[dict]:
    """
    Build the full medication profile for the Adherence sidebar in the doctor portal.
    Returns all prescriptions for this patient across all visits.
    """
    from sqlalchemy import select
    from db.models import Prescription, Visit, Doctor
    import json

    result = await db_session.execute(
        select(Prescription, Visit, Doctor)
        .join(Visit, Prescription.visit_id == Visit.id)
        .join(Doctor, Prescription.doctor_id == Doctor.id)
        .where(Prescription.patient_id == patient_id)
        .order_by(Prescription.created_at.desc())
    )

    profile = []
    for rx, visit, doc in result.fetchall():
        flags = []
        if rx.interaction_flags_json:
            try:
                flags = json.loads(rx.interaction_flags_json)
            except Exception:
                pass

        profile.append({
            "drug_name": rx.drug_name,
            "drug_name_rxnorm": rx.drug_name_rxnorm or rx.drug_name,
            "dosage": rx.dosage,
            "frequency": rx.frequency,
            "duration": rx.duration,
            "instructions": rx.instructions,
            "prescribed_by": doc.name,
            "prescribed_on": rx.created_at.isoformat() if rx.created_at else None,
            "visit_id": rx.visit_id,
            "interaction_flags": flags,
        })

    return profile
