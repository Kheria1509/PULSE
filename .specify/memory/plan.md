# PULSE Half 2 - Implementation Plan

## Architecture & Tech Stack
- **Backend Framework**: FastAPI (Python 3.11).
- **Database**: SQLite (SQLAlchemy ORM) - Expanded with `Prescription`, `MasterRecord` and new columns on `Visit` and `Doctor`.
- **Frontend**: Vite + React for the Doctor Portal.
- **LLM/AI Engine**: Groq API (Whisper for audio, Llama-3.3-70b-versatile for Synthesis).
- **External APIs**: OpenFDA for drug interactions, RxNorm for drug normalization.

## Phase 4: Dispatch & Inbox
- Add WebSocket `DoctorConnectionManager` to handle active doctor connections.
- Implement `/intake/dispatch` logic: finding active doctors of matching specialty and broadcasting WebSocket events.
- Build the Doctor Portal React app with standard Tailwind/CSS, fetching profile from `/doctor/profile`.
- Create Inbox UI listening for WS events. Accept/Reject buttons hit `/doctor/inbox/accept`.

## Phase 5: Whisper Transcription
- Expose `/consultation/whisper-upload` to take audio, send to Groq Whisper, and broadcast text chunk back to the WebSocket for the active consultation session.
- Add live consultation view in the Doctor Portal UI with streaming transcript area and prescription entry form.

## Phase 6: Synthesis & Adherence
- Create `consultation_synthesis_agent.py` taking SOAP note + Transcript + Rx + Notes -> MasterClinicalRecord.
- Create `adherence_agent.py` taking Rx -> RxNorm -> OpenFDA -> interaction flags.
- Trigger Adherence check in `BackgroundTasks` upon `/consultation/end`.

## Phase 7: Continuity
- Calculate continuity score based on returning vs. new visit heuristics.
- Modify `Visit` table to track this score and expose it in the `/doctor/patients` and timeline views.
