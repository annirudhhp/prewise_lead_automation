# Prewise Lead Automation Workflow

End-to-end agentic lead-automation pipeline built with **FastAPI**, **Pydantic**, and **SQLite** for the Prewise Digital AI Engineer (AI Workflows) take-home assignment.

## Demo Video & Live Deployment
- **Demo Video:** [Watch the Lead Automation walkthrough demo](https://drive.google.com/file/d/12FNpE7mFBDu3NQqzZUJLYQSukSSxzAyz/view?usp=drive_link)
- **Live API Docs (Swagger UI):** [https://prewise-lead-automation.onrender.com/docs](https://prewise-lead-automation.onrender.com/docs)

## What It Does
1. **Capture:** Accepts Instagram-style and Website-style payloads via `POST /leads/capture` (and normalized leads via `POST /leads`).
2. **Qualify:** Extracts structured fields (`need`, `budget`, `timeline`, `decision_maker`, `company_or_location`, `contact_summary`) with retry/repair and generates up to 2 clarifying questions when critical info is missing.
3. **Store:** Saves leads in SQLite (`leads.db`) with email/phone-based de-duplication, `event_id` idempotency, code-enforced status transitions, PII masking in logs, activity history, and audit trails.
4. **Score:** Classifies leads into `Hot`, `Warm`, or `Cold` with reason, confidence, signals, prompt-injection defense, sensitive-case detection, and opt-out suppression.
5. **Act:** Routes `Hot` leads to consultation booking, `Warm` leads to personalized follow-up, `Cold` leads to nurture/park, and low-confidence or sensitive cases to immediate human handover.

## Project Structure
- `src/schemas.py` — Pydantic request/response and qualification/scoring schemas
- `src/storage.py` — SQLite CRM store, de-duplication, idempotency, status transitions, error queue
- `src/agent.py` — Channel normalization, field extraction, guardrails, scoring, and routing
- `src/main.py` — FastAPI endpoints (`/leads`, `/leads/capture`, `/leads/{lead_id}`, `/errors`)
- `eval/dataset.json` — 30 labelled synthetic leads across 7 categories
- `eval/run_eval.py` — Repeatable evaluation harness outputting `eval/results.json`
- `docs/` — Workflow diagram, prompt pack, scoring rubric, evaluation report, mini PRD, reflection

## How to Run Locally
```bash
# Activate virtual environment (Windows)
venv\Scripts\activate

# Start FastAPI server
uvicorn src.main:app --reload