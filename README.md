<div align="center">

# 🩺 PULSE

### Patient Intake & Clinical Documentation Agent

**An AI‑powered, multi‑agent clinical workflow that turns a patient's words into a structured clinical record — from pre‑visit triage all the way to the prescription pad.**

[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-async-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)](https://react.dev/)
[![Vite](https://img.shields.io/badge/Vite-8-646CFF?logo=vite&logoColor=white)](https://vitejs.dev/)
[![Groq](https://img.shields.io/badge/LLM-Groq%20Llama%203.3-F55036?logo=meta&logoColor=white)](https://groq.com/)
[![ChromaDB](https://img.shields.io/badge/Vector%20DB-ChromaDB-FF6F61)](https://www.trychroma.com/)

</div>

---

## 📖 Overview

**PULSE** is a full‑stack clinical assistant that automates the most time‑consuming part of healthcare: **collecting, structuring, and documenting patient information.**

A patient logs in, has a natural conversation with an AI intake agent (following the clinical **OPQRST** framework), and uploads any prior medical documents. Behind the scenes, a network of specialized AI agents analyzes symptoms, retrieves clinical history, assesses risk, screens for emergencies, and produces a structured **SOAP note**. The patient is then automatically routed to the most appropriate available doctor in real time.

The doctor receives the case in a live inbox, conducts the consultation (with audio transcription), prescribes medication (with automatic drug‑interaction checking), and PULSE synthesizes everything into a single **Master Clinical Record**.

> ⚠️ **Disclaimer:** PULSE is a *pre‑triage and documentation assistant*, **not** a diagnostic device. A licensed clinician reviews all information before any medical decision is made.

---

## ✨ Key Features

| | Feature | Description |
|---|---|---|
| 🗣️ | **Conversational Intake** | Compassionate AI agent collects symptoms using the clinical OPQRST framework. |
| 📄 | **Document Intelligence** | Extracts medications, diagnoses & dates from uploaded PDFs, images & DOCX files. |
| 🧠 | **Multi‑Agent Reasoning** | Symptom, History & Risk "lenses" analyze each case in parallel. |
| 🚨 | **Deterministic Safety Layer** | Rule‑based red‑flag screening (cardiac, stroke, suicidal ideation) runs *before* any LLM call. |
| 🔀 | **Real‑Time Dispatch** | Patients are auto‑routed to available specialists over WebSockets. |
| 🎙️ | **Live Consultation** | Audio recording + Whisper transcription during the visit. |
| 💊 | **Medication Safety** | RxNorm normalization + OpenFDA interaction checking on every prescription. |
| 📋 | **Master Clinical Record** | Intake + transcript + prescriptions merged into one structured record. |
| 🔁 | **Return‑Visit Continuity** | Deterministic continuity scoring & AI‑generated follow‑up questions. |
| 📚 | **RAG‑Augmented** | ICD‑10, SNOMED, RxNorm & NICE guidelines indexed in a vector database. |

---

## 🖼️ Screenshots

> The three portals share a unified **dark, glassmorphic "PULSE" design language** — Inter typography, biotech blues & teals, frosted‑glass cards, and risk‑based color coding.

<table>
  <tr>
    <td align="center" width="33%"><b>Patient Portal</b><br/><sub>OTP‑based intake login</sub></td>
    <td align="center" width="33%"><b>Doctor Portal</b><br/><sub>Clinician consultation login</sub></td>
    <td align="center" width="33%"><b>Admin Portal</b><br/><sub>Patient onboarding login</sub></td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/patient-login.png" alt="Patient Portal login" /></td>
    <td><img src="docs/screenshots/doctor-login.png" alt="Doctor Portal login" /></td>
    <td><img src="docs/screenshots/admin-login.png" alt="Admin Portal login" /></td>
  </tr>
</table>

> 💡 To showcase the data‑rich screens (intake chat, doctor inbox, live consultation, synthesis report), run the full stack and drop additional captures into [`docs/screenshots/`](docs/screenshots/).

---

## 🏗️ Architecture

```mermaid
flowchart TD
    subgraph Frontends["🖥️ React + Vite Portals"]
        PP["Patient Portal<br/>:5173"]
        DP["Doctor Portal<br/>:5175"]
        AP["Admin Portal<br/>:3001"]
    end

    subgraph Backend["⚙️ FastAPI Backend :8000"]
        API["REST + WebSocket API"]
        SAFE["🛡️ Layer 1 — Red‑Flag Rules<br/>(deterministic, pre‑LLM)"]
        subgraph Agents["🤖 AI Agent Network"]
            CONV["Conversation Driver<br/>(OPQRST intake)"]
            EYE["Document Eye<br/>(extraction)"]
            LENS["Parallel Lenses<br/>(Symptom · History · Risk)"]
            SYN["Synthesis Agent<br/>(SOAP note)"]
            DISP["Dispatch Agent<br/>(routing)"]
            ADH["Adherence Agent<br/>(drug safety)"]
            CONT["Continuity Agent<br/>(return visits)"]
            MASTER["Consultation Synthesis<br/>(Master Record)"]
        end
    end

    subgraph Data["🗄️ Data & Knowledge"]
        DB[("SQL DB<br/>SQLite / PostgreSQL")]
        VEC[("ChromaDB<br/>ICD‑10 · SNOMED · NICE")]
    end

    subgraph External["🌐 External Services"]
        GROQ["Groq LLMs<br/>Llama 3.3 / Vision / Whisper"]
        FDA["OpenFDA + RxNorm"]
        SMTP["SMTP Email"]
    end

    PP & DP & AP --> API
    API --> SAFE --> Agents
    Agents --> GROQ
    ADH --> FDA
    API --> DB & VEC & SMTP
    Agents --> VEC
```

### How a visit flows

1. **Onboard** — An admin registers the patient (Admin Portal) → unique `PAT-XXXXXXXX` ID.
2. **Login** — Patient logs in via OTP (Patient Portal).
3. **Safety screen** — Every message is checked against deterministic red‑flag rules *before* any AI runs.
4. **Intake** — The Conversation Driver collects symptoms (OPQRST); Document Eye extracts data from uploads.
5. **Analysis** — Symptom, History & Risk lenses run in parallel, augmented by RAG retrieval.
6. **Synthesis** — A SOAP note, chief complaint, risk level & recommended specialty are generated.
7. **Dispatch** — The case is broadcast to all available matching doctors over WebSocket; first to accept wins.
8. **Consultation** — Doctor reviews the intake, records the visit (Whisper transcription) & prescribes.
9. **Drug safety** — Prescriptions are normalized (RxNorm) & screened for interactions (OpenFDA).
10. **Master Record** — Intake + transcript + prescriptions + notes are merged into one structured record.

---

## 🧰 Tech Stack

**Backend**
- **FastAPI** (async) + **Uvicorn** — REST & WebSocket API
- **SQLAlchemy** (async) — ORM over **SQLite** (dev) / **PostgreSQL** (prod)
- **Groq** — Llama 3.3 70B (reasoning/synthesis), Llama 3.1 8B (risk), Llama 4 Scout 17B (vision), **Whisper** (audio)
- **ChromaDB** + `BAAI/bge-small-en-v1.5` embeddings — RAG vector store
- **scispaCy** — medical Named‑Entity Recognition
- **PyMuPDF / Pillow / python‑docx** — document extraction
- **OpenFDA + RxNorm** APIs — medication interaction checking
- **bcrypt + PyJWT** — auth & password hashing
- **PyYAML** — deterministic red‑flag rule engine

**Frontends** (3 × React 19 + Vite)
- **patient-portal** — `axios`, `react-dropzone`, conversational intake UI
- **doctor-portal** — `react-router-dom`, `lucide-react`, consultation workspace
- **admin-portal** — minimal patient‑onboarding dashboard

---

## 📁 Project Structure

```
Patient_Intake_and_Clinical_Documentation_Agent/
├── backend/                     # FastAPI application
│   ├── main.py                  # Entry point — all routes & agents wired here
│   ├── agents/                  # 🤖 AI agent network
│   │   ├── conversation_driver.py        # OPQRST intake agent
│   │   ├── document_eye.py               # Medical document extraction
│   │   ├── parallel_lenses.py            # Symptom · History · Risk analysis
│   │   ├── synthesis_agent.py            # Aggregation + SOAP note
│   │   ├── dispatch_agent.py             # Patient → doctor routing
│   │   ├── adherence_agent.py            # Medication safety
│   │   ├── continuity_agent.py           # Return‑visit intelligence
│   │   └── consultation_synthesis_agent.py  # Master Clinical Record
│   ├── rag/                     # ChromaDB client, dataset downloader, KB loader
│   ├── services/                # Scheduling, email, drug validation, dashboards
│   ├── middleware/              # risk_layer1.py — deterministic red‑flag engine
│   ├── rules/                   # red_flags.yaml — safety rules (no code change needed)
│   ├── db/                      # SQLAlchemy models & async session
│   ├── auth/                    # JWT + bcrypt handlers
│   ├── schemas/                 # Pydantic models
│   ├── routes/                  # Doctor patient‑timeline routes
│   └── ws/                      # WebSocket connection manager
├── patient-portal/              # 🗣️ React intake assistant (Vite, :5173)
├── doctor-portal/               # 🩺 React consultation workspace (Vite, :5175)
├── admin-portal/                # 🛠️ React onboarding dashboard (Vite, :3001)
└── docs/screenshots/            # UI screenshots for this README
```

---

## 🚀 Getting Started

### Prerequisites

- **Python 3.11+**
- **Node.js 18+** and **npm**
- A free **[Groq API key](https://console.groq.com/keys)** (required for all AI features)

### 1. Clone & configure

```bash
git clone <your-repo-url>
cd Patient_Intake_and_Clinical_Documentation_Agent

# Copy the example environment file and fill in your keys
cp .env.example .env
```

Edit `.env` and set at minimum your `GROQ_API_KEY` (see [Environment Variables](#-environment-variables)).

### 2. Backend

```bash
cd backend

# Create & activate a virtual environment
python -m venv .venv
# Windows
.\.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# (Optional) install the scispaCy medical NER model
pip install https://s3-us-west-2.amazonaws.com/ai2-s2-scispacy/releases/v0.5.4/en_ner_bc5cdr_md-0.5.4.tar.gz

# (Optional but recommended) download & index the medical knowledge base
python rag/data_downloader.py     # downloads ICD‑10, Synthea, RxNorm, NICE data
python rag/kb_loader.py           # indexes everything into ChromaDB

# Run the API (SQLite + dev seed data are created automatically)
uvicorn main:app --reload --port 8000
```

The API will be available at **http://localhost:8000** and interactive docs at **http://localhost:8000/docs**.

### 3. Frontends

Open three terminals (one per portal):

```bash
# Patient Portal → http://localhost:5173
cd patient-portal && npm install && npm run dev

# Doctor Portal → http://localhost:5175
cd doctor-portal && npm install && npm run dev

# Admin Portal → http://localhost:3001
cd admin-portal && npm install && npm run dev
```

---

## 🔑 Demo Credentials

The backend automatically seeds demo accounts on first startup.

| Portal | Username / ID | Password / OTP |
|---|---|---|
| **Admin** | `TSP2005` (also `chinnu69`, `shankar96`) | `123456789` |
| **Doctor** | `dr.sharma` (Cardiology) · `dr.patel` (Ortho) · `dr.gupta` (Neuro) · others | `pulse@123` |
| **Patient** | `PAT-001` (Raj Mehta), `PAT-002`, `PAT-003` | OTP printed to the backend console* |

> \* When SMTP credentials are not configured, the patient login OTP is logged to the backend console instead of being emailed.

---

## 🔐 Environment Variables

All variables live in a root `.env` file (see `.env.example`). Sensible defaults exist for everything except `GROQ_API_KEY`.

| Variable | Required | Description |
|---|:---:|---|
| `GROQ_API_KEY` | ✅ | Groq API key — powers all AI agents, vision & Whisper. |
| `GROQ_LARGE_MODEL` | | Reasoning/synthesis model (default `llama-3.3-70b-versatile`). |
| `GROQ_SMALL_MODEL` | | Fast risk model (default `llama-3.1-8b-instant`). |
| `GROQ_VISION_MODEL` | | Document vision model (default Llama 4 Scout 17B). |
| `DATABASE_URL` | | DB connection (default `sqlite+aiosqlite:///./pulse.db`). |
| `SECRET_KEY` | | JWT signing secret (change for production!). |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | | Token lifetime (default `480`). |
| `ALLOWED_ORIGINS` | | Comma‑separated CORS origins for the three portals. |
| `SMTP_SERVER` / `SMTP_PORT` | | Mail server (default Gmail `smtp.gmail.com:587`). |
| `SMTP_USERNAME` / `SMTP_PASSWORD` | | Gmail address + **App Password** for OTP & appointment emails. |
| `CHROMA_PERSIST_DIR` | | ChromaDB storage path (default `./chroma_data`). |
| `EMBEDDING_MODEL` | | Embedding model (default `BAAI/bge-small-en-v1.5`). |

---

## 🤖 The Agent Network

| Agent | Role | Model |
|---|---|---|
| **Conversation Driver** | Compassionate OPQRST symptom intake with session memory. | Llama 3.3 70B |
| **Document Eye** | Extracts meds, diagnoses & dates from PDF/image/DOCX. | Llama 4 Scout (vision) |
| **Parallel Lenses** | Symptom (NER→ICD‑10), History (RAG), Risk (red flags) — run concurrently. | Llama 70B + 8B |
| **Synthesis Agent** | Merges lenses, flags disagreements, writes the SOAP note & recommends a specialty. | Llama 3.3 70B |
| **Dispatch Agent** | Broadcasts the case to available specialists; first to accept wins. | — (deterministic) |
| **Adherence Agent** | RxNorm normalization + OpenFDA interaction screening. | — (API‑driven) |
| **Continuity Agent** | Deterministic 0–100 continuity score + AI follow‑up questions. | Llama 3.3 70B |
| **Consultation Synthesis** | Merges intake + transcript + Rx + notes into the Master Clinical Record. | Llama 3.3 70B |

### 🛡️ Layer 1 Safety (runs before any AI)

`middleware/risk_layer1.py` checks every patient message against regex patterns in `rules/red_flags.yaml`. Monitored categories include **CARDIAC**, **STROKE**, and **SUICIDAL_IDEATION**. On a match it immediately halts intake, creates a `critical` emergency visit, dispatches to an on‑call specialist, and shows the patient calm emergency instructions. Rules are fully editable in YAML — no code changes required.

---

## 🗄️ Data Model

Core tables (SQLAlchemy, in `backend/db/models.py`): **Patient**, **Doctor**, **Admin**, **Session**, **Message**, **Document**, **Visit**, **Prescription** — capturing the full lifecycle from intake conversation to completed visit with a structured master record.

---

## 🧪 Tests

The backend includes standalone test scripts (e.g. email & uniqueness checks):

```bash
cd backend
python test_appointment_email.py
python test_name_unique.py
python test_smtp_direct.py
```

---

## ⚠️ Disclaimer

PULSE is a **demonstration / research project** for pre‑triage and clinical documentation. It is **not** a certified medical device and must **not** be used for actual diagnosis or treatment decisions. Always consult a qualified healthcare professional.

---

<div align="center">
<sub>Built with FastAPI, React, Groq & ChromaDB · "PULSE — a clinician reviews everything before any medical decision."</sub>
</div>
