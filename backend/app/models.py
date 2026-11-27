"""Pydantic models and domain enums for the IT Support Ticket System."""

from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, EmailStr, Field, field_validator


class IssueCategory(str, Enum):
    NETWORK = "Network Issues"
    VPN = "VPN Issues"
    HARDWARE = "Hardware Issues"
    SOFTWARE = "Software Issues"
    EMAIL = "Email Issues"
    ACCOUNT_PASSWORD = "Account and Password Issues"
    DATABASE = "Database Issues"
    OTHER = "Other Issues"


class TicketPriority(str, Enum):
    LOW = "Low"
    MEDIUM = "Medium"
    HIGH = "High"
    CRITICAL = "Critical"


class ApprovalStatus(str, Enum):
    PENDING = "Pending"
    APPROVED = "Approved"
    REJECTED = "Rejected"


class TicketStatus(str, Enum):
    OPEN = "Open"
    PENDING_APPROVAL = "Pending Approval"
    ESCALATED = "Escalated"
    RESOLVED = "Resolved"
    REJECTED = "Rejected"


class TicketCreateRequest(BaseModel):
    """Validated payload submitted from the Streamlit Support Request form."""

    employee_name: str = Field(..., min_length=2, max_length=120, description="Full name of the employee")
    employee_email: EmailStr = Field(..., description="Corporate email address of the employee")
    employee_department: str = Field(default="General", min_length=2, max_length=100)
    employee_id: Optional[str] = Field(default=None, max_length=50)
    subject: str = Field(..., min_length=4, max_length=200, description="Short ticket summary")
    description: str = Field(..., min_length=10, max_length=5000, description="Detailed problem description")

    @field_validator("employee_name", "employee_department", "subject", "description")
    @classmethod
    def strip_whitespace(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field must not be blank.")
        return cleaned

    @field_validator("employee_id")
    @classmethod
    def normalize_employee_id(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class ClassificationResult(BaseModel):
    """Structured output schema returned by Gemini classification."""

    category: IssueCategory
    priority: TicketPriority
    is_critical: bool
    critical_reason: str = ""
    reasoning: str = ""
    confidence: float = Field(default=0.85, ge=0.0, le=1.0)


class RetrievedChunk(BaseModel):
    """A single knowledge base chunk retrieved from ChromaDB."""

    chunk_id: str
    doc_id: str
    filename: str
    page_number: int
    content: str
    relevance_score: float = Field(ge=0.0, le=1.0)


class TicketApproveRequest(BaseModel):
    """Payload to approve (and optionally edit) a drafted ticket response."""

    edited_response: str = Field(..., min_length=10, max_length=10000)
    reviewed_by: str = Field(default="IT Support Admin", min_length=2, max_length=120)
    review_notes: Optional[str] = Field(default=None, max_length=1000)

    @field_validator("edited_response", "reviewed_by")
    @classmethod
    def strip_required(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be empty.")
        return cleaned


class TicketRejectRequest(BaseModel):
    """Payload to reject an AI-generated ticket response."""

    reviewed_by: str = Field(default="IT Support Admin", min_length=2, max_length=120)
    review_notes: str = Field(..., min_length=3, max_length=1000)
    escalate_to_senior: bool = Field(default=False)


class TicketRegenerateRequest(BaseModel):
    """Payload to regenerate the AI draft with optional administrator guidance."""

    admin_guidance: Optional[str] = Field(default=None, max_length=1000)


class TicketEventRecord(BaseModel):
    """Audit trail event for a ticket."""

    id: int
    ticket_id: str
    event_type: str
    actor: str
    details: str
    created_at: str


class TicketResponse(BaseModel):
    """Complete ticket representation returned by FastAPI endpoints."""

    ticket_id: str
    employee_name: str
    employee_email: str
    employee_department: str
    employee_id: Optional[str] = None
    subject: str
    description: str
    category: IssueCategory
    priority: TicketPriority
    is_critical: bool
    is_escalated: bool
    escalated_to: Optional[str] = None
    escalation_reason: Optional[str] = None
    ai_reasoning: Optional[str] = None
    ai_model_used: Optional[str] = None
    ai_draft_response: str
    final_response: Optional[str] = None
    retrieved_sources: List[RetrievedChunk] = Field(default_factory=list)
    approval_status: ApprovalStatus
    ticket_status: TicketStatus
    reviewed_by: Optional[str] = None
    review_notes: Optional[str] = None
    reviewed_at: Optional[str] = None
    created_at: str
    updated_at: str
    events: List[TicketEventRecord] = Field(default_factory=list)


class KnowledgeDocumentResponse(BaseModel):
    """Metadata for an indexed troubleshooting PDF."""

    doc_id: str
    filename: str
    file_path: str
    page_count: int
    chunk_count: int
    embedding_provider: str
    uploaded_at: str


class KBSearchRequest(BaseModel):
    """Semantic search request for testing ChromaDB retrieval."""

    query: str = Field(..., min_length=2, max_length=1000)
    top_k: int = Field(default=4, ge=1, le=20)


class KBSearchResponse(BaseModel):
    """Semantic search response."""

    query: str
    results: List[RetrievedChunk]


class EmailLogResponse(BaseModel):
    """Sent email audit record."""

    id: int
    ticket_id: str
    recipient_email: str
    subject: str
    body: str
    delivery_mode: str
    status: str
    sent_at: str


class AnalyticsSummary(BaseModel):
    """Dashboard metrics summary."""

    total_tickets: int
    pending_approval: int
    escalated_tickets: int
    critical_tickets: int
    resolved_tickets: int
    rejected_tickets: int
    by_category: dict[str, int]
    by_priority: dict[str, int]
    by_status: dict[str, int]
    kb_documents_count: int
    kb_chunks_count: int
    emails_sent_count: int


class HealthResponse(BaseModel):
    """System readiness and health check response."""

    status: str
    gemini_configured: bool
    gemini_model: str
    active_embedding_provider: str
    email_mode: str
    sqlite_ok: bool
    kb_documents_count: int
    kb_chunks_count: int
