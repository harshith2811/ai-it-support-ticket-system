"""Google Gemini API service for ticket classification, criticality detection, and grounded email drafting."""

import logging
import re
from typing import List, Optional, Tuple

from google import genai
from google.genai import types

from ..config import Settings, get_settings
from ..models import (
    ClassificationResult,
    IssueCategory,
    RetrievedChunk,
    TicketPriority,
)

logger = logging.getLogger(__name__)

CLASSIFICATION_SYSTEM_PROMPT = """
You are an enterprise Tier-2 IT Service Desk triage specialist.
Analyze the employee's IT support ticket and classify it accurately.

Allowed Categories (choose exactly one):
- Network Issues
- VPN Issues
- Hardware Issues
- Software Issues
- Email Issues
- Account and Password Issues
- Database Issues
- Other Issues

Allowed Priorities (choose exactly one):
- Low: Minor inconvenience, single user, clear workaround exists.
- Medium: Standard single-user disruption impairing work without complete stoppage.
- High: Urgent blocker for an individual or team, deadline impact, or repeated failure.
- Critical: Organization-wide outage, production database/system down, core network failure, suspected security breach/ransomware, or mass inability to work.

Rules for `is_critical`:
- Set `is_critical` to true ONLY when `priority` is "Critical" (e.g., production outage, multi-user service disruption, data loss/corruption, core infrastructure failure, or active security incident).
- Always keep `priority == "Critical"` and `is_critical == true` mutually consistent.
- Provide concise reasoning explaining the category and priority decision.
""".strip()

DRAFTING_SYSTEM_PROMPT = """
You are a professional enterprise IT Support Specialist drafting an email reply to an employee.

STRICT GROUNDING RULES:
1. Base all technical troubleshooting instructions EXCLUSIVELY on the provided Knowledge Base Excerpts.
2. NEVER invent commands, URLs, IP addresses, server names, configuration flags, or troubleshooting steps that are not explicitly stated in the provided Knowledge Base Excerpts.
3. If the provided Knowledge Base Excerpts are empty or do not fully resolve the problem, DO NOT guess technical steps. Instead, politely acknowledge the ticket, summarize what is confirmed, and inform the employee that an IT specialist is reviewing the request.
4. For CRITICAL / ESCALATED tickets: DO NOT provide unverified or risky self-service technical steps. Politely reassure the employee that the issue is marked Critical and has been escalated to Senior IT Engineering, and ask only for helpful non-invasive context (such as exact error timestamps, affected scope, or error codes) if missing.
5. Keep the tone polite, clear, structured, and ready to send after human review. Do not include placeholder brackets like [Your Name] — sign off as "IT Support Team".
""".strip()


