from fastapi import FastAPI, HTTPException
from .schemas import Lead
from typing import Dict, Any

app = FastAPI(title="Prewise Lead Automation API")

@app.post("/leads", status_code=202)
async def ingest_lead(lead: Lead) -> Dict[str, Any]:
    return {
        "status": "accepted",
        "message": "Lead received for qualification",
        "lead_id": lead.id
    }