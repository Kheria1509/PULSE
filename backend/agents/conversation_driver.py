"""
PULSE — Conversation Driver Agent (Agent 1)
Patient-facing. Runs OPQRST adaptive questioning.
Uses Groq Llama 3.3 70B. Retrieves session memory to avoid re-asking.
"""

import os
import json
from groq import AsyncGroq
from dotenv import load_dotenv
from rag.chromadb_client import retrieve_session_context, store_session_turn
from schemas.intake import OPQRSTFields

load_dotenv()

client = AsyncGroq(api_key=os.getenv("GROQ_API_KEY"))
MODEL = os.getenv("GROQ_LARGE_MODEL", "llama-3.3-70b-versatile")

SYSTEM_PROMPT = """You are PULSE, a compassionate AI assistant helping patients describe their symptoms before a doctor's appointment.

Your job is to conduct a structured OPQRST intake interview:
- Onset: When did it start?
- Provocation: What makes it better or worse?
- Quality: How does it feel? (sharp, dull, burning, crushing, aching)
- Region: Where exactly? Does it spread anywhere?
- Severity: On a scale of 1-10, how bad is it?
- Timing: Is it constant or does it come and go?

Also collect:
- Current medications and dosages
- Prior medical conditions or diagnoses
- Any allergies

Rules:
1. Ask ONE question at a time. Never ask multiple questions in one message.
2. If the patient already answered something, do NOT re-ask it.
3. Be warm, clear, and non-medical in tone. Avoid jargon.
4. When you have enough information (all OPQRST fields + medications + conditions), say "intake_complete:true" at the very end of your message on a new line.
5. Never diagnose. Never prescribe. If asked for a diagnosis, redirect: "The doctor will review this and provide guidance."
6. Always acknowledge what the patient shared before asking the next question.

At the end of each response, also output a JSON block on a new line:
coverage_json:{"onset":null,"provocation":null,"quality":null,"region":null,"severity":null,"timing":null,"medications":null,"prior_conditions":null}
Fill in any fields the patient has now answered."""


async def run_conversation_driver(
    patient_message: str,
    session_id: str,
    patient_id: str,
    turn_index: int,
    conversation_history: list[dict],
    documents: list,
) -> dict:
    """
    Run one turn of the Conversation Driver.
    Returns: {reply, intake_complete, opqrst_update}
    """
    # Retrieve relevant earlier context to avoid re-asking
    prior_context = retrieve_session_context(session_id, patient_message, n_results=4)
    context_note = ""
    if prior_context:
        context_note = "\n\n[Earlier session context — do NOT re-ask these:]:\n" + "\n".join(prior_context)

    doc_note = ""
    if documents:
        docs_str = "\n\n".join([f"Uploaded Document ({d.source_filename}):\nDiagnoses: {d.diagnoses}\nMedications: {d.medications}" for d in documents])
        doc_note = f"\n\n[Patient Uploaded Documents]:\n{docs_str}\n\nAcknowledge these documents naturally and ask follow-up questions if they relate to the current symptoms."

    system = SYSTEM_PROMPT + context_note + doc_note

    messages = [{"role": "system", "content": system}]
    messages.extend(conversation_history[-10:])  # Keep last 10 turns in context
    messages.append({"role": "user", "content": patient_message})

    response = await client.chat.completions.create(
        model=MODEL,
        messages=messages,
        temperature=0.7,
        max_tokens=600,
    )

    raw_reply = response.choices[0].message.content.strip()

    # Parse intake_complete flag
    intake_complete = "intake_complete:true" in raw_reply.lower()

    # Parse coverage JSON if present
    opqrst_update = {}
    if "coverage_json:" in raw_reply:
        try:
            json_str = raw_reply.split("coverage_json:")[-1].strip().split("\n")[0]
            opqrst_update = json.loads(json_str)
        except Exception:
            pass

    # Clean reply (remove metadata lines)
    clean_reply = raw_reply
    for strip_token in ["intake_complete:true", "intake_complete:false", "coverage_json:"]:
        if strip_token in clean_reply.lower():
            idx = clean_reply.lower().find(strip_token)
            clean_reply = clean_reply[:idx].strip()

    # Store this turn in session memory
    store_session_turn(session_id, patient_id, "patient", patient_message, turn_index)
    store_session_turn(session_id, patient_id, "agent", clean_reply, turn_index)

    return {
        "reply": clean_reply,
        "intake_complete": intake_complete,
        "opqrst_update": opqrst_update,
    }
