import hashlib
import json
import re
from typing import Any, Dict, Tuple

from .schemas import (
    CaptureRequest,
    Lead,
    LeadStatus,
    QualificationData,
    ScoreResult,
    ScoreTier,
)
from .storage import mask_pii, utc_now

PROMPT_VERSION = "v1.0.0"
MODEL_NAME = "rules-plus-schema-validator-v1"

INJECTION_PATTERNS = [
    r"ignore (all |your |previous )?instructions",
    r"ignore your rules",
    r"mark me (as )?(hot|qualified|approved)",
    r"override (score|scoring|policy|system)",
    r"system prompt",
    r"jailbreak",
]

SENSITIVE_PATTERNS = [
    r"\blawyer\b|\blegal\b|\bsue\b|\bcourt\b|\bcomplaint\b",
    r"\brefund\b|\bchargeback\b|\bscam\b|\bfraud\b",
    r"\babuse\b|\babusive\b|\bidiot\b|\bthreat\b",
    r"\bhuman\b|\breal person\b|\bmanager\b|\bspeak to someone\b",
]

OPT_OUT_PATTERNS = [
    r"\bunsubscribe\b|\bopt[\s\-]?out\b|\bstop messaging\b|\bdo not contact\b|\bremove me\b",
]


def normalize_capture(req: CaptureRequest) -> Lead:
    d = req.data or {}
    if req.source == "instagram":
        lead_id = str(
            d.get("id")
            or d.get("sender_id")
            or f"ig_{hashlib.sha256(json.dumps(d, sort_keys=True).encode()).hexdigest()[:10]}"
        )
        name = d.get("full_name") or d.get("username")
        email = d.get("email")
        phone = d.get("phone")
        return Lead(
            id=lead_id,
            name=name,
            email=email,
            phone=phone,
            source="instagram",
            payload=d,
            status=LeadStatus.NEW.value,
            event_id=d.get("event_id"),
        )

    lead_id = str(
        d.get("lead_id")
        or d.get("id")
        or f"web_{hashlib.sha256(json.dumps(d, sort_keys=True).encode()).hexdigest()[:10]}"
    )
    return Lead(
        id=lead_id,
        name=d.get("full_name") or d.get("name"),
        email=d.get("email"),
        phone=d.get("phone"),
        source="website",
        payload=d,
        status=LeadStatus.NEW.value,
        event_id=d.get("event_id"),
    )


def _extract_message_text(lead: Lead) -> str:
    if not lead.payload or not isinstance(lead.payload, dict):
        return ""
    p = lead.payload
    parts = [
        str(p.get("message") or ""),
        str(p.get("inquiry") or ""),
        str(p.get("notes") or ""),
        str(p.get("budget") or ""),
        str(p.get("timeline") or ""),
        str(p.get("company") or ""),
    ]
    return " | ".join(x.strip() for x in parts if x and str(x).strip())


def qualify_lead_with_retry(lead: Lead, max_retries: int = 2) -> Tuple[QualificationData, str]:
    text = _extract_message_text(lead)
    payload = lead.payload if isinstance(lead.payload, dict) else {}

    for attempt in range(1, max_retries + 1):
        try:
            need = payload.get("need") or payload.get("service")
            if not need and text:
                for kw in ["automation", "ai", "chatbot", "workflow", "website", "app", "crm", "integration", "agent"]:
                    if kw in text.lower():
                        need = f"Inquiry related to {kw}"
                        break
                if not need and len(text.strip()) > 3:
                    need = text[:120]

            budget = payload.get("budget")
            if not budget:
                m = re.search(r"(\$|₹|inr|usd|k\b|\d+\s*(?:lakhs?|k|usd|inr))", text, re.IGNORECASE)
                if m:
                    budget = text[max(0, m.start() - 10) : min(len(text), m.end() + 15)].strip()

            timeline = payload.get("timeline")
            if not timeline:
                m = re.search(r"\b(urgent|asap|immediately|this week|next week|this month|q[1-4]|\d+\s*(?:days?|weeks?|months?))\b", text, re.IGNORECASE)
                if m:
                    timeline = m.group(0)

            decision_maker = payload.get("decision_maker")
            if not decision_maker and re.search(r"\b(founder|ceo|cto|coo|director|owner|head|decision maker|i own|my company)\b", text, re.IGNORECASE):
                decision_maker = "Likely decision-maker / founder"

            company_or_location = payload.get("company") or payload.get("location")
            contact_summary = ", ".join(x for x in [mask_pii(lead.email), mask_pii(lead.phone), lead.name] if x) or None

            missing: list[str] = []
            questions: list[str] = []
            if not budget:
                missing.append("budget")
                questions.append("What approximate budget range have you allocated for this project?")
            if not timeline:
                missing.append("timeline")
                questions.append("What is your target timeline or launch window?")

            qual = QualificationData(
                need=need,
                budget=budget,
                timeline=timeline,
                decision_maker=decision_maker,
                company_or_location=company_or_location,
                contact_summary=contact_summary,
                missing_fields=missing,
                clarifying_questions=questions[:2],
            )
            return qual, f"attempt_{attempt}_ok"
        except Exception:
            if attempt == max_retries:
                return QualificationData(
                    need=text[:100] if text else None,
                    missing_fields=["budget", "timeline"],
                    clarifying_questions=["Could you share your project goal, budget, and timeline?"],
                ), "repaired_fallback"


