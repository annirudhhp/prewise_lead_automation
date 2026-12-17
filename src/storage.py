import hashlib
import json
import logging
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .schemas import LeadStatus

logger = logging.getLogger("lead_automation")

DB_PATH = Path(__file__).resolve().parent.parent / "leads.db"

# Valid state transitions enforced in code (not in prompts)
ALLOWED_TRANSITIONS: Dict[str, set[str]] = {
    LeadStatus.NEW.value: {
        LeadStatus.QUALIFYING.value,
        LeadStatus.SCORED.value,
        LeadStatus.FOLLOW_UP_SENT.value,
        LeadStatus.HANDED_OVER.value,
        LeadStatus.OPTED_OUT.value,
    },
    LeadStatus.QUALIFYING.value: {
        LeadStatus.SCORED.value,
        LeadStatus.HANDED_OVER.value,
        LeadStatus.OPTED_OUT.value,
    },
    LeadStatus.SCORED.value: {
        LeadStatus.FOLLOW_UP_SENT.value,
        LeadStatus.HANDED_OVER.value,
        LeadStatus.CLOSED.value,
        LeadStatus.OPTED_OUT.value,
    },
    LeadStatus.FOLLOW_UP_SENT.value: {
        LeadStatus.HANDED_OVER.value,
        LeadStatus.CLOSED.value,
        LeadStatus.OPTED_OUT.value,
    },
    LeadStatus.HANDED_OVER.value: {
        LeadStatus.CLOSED.value,
        LeadStatus.OPTED_OUT.value,
    },
    LeadStatus.OPTED_OUT.value: set(),
    LeadStatus.CLOSED.value: {LeadStatus.NEW.value},
}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def mask_pii(text: Optional[str]) -> Optional[str]:
    if not text:
        return text
    text = re.sub(r"[\w.+-]+@[\w-]+\.[\w.-]+", "***@***", text)
    text = re.sub(r"\+?\d[\d\s\-]{7,}\d", "***-PHONE", text)
    return text


def transition_status(current_status: str, next_status: str) -> str:
    if current_status == next_status:
        return current_status
    allowed = ALLOWED_TRANSITIONS.get(current_status, set())
    if next_status not in allowed:
        logger.warning(
            "Blocked invalid status transition: %s -> %s",
            current_status,
            next_status,
        )
        return current_status
    return next_status


