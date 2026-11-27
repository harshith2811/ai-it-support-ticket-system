"""Core ticket triage, RAG retrieval, escalation, and human approval workflow service."""

import logging
from typing import Dict, List, Optional

from ..config import Settings, get_settings
from ..database import DatabaseManager, utc_now_iso
from ..models import (
    AnalyticsSummary,
    ApprovalStatus,
    EmailLogResponse,
    IssueCategory,
    TicketApproveRequest,
    TicketCreateRequest,
    TicketPriority,
    TicketRegenerateRequest,
    TicketRejectRequest,
    TicketResponse,
    TicketStatus,
)
from .email_service import EmailService
from .gemini_service import GeminiService
from .rag_service import RAGService

logger = logging.getLogger(__name__)

ESCALATION_TEAM_MAP: Dict[IssueCategory, str] = {
    IssueCategory.NETWORK: "Senior Network & Infrastructure Engineering",
    IssueCategory.VPN: "Senior Network & Remote Access Engineering",
    IssueCategory.DATABASE: "Senior Database Reliability Engineering (DBA)",
    IssueCategory.EMAIL: "Senior Messaging & Collaboration Engineering",
    IssueCategory.ACCOUNT_PASSWORD: "Senior Identity & Security Operations (IAM/SOC)",
    IssueCategory.HARDWARE: "Senior Endpoint & Infrastructure Engineering",
    IssueCategory.SOFTWARE: "Senior Enterprise Applications Engineering",
    IssueCategory.OTHER: "Senior IT Systems Engineering On-Call",
}


class TicketNotFoundError(LookupError):
    """Raised when a ticket ID does not exist."""


class InvalidTicketStateError(ValueError):
    """Raised when an invalid state transition is requested."""


