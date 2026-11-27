"""Unit tests for GeminiService structured classification and strict RAG grounding prompts."""

from types import SimpleNamespace

from backend.app.config import Settings
from backend.app.models import ClassificationResult, IssueCategory, RetrievedChunk, TicketPriority
from backend.app.services.gemini_service import GeminiService


def test_gemini_classification_and_grounded_draft_with_mock_client(monkeypatch):
    settings = Settings(gemini_api_key="fake-test-key", gemini_model="gemini-2.5-flash")
    svc = GeminiService(settings)

    captured_prompts = []

    class FakeModels:
        def generate_content(self, model, contents, config):
            captured_prompts.append((model, contents, config))
            if getattr(config, "response_mime_type", None) == "application/json":
                parsed = ClassificationResult(
                    category=IssueCategory.VPN,
                    priority=TicketPriority.HIGH,
                    is_critical=False,
                    critical_reason="",
                    reasoning="User reports VPN Error 619.",
                    confidence=0.95,
                )
                return SimpleNamespace(parsed=parsed, text=parsed.model_dump_json())
            return SimpleNamespace(
                text="Hi Priya,\n\nPlease enable SSL Fallback (TCP 443) per our guide.\n\nBest regards,\nIT Support Team"
            )

    fake_client = SimpleNamespace(models=FakeModels())
    monkeypatch.setattr(svc, "_get_client", lambda: fake_client)

    cls_res, model_used = svc.classify_ticket(
        "VPN Error 619", "Cannot connect to GlobalProtect VPN from home."
    )
    assert model_used == "gemini-2.5-flash"
    assert cls_res.category == IssueCategory.VPN
    assert cls_res.priority == TicketPriority.HIGH
    assert cls_res.is_critical is False

    chunks = [
        RetrievedChunk(
            chunk_id="c1",
            doc_id="d1",
            filename="Network_and_VPN_Troubleshooting_Guide.pdf",
            page_number=1,
            content="Enable SSL Fallback (TCP 443) in VPN client preferences.",
            relevance_score=0.91,
        )
    ]
    draft, draft_model = svc.draft_response(
        ticket_id="TKT-20261128-0001",
        employee_name="Priya",
        subject="VPN Error 619",
        description="Cannot connect to GlobalProtect VPN from home.",
        classification=cls_res,
        retrieved_chunks=chunks,
    )
    assert draft_model == "gemini-2.5-flash"
    assert "SSL Fallback (TCP 443)" in draft
    assert "Network_and_VPN_Troubleshooting_Guide.pdf" in captured_prompts[1][1]


def test_critical_normalization_forces_critical_priority():
    res = GeminiService._normalize_classification(
        ClassificationResult(
            category=IssueCategory.DATABASE,
            priority=TicketPriority.HIGH,
            is_critical=True,
            critical_reason="Production DB down",
            reasoning="Severe outage",
        )
    )
    assert res.priority == TicketPriority.CRITICAL
    assert res.is_critical is True


def test_fallback_classifier_account_lockout_and_floor_outage():
    svc = GeminiService(Settings(gemini_api_key=""))

    acc_res, _ = svc.classify_ticket(
        "Account keeps locking out after password reset",
        "My Active Directory account locks out even though I have corporate email on iPhone.",
    )
    assert acc_res.category == IssueCategory.ACCOUNT_PASSWORD

    net_res, _ = svc.classify_ticket(
        "Entire 4th floor network and Corp-Secure Wi-Fi completely offline",
        "All 60+ employees on the 4th floor lost Ethernet and Wi-Fi simultaneously.",
    )
    assert net_res.category == IssueCategory.NETWORK
    assert net_res.priority == TicketPriority.CRITICAL
    assert net_res.is_critical is True
