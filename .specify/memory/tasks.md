# PULSE Half 2 - Implementation Tasks

## Backend Foundation (Completed)
- [x] Update `models.py` with `Prescription`, `MasterRecord`, and new Half 2 fields.
- [x] Seed 8 dummy doctors with credentials and specialties.
- [x] Create `dispatch_agent.py` and `ws/connection_manager.py`.
- [x] Create `adherence_agent.py` (RxNorm + OpenFDA).
- [x] Create `consultation_synthesis_agent.py` (Groq 70B Master Record).
- [x] Wire all WebSocket and REST endpoints in `main.py`.

## Frontend: Doctor Portal
- [ ] Scaffold Vite React app in `pulse/doctor-portal` running on port 5175.
- [ ] Build Login screen for doctors.
- [ ] Build layout and routing (Inbox, Patients list).
- [ ] Build Inbox with WebSocket connection to receive dispatch events.
- [ ] Implement Accept/Reject workflow.
- [ ] Build Active Consultation View with Audio Upload and Live Transcript simulation.
- [ ] Build Prescription entry form.
- [ ] Build End Consultation logic to hit `/consultation/end`.
- [ ] Build Patient Timeline and Adherence Profile sidebars.