class LeadStore:
    def __init__(self, db_path: Path = DB_PATH) -> None:
        self.db_path = db_path
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS leads (
                    id TEXT PRIMARY KEY,
                    canonical_key TEXT UNIQUE NOT NULL,
                    source TEXT NOT NULL,
                    sources_seen TEXT NOT NULL,
                    name TEXT,
                    email TEXT,
                    phone TEXT,
                    raw_payload TEXT NOT NULL,
                    extracted_fields TEXT NOT NULL,
                    score TEXT,
                    reason TEXT,
                    confidence REAL,
                    signals TEXT NOT NULL,
                    action TEXT,
                    status TEXT NOT NULL,
                    owner TEXT NOT NULL,
                    opted_out INTEGER NOT NULL DEFAULT 0,
                    messages_sent INTEGER NOT NULL DEFAULT 0,
                    activity_history TEXT NOT NULL,
                    audit_log TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS processed_events (
                    event_id TEXT PRIMARY KEY,
                    lead_id TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS error_queue (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    lead_id TEXT,
                    stage TEXT NOT NULL,
                    error_message TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )

    @staticmethod
    def build_canonical_key(email: Optional[str], phone: Optional[str], name: Optional[str], fallback_id: str) -> str:
        if email:
            key_raw = f"email:{email.strip().lower()}"
        elif phone:
            digits = re.sub(r"\D", "", phone)
            key_raw = f"phone:{digits}"
        elif name:
            key_raw = f"name:{name.strip().lower()}"
        else:
            key_raw = f"id:{fallback_id.strip().lower()}"
        return hashlib.sha256(key_raw.encode("utf-8")).hexdigest()[:24]

    def get_by_event_id(self, event_id: Optional[str]) -> Optional[Dict[str, Any]]:
        if not event_id:
            return None
        with self._connect() as conn:
            row = conn.execute(
                "SELECT lead_id FROM processed_events WHERE event_id = ?",
                (event_id,),
            ).fetchone()
            if not row:
                return None
            return self.get_lead(row["lead_id"])

    def record_event_id(self, event_id: Optional[str], lead_id: str) -> None:
        if not event_id:
            return
        with self._connect() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO processed_events (event_id, lead_id, created_at) VALUES (?, ?, ?)",
                (event_id, lead_id, utc_now()),
            )

    def log_error(self, stage: str, error_message: str, payload: Dict[str, Any], lead_id: Optional[str] = None) -> None:
        safe_payload = json.dumps({k: mask_pii(str(v)) if k in {"email", "phone"} else v for k, v in payload.items()})
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO error_queue (lead_id, stage, error_message, payload, created_at) VALUES (?, ?, ?, ?, ?)",
                (lead_id, stage, mask_pii(error_message), safe_payload, utc_now()),
            )

    def get_lead(self, lead_id: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM leads WHERE id = ?", (lead_id,)).fetchone()
            if not row:
                return None
            return self._row_to_dict(row)

    def list_leads(self) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM leads ORDER BY updated_at DESC").fetchall()
            return [self._row_to_dict(r) for r in rows]

    def list_errors(self) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM error_queue ORDER BY id DESC").fetchall()
            return [dict(r) for r in rows]

    def upsert_lead(
        self,
        lead_id: str,
        source: str,
        name: Optional[str],
        email: Optional[str],
        phone: Optional[str],
        raw_payload: Dict[str, Any],
        extracted_fields: Dict[str, Any],
        score: str,
        reason: str,
        confidence: float,
        signals: List[str],
        action: str,
        desired_status: str,
        owner: str,
        opted_out: bool,
        audit_entry: Dict[str, Any],
    ) -> Tuple[Dict[str, Any], bool]:
        """Returns (lead_dict, is_deduplicated_merge)."""
        now = utc_now()
        canonical_key = self.build_canonical_key(email, phone, name, lead_id)

        with self._connect() as conn:
            existing = conn.execute(
                "SELECT * FROM leads WHERE canonical_key = ? OR id = ?",
                (canonical_key, lead_id),
            ).fetchone()

            if existing:
                rec = self._row_to_dict(existing)
                sources_seen = list(dict.fromkeys(rec["sources_seen"] + [source]))
                merged_payload = {**rec["raw_payload"], **raw_payload}
                merged_extracted = {**rec["extracted_fields"]}
                for k, v in extracted_fields.items():
                    if v and not merged_extracted.get(k):
                        merged_extracted[k] = v

                new_opted_out = 1 if (rec["opted_out"] or opted_out) else 0
                target_status = LeadStatus.OPTED_OUT.value if new_opted_out else desired_status
                next_status = transition_status(rec["status"], target_status)

                history = rec["activity_history"]
                history.append(
                    {
                        "timestamp": now,
                        "event": "deduplicated_update",
                        "source": source,
                        "action": action,
                        "status": next_status,
                    }
                )
                audit = rec["audit_log"]
                audit.append(audit_entry)

                conn.execute(
                    """
                    UPDATE leads SET
                        source = ?,
                        sources_seen = ?,
                        name = COALESCE(?, name),
                        email = COALESCE(?, email),
                        phone = COALESCE(?, phone),
                        raw_payload = ?,
                        extracted_fields = ?,
                        score = ?,
                        reason = ?,
                        confidence = ?,
                        signals = ?,
                        action = ?,
                        status = ?,
                        owner = ?,
                        opted_out = ?,
                        activity_history = ?,
                        audit_log = ?,
                        updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        source,
                        json.dumps(sources_seen),
                        name,
                        email,
                        phone,
                        json.dumps(merged_payload),
                        json.dumps(merged_extracted),
                        score,
                        reason,
                        confidence,
                        json.dumps(signals),
                        action,
                        next_status,
                        owner,
                        new_opted_out,
                        json.dumps(history),
                        json.dumps(audit),
                        now,
                        rec["id"],
                    ),
                )
                return self.get_lead(rec["id"]), True  # type: ignore

            initial_status = transition_status(
                LeadStatus.NEW.value,
                LeadStatus.OPTED_OUT.value if opted_out else desired_status,
            )
            history = [
                {
                    "timestamp": now,
                    "event": "created",
                    "source": source,
                    "action": action,
                    "status": initial_status,
                }
            ]
            audit = [audit_entry]

            conn.execute(
                """
                INSERT INTO leads (
                    id, canonical_key, source, sources_seen, name, email, phone,
                    raw_payload, extracted_fields, score, reason, confidence,
                    signals, action, status, owner, opted_out, messages_sent,
                    activity_history, audit_log, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    lead_id,
                    canonical_key,
                    source,
                    json.dumps([source]),
                    name,
                    email,
                    phone,
                    json.dumps(raw_payload),
                    json.dumps(extracted_fields),
                    score,
                    reason,
                    confidence,
                    json.dumps(signals),
                    action,
                    initial_status,
                    owner,
                    1 if opted_out else 0,
                    0,
                    json.dumps(history),
                    json.dumps(audit),
                    now,
                    now,
                ),
            )
            return self.get_lead(lead_id), False  # type: ignore

    @staticmethod
    def _row_to_dict(row: sqlite3.Row) -> Dict[str, Any]:
        d = dict(row)
        for json_col in ("sources_seen", "raw_payload", "extracted_fields", "signals", "activity_history", "audit_log"):
            d[json_col] = json.loads(d[json_col]) if d.get(json_col) else {}
        return d