# PULSE Constitution

## Core Principles

### I. Spec-Driven First
All development must follow the Spec-Kit workflow. No ad-hoc coding without a written spec and plan.

### II. Security and Privacy
Patient data is extremely sensitive. No real PHI in testing. All APIs must be secured via JWT. SQLite for dev, PostgreSQL for prod.

### III. Robust Integration
The Dispatch Agent and WebSocket systems must gracefully handle disconnects. First-accept wins logic must be transactionally safe to avoid race conditions.

### IV. Clear UX
The Doctor Portal and Patient Portal should use React/Vite with clean, modern CSS. Disagreement flags and risk levels must be prominently displayed using standard medical colors (Amber/Red).

## Quality Gates
- No code committed with syntax errors.
- Ensure proper logging via standard stdout prints for now.
- `uvicorn` must run cleanly without warnings.

**Version**: 1.0.0 | **Ratified**: 2026-05-13
