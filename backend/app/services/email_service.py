"""Outbound email dispatch service supporting simulated outbox and SMTP delivery."""

from email.message import EmailMessage
import logging
import smtplib
from typing import Dict, Optional

from ..config import Settings, get_settings
from ..database import DatabaseManager

logger = logging.getLogger(__name__)


class EmailService:
    """Sends approved IT support replies and logs delivery in SQLite."""

    def __init__(
        self,
        db: DatabaseManager,
        settings: Optional[Settings] = None,
    ) -> None:
        self.db = db
        self.settings = settings or get_settings()

    def send_ticket_reply(
        self,
        ticket_id: str,
        recipient_email: str,
        ticket_subject: str,
        body: str,
    ) -> Dict:
        """Dispatch an approved response via configured mode and record an outbox entry."""
        email_subject = f"[{ticket_id}] Re: {ticket_subject}"

        if self.settings.email_mode == "smtp":
            self._send_via_smtp(
                recipient_email=recipient_email,
                subject=email_subject,
                body=body,
            )
            status = "Sent via SMTP"
            mode = "smtp"
        else:
            logger.info(
                "Simulated email dispatch for %s -> %s", ticket_id, recipient_email
            )
            status = "Simulated - Logged to Outbox"
            mode = "simulated"

        return self.db.insert_email_log(
            ticket_id=ticket_id,
            recipient_email=recipient_email,
            subject=email_subject,
            body=body,
            delivery_mode=mode,
            status=status,
        )

    def send_critical_escalation_alert(
        self,
        ticket_id: str,
        escalated_to: str,
        ticket_subject: str,
        category: str,
        reason: str,
    ) -> Dict:
        """Notify senior IT engineering about a newly escalated critical ticket."""
        recipient = self.settings.senior_engineering_email
        alert_subject = f"[CRITICAL ESCALATION][{ticket_id}] {ticket_subject}"
        alert_body = (
            f"Critical IT Support Ticket Escalation\n"
            f"Ticket ID: {ticket_id}\n"
            f"Assigned Group: {escalated_to}\n"
            f"Category: {category}\n"
            f"Reason: {reason or 'Classified as Critical severity by AI Triage.'}\n\n"
            "Action Required: Review the ticket and KB context in the Admin Dashboard "
            "before sending any technical response to the employee."
        )

        if self.settings.email_mode == "smtp":
            try:
                self._send_via_smtp(recipient, alert_subject, alert_body)
                status = "Escalation Alert Sent via SMTP"
                mode = "smtp"
            except Exception as exc:
                logger.warning("SMTP escalation alert failed (%s); logging locally.", exc)
                status = f"Escalation Logged (SMTP Error: {type(exc).__name__})"
                mode = "simulated"
        else:
            status = "Simulated Escalation Alert - Logged"
            mode = "simulated"

        return self.db.insert_email_log(
            ticket_id=ticket_id,
            recipient_email=recipient,
            subject=alert_subject,
            body=alert_body,
            delivery_mode=mode,
            status=status,
        )

    def _send_via_smtp(self, recipient_email: str, subject: str, body: str) -> None:
        msg = EmailMessage()
        msg["From"] = self.settings.smtp_from_email
        msg["To"] = recipient_email
        msg["Subject"] = subject
        msg.set_content(body)

        with smtplib.SMTP(self.settings.smtp_host, self.settings.smtp_port, timeout=15) as server:
            if self.settings.smtp_use_tls:
                server.starttls()
            if self.settings.smtp_username and self.settings.smtp_password:
                server.login(self.settings.smtp_username, self.settings.smtp_password)
            server.send_message(msg)
