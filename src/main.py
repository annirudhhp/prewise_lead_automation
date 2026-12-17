from typing import Any, Dict

from fastapi import FastAPI, HTTPException

from .agent import (
    build_audit_entry,
    normalize_capture,
    qualify_lead_with_retry,
    score_and_route,
)
from .schemas import CaptureRequest, Lead
from .storage import LeadStore

app = FastAPI(title="Prewise Lead Automation API")
store = LeadStore()


def _run_pipeline(lead: Lead) -> tuple[Dict[str, Any], bool]:
    existing_by_event = store.get_by_event_id(lead.event_id)
    if existing_by_event:
        return existing_by_event, True

    try:
        qual, attempt_info = qualify_lead_with_retry(lead)
        score_res, desired_status, owner = score_and_route(lead, qual)
        audit_entry = build_audit_entry(lead, qual, score_res, attempt_info)

        record, _ = store.upsert_lead(
            lead_id=lead.id,
            source=lead.source,
            name=lead.name,
            email=str(lead.email) if lead.email else None,
            phone=lead.phone,
            raw_payload=lead.payload,
            extracted_fields=qual.model_dump(),
            score=score_res.score.value,
            reason=score_res.reason,
            confidence=score_res.confidence,
            signals=score_res.signals,
            action=score_res.action,
            desired_status=desired_status,
            owner=owner,
            opted_out=score_res.opted_out,
            audit_entry=audit_entry,
        )
        store.record_event_id(lead.event_id, record["id"])
        return record, False
    except Exception as exc:
        store.log_error("pipeline", str(exc), lead.model_dump(), lead_id=lead.id)
        raise HTTPException(status_code=500, detail="Failed to process lead; logged to error queue")


@app.post("/leads", status_code=202)
async def ingest_lead(lead: Lead) -> Dict[str, Any]:
    record, is_idempotent_replay = _run_pipeline(lead)
    return {
        "status": "accepted",
        "idempotent_replay": is_idempotent_replay,
        "message": "Lead processed for qualification, scoring, and routing",
        "lead_id": record["id"],
        "score": record["score"],
        "confidence": record["confidence"],
        "action": record["action"],
        "lead_status": record["status"],
        "owner": record["owner"],
    }


@app.post("/leads/capture", status_code=202)
async def capture_from_channel(req: CaptureRequest) -> Dict[str, Any]:
    normalized_lead = normalize_capture(req)
    record, is_idempotent_replay = _run_pipeline(normalized_lead)
    return {
        "status": "accepted",
        "idempotent_replay": is_idempotent_replay,
        "message": f"Lead captured from {req.source} and processed",
        "lead_id": record["id"],
        "score": record["score"],
        "confidence": record["confidence"],
        "action": record["action"],
        "lead_status": record["status"],
        "owner": record["owner"],
        "clarifying_questions": record["extracted_fields"].get("clarifying_questions", []),
    }


@app.get("/leads")
async def list_all_leads() -> Dict[str, Any]:
    leads = store.list_leads()
    return {"count": len(leads), "leads": leads}


@app.get("/leads/{lead_id}")
async def get_single_lead(lead_id: str) -> Dict[str, Any]:
    lead = store.get_lead(lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
    return lead


@app.get("/errors")
async def list_error_queue() -> Dict[str, Any]:
    errors = store.list_errors()
    return {"count": len(errors), "errors": errors}