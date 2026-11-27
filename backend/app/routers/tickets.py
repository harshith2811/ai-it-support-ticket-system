"""FastAPI router for IT support ticket intake, triage, escalation, and human approval."""

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status

from ..container import ServiceContainer, get_container
from ..models import (
    AnalyticsSummary,
    EmailLogResponse,
    TicketApproveRequest,
    TicketCreateRequest,
    TicketRegenerateRequest,
    TicketRejectRequest,
    TicketResponse,
)
from ..services.ticket_service import InvalidTicketStateError, TicketNotFoundError

router = APIRouter(prefix="/api", tags=["Tickets"])


@router.post(
    "/tickets",
    response_model=TicketResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Submit a new IT support ticket",
)
def create_ticket(
    payload: TicketCreateRequest,
    container: ServiceContainer = Depends(get_container),
) -> TicketResponse:
    try:
        ticket = container.ticket_service.submit_ticket(payload)
        container.realtime.publish(
            "ticket_created",
            {
                "ticket_id": ticket.ticket_id,
                "employee_name": ticket.employee_name,
                "employee_email": ticket.employee_email,
                "subject": ticket.subject,
                "category": ticket.category.value,
                "priority": ticket.priority.value,
                "is_critical": ticket.is_critical,
                "escalated_to": ticket.escalated_to,
                "ticket_status": ticket.ticket_status.value,
                "approval_status": ticket.approval_status.value,
            },
        )
        return ticket
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to process support ticket: {exc}",
        ) from exc


@router.get(
    "/tickets",
    response_model=List[TicketResponse],
    summary="List support tickets with optional filters",
)
def list_tickets(
    category: Optional[str] = Query(default=None),
    priority: Optional[str] = Query(default=None),
    approval_status: Optional[str] = Query(default=None),
    ticket_status: Optional[str] = Query(default=None),
    employee_email: Optional[str] = Query(default=None),
    critical_only: bool = Query(default=False),
    search: Optional[str] = Query(default=None),
    container: ServiceContainer = Depends(get_container),
) -> List[TicketResponse]:
    return container.ticket_service.list_tickets(
        category=category,
        priority=priority,
        approval_status=approval_status,
        ticket_status=ticket_status,
        employee_email=employee_email,
        critical_only=critical_only,
        search_query=search,
    )


@router.get(
    "/tickets/{ticket_id}",
    response_model=TicketResponse,
    summary="Retrieve full details and audit history for a ticket",
)
def get_ticket(
    ticket_id: str,
    container: ServiceContainer = Depends(get_container),
) -> TicketResponse:
    try:
        return container.ticket_service.get_ticket(ticket_id)
    except TicketNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post(
    "/tickets/{ticket_id}/approve",
    response_model=TicketResponse,
    summary="Approve (and optionally edit) the AI reply and send it to the employee",
)
def approve_ticket(
    ticket_id: str,
    payload: TicketApproveRequest,
    container: ServiceContainer = Depends(get_container),
) -> TicketResponse:
    try:
        ticket = container.ticket_service.approve_ticket(ticket_id, payload)
        container.realtime.publish(
            "ticket_approved",
            {
                "ticket_id": ticket.ticket_id,
                "employee_email": ticket.employee_email,
                "ticket_status": ticket.ticket_status.value,
                "approval_status": ticket.approval_status.value,
                "reviewed_by": ticket.reviewed_by,
            },
        )
        return ticket
    except TicketNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except InvalidTicketStateError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to approve and dispatch reply: {exc}",
        ) from exc


@router.post(
    "/tickets/{ticket_id}/reject",
    response_model=TicketResponse,
    summary="Reject the AI reply without sending it",
)
def reject_ticket(
    ticket_id: str,
    payload: TicketRejectRequest,
    container: ServiceContainer = Depends(get_container),
) -> TicketResponse:
    try:
        ticket = container.ticket_service.reject_ticket(ticket_id, payload)
        container.realtime.publish(
            "ticket_rejected",
            {
                "ticket_id": ticket.ticket_id,
                "employee_email": ticket.employee_email,
                "ticket_status": ticket.ticket_status.value,
                "approval_status": ticket.approval_status.value,
                "is_escalated": ticket.is_escalated,
                "reviewed_by": ticket.reviewed_by,
            },
        )
        return ticket
    except TicketNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except InvalidTicketStateError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.post(
    "/tickets/{ticket_id}/regenerate",
    response_model=TicketResponse,
    summary="Regenerate the AI draft response with optional admin guidance",
)
def regenerate_ticket_draft(
    ticket_id: str,
    payload: TicketRegenerateRequest,
    container: ServiceContainer = Depends(get_container),
) -> TicketResponse:
    try:
        ticket = container.ticket_service.regenerate_draft(ticket_id, payload)
        container.realtime.publish(
            "ticket_regenerated",
            {"ticket_id": ticket.ticket_id, "employee_email": ticket.employee_email},
        )
        return ticket
    except TicketNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except InvalidTicketStateError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.get(
    "/analytics",
    response_model=AnalyticsSummary,
    summary="Retrieve ticket and knowledge base analytics metrics",
)
def get_analytics(
    container: ServiceContainer = Depends(get_container),
) -> AnalyticsSummary:
    return container.ticket_service.get_analytics()


@router.get(
    "/emails",
    response_model=List[EmailLogResponse],
    summary="List sent and escalation email audit logs",
)
def list_emails(
    ticket_id: Optional[str] = Query(default=None),
    container: ServiceContainer = Depends(get_container),
) -> List[EmailLogResponse]:
    return container.ticket_service.list_email_logs(ticket_id=ticket_id)