class TicketService:
    """Coordinates ticket intake, AI triage, RAG retrieval, escalation, and human approval."""

    def __init__(
        self,
        db: DatabaseManager,
        rag: RAGService,
        gemini: GeminiService,
        email_service: EmailService,
        settings: Optional[Settings] = None,
    ) -> None:
        self.db = db
        self.rag = rag
        self.gemini = gemini
        self.email_service = email_service
        self.settings = settings or get_settings()

    def submit_ticket(self, req: TicketCreateRequest) -> TicketResponse:
        """Process a newly submitted support request through AI triage, RAG, and escalation."""
        ticket_id = self.db.generate_next_ticket_id()
        now = utc_now_iso()

        # 1. Classify issue category, priority, and criticality via Gemini
        classification, classify_model = self.gemini.classify_ticket(
            subject=req.subject,
            description=req.description,
        )

        # 2. Retrieve relevant troubleshooting chunks from ChromaDB
        query_text = f"{req.subject}\n{req.description}\nCategory: {classification.category.value}"
        try:
            retrieved_chunks = self.rag.retrieve(query_text)
        except Exception as exc:
            logger.exception("RAG retrieval failed for %s: %s", ticket_id, exc)
            retrieved_chunks = []

        # 3. Determine escalation routing for Critical issues
        is_critical = classification.is_critical or classification.priority == TicketPriority.CRITICAL
        is_escalated = is_critical
        escalated_to = ESCALATION_TEAM_MAP.get(
            classification.category, "Senior IT Systems Engineering On-Call"
        ) if is_escalated else None
        escalation_reason = (
            classification.critical_reason or classification.reasoning
            if is_escalated
            else None
        )
        ticket_status = (
            TicketStatus.ESCALATED.value
            if is_escalated
            else TicketStatus.PENDING_APPROVAL.value
        )

        # 4. Generate grounded email reply draft via Gemini
        draft_text, draft_model = self.gemini.draft_response(
            ticket_id=ticket_id,
            employee_name=req.employee_name,
            subject=req.subject,
            description=req.description,
            classification=classification,
            retrieved_chunks=retrieved_chunks,
            escalated_to=escalated_to,
        )

        # 5. Persist ticket in SQLite
        record = {
            "ticket_id": ticket_id,
            "employee_name": req.employee_name,
            "employee_email": str(req.employee_email),
            "employee_department": req.employee_department,
            "employee_id": req.employee_id,
            "subject": req.subject,
            "description": req.description,
            "category": classification.category.value,
            "priority": classification.priority.value,
            "is_critical": is_critical,
            "is_escalated": is_escalated,
            "escalated_to": escalated_to,
            "escalation_reason": escalation_reason,
            "ai_reasoning": classification.reasoning,
            "ai_model_used": f"classify:{classify_model} | draft:{draft_model}",
            "ai_draft_response": draft_text,
            "final_response": None,
            "retrieved_sources": [c.model_dump() for c in retrieved_chunks],
            "approval_status": ApprovalStatus.PENDING.value,
            "ticket_status": ticket_status,
            "reviewed_by": None,
            "review_notes": None,
            "reviewed_at": None,
            "created_at": now,
            "updated_at": now,
        }
        self.db.insert_ticket(record)

        # 6. Audit events & critical escalation alert
        self.db.add_ticket_event(
            ticket_id,
            "TICKET_CREATED",
            req.employee_name,
            f"Submitted ticket '{req.subject}' ({req.employee_department}).",
        )
        self.db.add_ticket_event(
            ticket_id,
            "AI_TRIAGED",
            classify_model,
            (
                f"Category={classification.category.value}, "
                f"Priority={classification.priority.value}, "
                f"KB Chunks Retrieved={len(retrieved_chunks)}."
            ),
        )
        if is_escalated and escalated_to:
            self.db.add_ticket_event(
                ticket_id,
                "CRITICAL_ESCALATED",
                "Triage Policy",
                f"Escalated to {escalated_to}. Reason: {escalation_reason or 'Critical severity'}",
            )
            self.email_service.send_critical_escalation_alert(
                ticket_id=ticket_id,
                escalated_to=escalated_to,
                ticket_subject=req.subject,
                category=classification.category.value,
                reason=escalation_reason or "",
            )

        stored = self.db.get_ticket(ticket_id)
        assert stored is not None
        return TicketResponse(**stored)

    def get_ticket(self, ticket_id: str) -> TicketResponse:
        row = self.db.get_ticket(ticket_id)
        if not row:
            raise TicketNotFoundError(f"Ticket '{ticket_id}' not found.")
        return TicketResponse(**row)

    def list_tickets(
        self,
        category: Optional[str] = None,
        priority: Optional[str] = None,
        approval_status: Optional[str] = None,
        ticket_status: Optional[str] = None,
        employee_email: Optional[str] = None,
        critical_only: bool = False,
        search_query: Optional[str] = None,
    ) -> List[TicketResponse]:
        rows = self.db.list_tickets(
            category=category,
            priority=priority,
            approval_status=approval_status,
            ticket_status=ticket_status,
            employee_email=employee_email,
            critical_only=critical_only,
            search_query=search_query,
        )
        return [TicketResponse(**r) for r in rows]

    def approve_ticket(self, ticket_id: str, req: TicketApproveRequest) -> TicketResponse:
        """Approve (with optional admin edits) and send the reply to the employee."""
        existing = self.db.get_ticket(ticket_id)
        if not existing:
            raise TicketNotFoundError(f"Ticket '{ticket_id}' not found.")

        if existing["approval_status"] == ApprovalStatus.APPROVED.value:
            raise InvalidTicketStateError(
                f"Ticket '{ticket_id}' has already been approved and sent."
            )

        email_log = self.email_service.send_ticket_reply(
            ticket_id=ticket_id,
            recipient_email=existing["employee_email"],
            ticket_subject=existing["subject"],
            body=req.edited_response,
        )

        now = utc_now_iso()
        self.db.update_ticket(
            ticket_id,
            {
                "final_response": req.edited_response,
                "approval_status": ApprovalStatus.APPROVED.value,
                "ticket_status": TicketStatus.RESOLVED.value,
                "reviewed_by": req.reviewed_by,
                "review_notes": req.review_notes,
                "reviewed_at": now,
            },
        )
        self.db.add_ticket_event(
            ticket_id,
            "RESPONSE_APPROVED_AND_SENT",
            req.reviewed_by,
            f"Approved reply and dispatched ({email_log['status']}) to {existing['employee_email']}.",
        )
        updated = self.db.get_ticket(ticket_id)
        assert updated is not None
        return TicketResponse(**updated)

    def reject_ticket(self, ticket_id: str, req: TicketRejectRequest) -> TicketResponse:
        """Reject the AI draft, prevent sending, and optionally escalate to Senior IT."""
        existing = self.db.get_ticket(ticket_id)
        if not existing:
            raise TicketNotFoundError(f"Ticket '{ticket_id}' not found.")

        if existing["approval_status"] == ApprovalStatus.APPROVED.value:
            raise InvalidTicketStateError(
                f"Ticket '{ticket_id}' is already approved and sent; cannot reject."
            )

        now = utc_now_iso()
        updates: Dict = {
            "approval_status": ApprovalStatus.REJECTED.value,
            "reviewed_by": req.reviewed_by,
            "review_notes": req.review_notes,
            "reviewed_at": now,
        }

        if req.escalate_to_senior or existing["is_critical"]:
            category_enum = IssueCategory(existing["category"])
            escalated_to = existing.get("escalated_to") or ESCALATION_TEAM_MAP.get(
                category_enum, "Senior IT Systems Engineering On-Call"
            )
            updates["is_escalated"] = True
            updates["escalated_to"] = escalated_to
            updates["escalation_reason"] = req.review_notes
            updates["ticket_status"] = TicketStatus.ESCALATED.value
        else:
            updates["ticket_status"] = TicketStatus.REJECTED.value

        self.db.update_ticket(ticket_id, updates)
        self.db.add_ticket_event(
            ticket_id,
            "RESPONSE_REJECTED",
            req.reviewed_by,
            f"Draft rejected. Notes: {req.review_notes}",
        )
        updated = self.db.get_ticket(ticket_id)
        assert updated is not None
        return TicketResponse(**updated)

    def regenerate_draft(
        self, ticket_id: str, req: TicketRegenerateRequest
    ) -> TicketResponse:
        """Re-run RAG retrieval and Gemini drafting using optional administrator guidance."""
        existing = self.db.get_ticket(ticket_id)
        if not existing:
            raise TicketNotFoundError(f"Ticket '{ticket_id}' not found.")

        if existing["approval_status"] == ApprovalStatus.APPROVED.value:
            raise InvalidTicketStateError(
                f"Ticket '{ticket_id}' is already approved and sent."
            )

        classification_data = {
            "category": existing["category"],
            "priority": existing["priority"],
            "is_critical": existing["is_critical"],
            "critical_reason": existing.get("escalation_reason") or "",
            "reasoning": existing.get("ai_reasoning") or "",
        }
        from ..models import ClassificationResult

        classification = ClassificationResult(**classification_data)
        query_text = f"{existing['subject']}\n{existing['description']}\n{req.admin_guidance or ''}"
        retrieved_chunks = self.rag.retrieve(query_text)

        draft_text, draft_model = self.gemini.draft_response(
            ticket_id=ticket_id,
            employee_name=existing["employee_name"],
            subject=existing["subject"],
            description=existing["description"],
            classification=classification,
            retrieved_chunks=retrieved_chunks,
            escalated_to=existing.get("escalated_to"),
            admin_guidance=req.admin_guidance,
        )

        new_status = (
            TicketStatus.ESCALATED.value
            if existing["is_escalated"]
            else TicketStatus.PENDING_APPROVAL.value
        )
        self.db.update_ticket(
            ticket_id,
            {
                "ai_draft_response": draft_text,
                "retrieved_sources": [c.model_dump() for c in retrieved_chunks],
                "approval_status": ApprovalStatus.PENDING.value,
                "ticket_status": new_status,
            },
        )
        self.db.add_ticket_event(
            ticket_id,
            "DRAFT_REGENERATED",
            draft_model,
            f"Regenerated draft ({len(retrieved_chunks)} KB chunks). Guidance: {req.admin_guidance or 'None'}",
        )
        updated = self.db.get_ticket(ticket_id)
        assert updated is not None
        return TicketResponse(**updated)

    def get_analytics(self) -> AnalyticsSummary:
        chunks_count = self.rag.count_chunks()
        summary = self.db.get_analytics_summary(kb_chunks_count=chunks_count)
        return AnalyticsSummary(**summary)

    def list_email_logs(self, ticket_id: Optional[str] = None) -> List[EmailLogResponse]:
        rows = self.db.list_email_logs(ticket_id=ticket_id)
        return [EmailLogResponse(**r) for r in rows]