class GeminiService:
    """Wrapper around Google Gemini (`google-genai`) with safe deterministic fallback."""

    def __init__(self, settings: Optional[Settings] = None) -> None:
        self.settings = settings or get_settings()
        self._client: Optional[genai.Client] = None

    def _get_client(self) -> genai.Client:
        if self._client is None:
            self._client = genai.Client(api_key=self.settings.gemini_api_key)
        return self._client

    def classify_ticket(
        self, subject: str, description: str
    ) -> Tuple[ClassificationResult, str]:
        """Classify issue category, priority, and criticality using Gemini."""
        if not self.settings.is_gemini_configured:
            logger.info("GEMINI_API_KEY not configured; using rule-based classification fallback.")
            return self._fallback_classify(
                subject,
                description,
                note="GEMINI_API_KEY is not configured; classified via rule-based fallback.",
            ), "fallback-rule-engine"

        prompt = (
            f"Ticket Subject: {subject}\n\n"
            f"Ticket Description:\n{description}\n"
        )
        try:
            client = self._get_client()
            response = client.models.generate_content(
                model=self.settings.gemini_model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=CLASSIFICATION_SYSTEM_PROMPT,
                    temperature=0.1,
                    response_mime_type="application/json",
                    response_schema=ClassificationResult,
                ),
            )
            if getattr(response, "parsed", None) is not None:
                result = ClassificationResult.model_validate(response.parsed)
            else:
                result = ClassificationResult.model_validate_json(response.text)

            result = self._normalize_classification(result)
            return result, self.settings.gemini_model
        except Exception as exc:
            logger.exception("Gemini classification failed: %s", exc)
            return self._fallback_classify(
                subject,
                description,
                note=f"Gemini API fallback triggered ({type(exc).__name__}: {exc}).",
            ), f"fallback-after-error ({type(exc).__name__})"

    def draft_response(
        self,
        ticket_id: str,
        employee_name: str,
        subject: str,
        description: str,
        classification: ClassificationResult,
        retrieved_chunks: List[RetrievedChunk],
        escalated_to: Optional[str] = None,
        admin_guidance: Optional[str] = None,
    ) -> Tuple[str, str]:
        """Generate a grounded, polite email draft based strictly on retrieved KB chunks."""
        if not self.settings.is_gemini_configured:
            return self._fallback_draft(
                ticket_id=ticket_id,
                employee_name=employee_name,
                subject=subject,
                classification=classification,
                retrieved_chunks=retrieved_chunks,
                escalated_to=escalated_to,
            ), "fallback-template"

        kb_context = self._format_kb_context(retrieved_chunks)
        guidance_block = (
            f"\nAdministrator Guidance for Redraft:\n{admin_guidance}\n"
            if admin_guidance
            else ""
        )

        escalation_note = (
            f"YES — Escalated to {escalated_to or 'Senior IT Engineering'}. "
            "Do NOT provide unverified technical troubleshooting commands."
            if classification.is_critical
            else "No"
        )

        prompt = (
            f"Ticket ID: {ticket_id}\n"
            f"Employee Name: {employee_name}\n"
            f"Subject: {subject}\n"
            f"Detected Category: {classification.category.value}\n"
            f"Detected Priority: {classification.priority.value}\n"
            f"Critical / Escalated: {escalation_note}\n\n"
            f"Employee Issue Description:\n{description}\n\n"
            f"Knowledge Base Excerpts:\n{kb_context}\n"
            f"{guidance_block}\n"
            "Write only the email body (including greeting and sign-off) ready for IT admin review."
        )

        try:
            client = self._get_client()
            response = client.models.generate_content(
                model=self.settings.gemini_model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=DRAFTING_SYSTEM_PROMPT,
                    temperature=0.2,
                ),
            )
            draft_text = (response.text or "").strip()
            if not draft_text:
                raise ValueError("Gemini returned an empty draft response.")
            return draft_text, self.settings.gemini_model
        except Exception as exc:
            logger.exception("Gemini drafting failed: %s", exc)
            return self._fallback_draft(
                ticket_id=ticket_id,
                employee_name=employee_name,
                subject=subject,
                classification=classification,
                retrieved_chunks=retrieved_chunks,
                escalated_to=escalated_to,
            ), f"fallback-after-error ({type(exc).__name__})"

    @staticmethod
    def _normalize_classification(result: ClassificationResult) -> ClassificationResult:
        is_crit = result.is_critical or result.priority == TicketPriority.CRITICAL
        priority = TicketPriority.CRITICAL if is_crit else result.priority
        return ClassificationResult(
            category=result.category,
            priority=priority,
            is_critical=is_crit,
            critical_reason=result.critical_reason,
            reasoning=result.reasoning,
            confidence=result.confidence,
        )

    @staticmethod
    def _format_kb_context(chunks: List[RetrievedChunk]) -> str:
        if not chunks:
            return (
                "[NO RELEVANT KNOWLEDGE BASE EXCERPTS FOUND — "
                "Do not invent technical steps; acknowledge the ticket and note specialist review.]"
            )
        formatted = []
        for idx, chunk in enumerate(chunks, start=1):
            formatted.append(
                f"--- Excerpt {idx} (Source: {chunk.filename}, Page {chunk.page_number}, "
                f"Relevance: {chunk.relevance_score:.2f}) ---\n{chunk.content}"
            )
        return "\n\n".join(formatted)

    @staticmethod
    def _fallback_classify(
        subject: str, description: str, note: str
    ) -> ClassificationResult:
        text = f"{subject} {description}".lower()

        critical_patterns = [
            r"\bproduction\b.*\b(down|outage|corrupt|offline|unreachable)\b",
            r"\b(entire|whole|all)\s+(company|office|hq|employees|users|team)\b",
            r"\b(entire|whole)\s+\w*\s*(floor|building|office|company|hq|network)\b",
            r"\ball\s+\d+\+?\s+(employees|users)\b",
            r"\bcompletely offline\b",
            r"\b(ransomware|security breach|data breach|compromised|hacked|unauthorized access)\b",
            r"\bcore switch\b.*\b(down|failed|offline)\b",
            r"\b(mail server|database server|db server)\b.*\b(down|crashed|deadlock|corrupt)\b",
            r"\bp0\b|\bsev[- ]?1\b|\bcritical outage\b",
        ]
        is_critical = any(re.search(pat, text) for pat in critical_patterns)

        category = IssueCategory.OTHER
        if any(k in text for k in ("vpn", "anyconnect", "globalprotect", "split tunnel", "wireguard", "openvpn")):
            category = IssueCategory.VPN
        elif any(k in text for k in ("database", "postgres", "mysql", "sql", "oracle", "deadlock", "connection pool", "query timeout")):
            category = IssueCategory.DATABASE
        elif any(k in text for k in ("password", "locked out", "locking out", "lockout", "mfa", "2fa", "active directory", "sso", "login", "account locked", "reset password")):
            category = IssueCategory.ACCOUNT_PASSWORD
        elif any(k in text for k in ("outlook", "email", "smtp", "imap", "exchange", "mailbox", "bounce", "ost file")):
            category = IssueCategory.EMAIL
        elif any(k in text for k in ("wifi", "wi-fi", "ethernet", "dns", "dhcp", "switch", "router", "firewall", "internet", "network", "latency", "packet loss")):
            category = IssueCategory.NETWORK
        elif any(k in text for k in ("laptop", "dock", "docking", "monitor", "keyboard", "battery", "overheating", "printer", "usb", "hardware", "screen")):
            category = IssueCategory.HARDWARE
        elif any(k in text for k in ("software", "install", "crash", "license", "excel", "teams", "zoom", "vscode", "browser", "application", "update")):
            category = IssueCategory.SOFTWARE

        if is_critical:
            priority = TicketPriority.CRITICAL
            critical_reason = "Detected high-impact outage/security/production keywords."
        elif any(k in text for k in ("urgent", "asap", "blocked", "cannot work", "deadline", "failing repeatedly")):
            priority = TicketPriority.HIGH
            critical_reason = ""
        elif any(k in text for k in ("question", "how to", "minor", "whenever", "low priority")):
            priority = TicketPriority.LOW
            critical_reason = ""
        else:
            priority = TicketPriority.MEDIUM
            critical_reason = ""

        return ClassificationResult(
            category=category,
            priority=priority,
            is_critical=is_critical,
            critical_reason=critical_reason,
            reasoning=note,
            confidence=0.65,
        )

    @staticmethod
    def _fallback_draft(
        ticket_id: str,
        employee_name: str,
        subject: str,
        classification: ClassificationResult,
        retrieved_chunks: List[RetrievedChunk],
        escalated_to: Optional[str],
    ) -> str:
        if classification.is_critical:
            return (
                f"Hi {employee_name},\n\n"
                f"We have received your support request \"{subject}\" (Ticket ID: {ticket_id}).\n\n"
                f"Because this issue has been classified as CRITICAL ({classification.category.value}), "
                f"it has been immediately escalated to our {escalated_to or 'Senior IT Engineering Team'} "
                "for urgent investigation. To ensure system safety, we are not issuing automated "
                "troubleshooting steps until a senior engineer reviews the incident.\n\n"
                "If you have exact failure timestamps, affected hostnames, or error screenshots, "
                "please reply with those details so our engineering team can act faster.\n\n"
                "Best regards,\n"
                "IT Support Team"
            )

        if not retrieved_chunks:
            return (
                f"Hi {employee_name},\n\n"
                f"Thank you for contacting IT Support regarding \"{subject}\" (Ticket ID: {ticket_id}).\n\n"
                f"Your ticket has been categorized under {classification.category.value} with "
                f"{classification.priority.value} priority. We did not find a direct automated match "
                "in our Knowledge Base, so an IT Support Engineer is reviewing your request and will "
                "follow up with verified next steps shortly.\n\n"
                "Best regards,\n"
                "IT Support Team"
            )

        excerpts_summary = "\n\n".join(
            f"- From {chunk.filename} (Page {chunk.page_number}):\n  {chunk.content}"
            for chunk in retrieved_chunks[:2]
        )
        return (
            f"Hi {employee_name},\n\n"
            f"Thank you for reaching out regarding \"{subject}\" (Ticket ID: {ticket_id}).\n\n"
            f"Based on our internal IT Knowledge Base ({classification.category.value}), please review "
            "the documented troubleshooting guidance below:\n\n"
            f"{excerpts_summary}\n\n"
            "If the issue persists after following these steps, please reply to this ticket with "
            "any error messages you observe and our team will assist further.\n\n"
            "Best regards,\n"
            "IT Support Team"
        )
