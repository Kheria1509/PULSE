"""
PULSE — Phase 1: Safety Layer
YAML-based deterministic red-flag rule engine.
Runs as middleware BEFORE every LLM call — no exceptions.
"""

import re
import yaml
from pathlib import Path

# ── Load rules once at import time ──────────────────────────────────────────
_RULES_PATH = Path(__file__).parent.parent / "rules" / "red_flags.yaml"

def _load_rules() -> dict:
    with open(_RULES_PATH, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)

_RULES = _load_rules()


def check_red_flags(patient_message: str) -> dict:
    """
    Run Layer 1 safety check on a patient message.
    
    Returns:
        {
            "halt": bool,           # True = stop everything, show emergency instructions
            "category": str | None, # e.g. "CARDIAC", "STROKE"
            "instructions": str,    # What to show the patient if halt=True
            "matched_patterns": list[str]
        }
    """
    text = patient_message.lower()
    matched = []

    for category, config in _RULES["red_flags"].items():
        patterns = config.get("patterns", [])
        threshold = config.get("min_matches", 1)

        matches_found = []
        for pattern in patterns:
            if re.search(pattern, text, re.IGNORECASE):
                matches_found.append(pattern)

        if len(matches_found) >= threshold:
            matched.append({
                "category": category,
                "severity": config.get("severity", "CRITICAL"),
                "instructions": config.get("instructions", _RULES["default_emergency_instructions"]),
                "matched_patterns": matches_found
            })

    if matched:
        # Return the highest-severity match
        top = matched[0]
        return {
            "halt": True,
            "category": top["category"],
            "severity": top["severity"],
            "instructions": top["instructions"],
            "matched_patterns": top["matched_patterns"]
        }

    return {
        "halt": False,
        "category": None,
        "severity": None,
        "instructions": None,
        "matched_patterns": []
    }
