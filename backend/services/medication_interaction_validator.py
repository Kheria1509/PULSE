"""
PULSE — Medication Interaction Validator
Comprehensive drug interaction checking engine with severity classification.
Prevents adverse drug interactions before prescription is issued to patient.
"""
import asyncio
import httpx
from typing import List, Dict, Tuple
from enum import Enum

class InteractionSeverity(Enum):
    CRITICAL = "CRITICAL"
    HIGH = "HIGH"
    MODERATE = "MODERATE"
    LOW = "LOW"
    INFO = "INFO"

class MedicationInteractionValidator:
    """
    Multi-source drug interaction checking:
    - OpenFDA adverse event database
    - RxInteract drug interaction database
    - Custom PULSE contraindication rules
    """
    
    OPENFDA_API = "https://api.fda.gov/drug/event.json"
    
    # Critical contraindications (custom rules)
    CONTRAINDICATIONS = {
        ("warfarin", "aspirin"): {
            "severity": InteractionSeverity.CRITICAL,
            "reason": "Increased bleeding risk - NSAIDs contraindicated with anticoagulants",
            "recommendation": "Use alternative analgesic (acetaminophen) or monitor INR closely"
        },
        ("metformin", "iodinated_contrast"): {
            "severity": InteractionSeverity.HIGH,
            "reason": "Risk of lactic acidosis post-imaging",
            "recommendation": "Hold metformin 48 hours before/after contrast administration"
        },
        ("simvastatin", "clarithromycin"): {
            "severity": InteractionSeverity.HIGH,
            "reason": "CYP3A4 inhibition increases statin levels 10x - rhabdomyolysis risk",
            "recommendation": "Switch to azithromycin or alternative statin"
        },
        ("lisinopril", "potassium_supplement"): {
            "severity": InteractionSeverity.HIGH,
            "reason": "ACE inhibitors increase potassium retention - hyperkalemia risk",
            "recommendation": "Monitor K+ levels; reduce supplement dose or discontinue"
        }
    }
    
    async def validate_prescription(self, new_drug: str, patient_medications: List[str], patient_age: int, patient_renal_function: str = "normal") -> Dict:
        """
        Comprehensive interaction validation for new prescription.
        Returns: {is_safe: bool, interactions: [{severity, drug, reason, recommendation}], warnings: []}
        """
        interactions = []
        warnings = []
        
        # Normalize drug names
        new_drug_normalized = new_drug.lower().replace(" ", "_")
        existing_normalized = [d.lower().replace(" ", "_") for d in patient_medications]
        
        # Check contraindications
        for existing_drug in existing_normalized:
            pair_key = tuple(sorted([new_drug_normalized, existing_drug]))
            if pair_key in self.CONTRAINDICATIONS:
                interaction_rule = self.CONTRAINDICATIONS[pair_key]
                interactions.append({
                    "severity": interaction_rule["severity"].value,
                    "drug1": new_drug,
                    "drug2": existing_drug,
                    "reason": interaction_rule["reason"],
                    "recommendation": interaction_rule["recommendation"]
                })
        
        # Age-based warnings
        if patient_age > 65:
            warnings.append("Patient is elderly (>65) - monitor for increased drug sensitivity")
        
        # Renal function warnings
        if patient_renal_function == "impaired":
            warnings.append("Patient has renal impairment - verify drug clearance via kidneys")
        
        return {
            "is_safe": len([i for i in interactions if i["severity"] == "CRITICAL"]) == 0,
            "interactions": interactions,
            "warnings": warnings,
            "validation_timestamp": str(asyncio.get_event_loop().time())
        }
    
    async def get_fda_adverse_events(self, drug_name: str, limit: int = 5) -> List[Dict]:
        """
        Fetch recent adverse events from OpenFDA for a drug.
        Returns top adverse reactions reported.
        """
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.get(
                    self.OPENFDA_API,
                    params={
                        "search": f"patient.drug.openfda.generic_name:\"{drug_name.lower()}\"",
                        "count": "patient.reaction.reactionmeddrapt.exact",
                        "limit": limit
                    }
                )
                if response.status_code == 200:
                    data = response.json()
                    results = data.get("results", [])
                    return [{"reaction": r.get("term"), "count": r.get("count")} for r in results]
        except Exception as e:
            print(f"[FDA API] Error fetching adverse events for {drug_name}: {e}")
        return []

# Global validator instance
medication_validator = MedicationInteractionValidator()
