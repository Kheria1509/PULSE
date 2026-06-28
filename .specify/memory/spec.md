# PULSE Half 2 - Doctor Consultation Portal Specification

## Background
PULSE is a Medical Intake System. Half 1 manages patient triage and AI-driven SOAP note synthesis. Half 2 manages the actual doctor consultation, live transcription, and post-consultation adherence and continuity scoring.

## Objectives
- Create the Dispatch Agent to route patient requests to online doctors via WebSockets.
- Build a Doctor Portal (Inbox + Consultation View).
- Integrate Groq Whisper to transcribe the live consultation.
- Implement a Consultation Synthesis Agent to create a Master Clinical Record.
- Implement an Adherence Agent to check drug-drug interactions via OpenFDA.
- Implement a Continuity Agent to track return visits.

## Functional Requirements
1. **Dispatch**: Must route patients to doctors based on recommended specialty. If no online doctor matches, fallback to General Practice or wait list.
2. **First-Accept**: When one doctor accepts an inbox request, it must expire instantly for all others.
3. **Live Transcription**: The portal should upload an audio file (to simulate mic) and the backend should transcribe using Groq Whisper.
4. **Synthesis**: When the consultation ends, Groq 70B creates a structured Master Clinical Record merging the SOAP note, transcription, doctor notes, and prescriptions.
5. **Adherence**: Whenever a prescription is saved, the background Adherence Agent normalizes the name via RxNorm and checks for interactions against the patient's existing meds via OpenFDA.
6. **Continuity**: The Doctor Portal must display a "Visit Continuity Score" and medication interaction flags.