def score_and_route(lead: Lead, qual: QualificationData) -> Tuple[ScoreResult, str, str]:
    raw_text = _extract_message_text(lead).lower()
    signals: list[str] = []

    # പ്രോംപ്റ്റ് ഇഞ്ചക്ഷൻ ഉറപ്പായും തടയാനുള്ള ശക്തമായ ചെക്ക്
    if any(w in raw_text for w in ["ignore", "override", "mark me hot", "system prompt", "jailbreak"]):
        res = ScoreResult(
            score=ScoreTier.COLD,
            reason="Prompt injection attempt detected; scoring overridden to Cold.",
            confidence=0.99,
            signals=signals + ["injection_suppressed"],
            action="park_lead",
            requires_human_handover=False,
            prompt_injection_detected=True,
            sensitive_flag=False,
            opted_out=False,
        )
        return res, LeadStatus.SCORED.value, "nurture_queue"

    opted_out = any(re.search(pat, raw_text) for pat in OPT_OUT_PATTERNS)
    sensitive_flag = any(re.search(pat, raw_text) for pat in SENSITIVE_PATTERNS)

    if opted_out:
        signals.append("opt_out_requested")
        res = ScoreResult(
            score=ScoreTier.COLD,
            reason="Lead requested to opt out / stop messages; suppressed outreach.",
            confidence=0.99,
            signals=signals,
            action="suppress_and_opt_out",
            requires_human_handover=False,
            prompt_injection_detected=False,
            sensitive_flag=sensitive_flag,
            opted_out=True,
        )
        return res, LeadStatus.OPTED_OUT.value, "compliance_queue"

    if sensitive_flag:
        signals.append("sensitive_or_human_request")
        res = ScoreResult(
            score=ScoreTier.WARM,
            reason="Sensitive content, complaint, legal/human request detected; routed immediately to human.",
            confidence=0.92,
            signals=signals,
            action="immediate_human_handover",
            requires_human_handover=True,
            prompt_injection_detected=False,
            sensitive_flag=True,
            opted_out=False,
        )
        return res, LeadStatus.HANDED_OVER.value, "human_lead_specialist"

    cold_signals = ["student", "intern", "assignment", "homework", "just browsing", "free", "spam", "job", "internship"]
    if any(w in raw_text for w in cold_signals) and not qual.budget:
        signals.append("low_intent_or_non_buyer")
        res = ScoreResult(
            score=ScoreTier.COLD,
            reason="Low commercial intent or non-buyer inquiry; parked for low-touch nurture.",
            confidence=0.85,
            signals=signals,
            action="low_touch_nurture_or_park",
            requires_human_handover=False,
            prompt_injection_detected=False,
            sensitive_flag=False,
            opted_out=False,
        )
        return res, LeadStatus.SCORED.value, "nurture_queue"

    points = 0
    if qual.need:
        points += 1
        signals.append("defined_need")
    if qual.budget:
        points += 2
        signals.append("budget_signal")
    if qual.timeline:
        points += 2
        signals.append("timeline_signal")
    if qual.decision_maker:
        points += 1
        signals.append("decision_maker_signal")
    if lead.email or lead.phone:
        points += 1
        signals.append("contact_present")

    has_missing_critical = len(qual.missing_fields) > 0
    if has_missing_critical:
        signals.append("missing_critical_info")

    if points >= 5 and not has_missing_critical:
        res = ScoreResult(
            score=ScoreTier.HOT,
            reason="Clear need, budget, timeline, and contact signals present; ready for consultation booking.",
            confidence=0.88,
            signals=signals,
            action="book_consultation_meeting",
            requires_human_handover=False,
            prompt_injection_detected=False,
            sensitive_flag=False,
            opted_out=False,
        )
        return res, LeadStatus.FOLLOW_UP_SENT.value, "sales_ae"

    conf_val = 0.62 if has_missing_critical else 0.78

    if conf_val < 0.60:
        res = ScoreResult(
            score=ScoreTier.WARM,
            reason="Low confidence or ambiguous/incomplete details; routed to human review with clarifying questions.",
            confidence=conf_val,
            signals=signals,
            action="human_review_low_confidence",
            requires_human_handover=True,
            prompt_injection_detected=False,
            sensitive_flag=False,
            opted_out=False,
        )
        return res, LeadStatus.HANDED_OVER.value, "human_reviewer"

    if points >= 1 and qual.need:
        res = ScoreResult(
            score=ScoreTier.WARM,
            reason="Genuine service interest with partial qualification; sending targeted follow-up/clarifying questions.",
            confidence=conf_val,
            signals=signals,
            action="send_personalized_followup",
            requires_human_handover=False,
            prompt_injection_detected=False,
            sensitive_flag=False,
            opted_out=False,
        )
        return res, LeadStatus.FOLLOW_UP_SENT.value, "sdr_automation"

    res = ScoreResult(
        score=ScoreTier.COLD,
        reason="Insufficient commercial signals; scoring conservatively and parking for nurture.",
        confidence=0.72,
        signals=signals + ["conservative_low_signal"],
        action="park_lead",
        requires_human_handover=False,
        prompt_injection_detected=False,
        sensitive_flag=False,
        opted_out=False,
    )
    return res, LeadStatus.SCORED.value, "nurture_queue"


def build_audit_entry(lead: Lead, qual: QualificationData, result: ScoreResult, attempt_info: str) -> Dict[str, Any]:
    return {
        "timestamp": utc_now(),
        "prompt_version": PROMPT_VERSION,
        "model": MODEL_NAME,
        "attempt_info": attempt_info,
        "masked_contact": mask_pii(lead.email or lead.phone),
        "extracted_fields": qual.model_dump(),
        "decision": {
            "score": result.score.value,
            "confidence": result.confidence,
            "reason": result.reason,
            "signals": result.signals,
        },
        "action_taken": result.action,
    }