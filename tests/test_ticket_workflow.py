"""Integration tests for FastAPI routes, Pydantic validation, critical escalation, and human approval."""

from pathlib import Path

from fastapi.testclient import TestClient

from backend.app.config import Settings
from backend.app.main import create_app


def _make_test_client(tmp_path: Path) -> TestClient:
    settings = Settings(
        gemini_api_key="",
        embedding_provider="local",
        sqlite_db_path=str(tmp_path / "test_tickets.db"),
        chroma_db_path=str(tmp_path / "chroma"),
        upload_dir=str(tmp_path / "uploads"),
        email_mode="simulated",
    )
    app = create_app(custom_settings=settings)
    return TestClient(app)


def test_health_and_validation(tmp_path: Path):
    client = _make_test_client(tmp_path)
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["sqlite_ok"] is True

    # Invalid email and too-short description rejected by Pydantic (422)
    bad_resp = client.post(
        "/api/tickets",
        json={
            "employee_name": "Al",
            "employee_email": "not-an-email",
            "subject": "Hi",
            "description": "short",
        },
    )
    assert bad_resp.status_code == 422


def test_ticket_lifecycle_approval_and_no_unapproved_send(tmp_path: Path):
    client = _make_test_client(tmp_path)

    # 1. Seed sample PDFs into KB
    seed = client.post("/api/kb/seed-samples")
    assert seed.status_code == 200
    assert len(seed.json()) == 3

    # 2. Submit VPN ticket
    create_resp = client.post(
        "/api/tickets",
        json={
            "employee_name": "Priya Nair",
            "employee_email": "priya.nair@company.com",
            "employee_department": "Engineering",
            "subject": "GlobalProtect VPN Error 619",
            "description": "My GlobalProtect VPN fails with Error 619 and MFA timeout on home Wi-Fi.",
        },
    )
    assert create_resp.status_code == 201
    ticket = create_resp.json()
    tid = ticket["ticket_id"]
    assert tid.startswith("TKT-")
    assert ticket["category"] == "VPN Issues"
    assert ticket["approval_status"] == "Pending"
    assert ticket["ticket_status"] == "Pending Approval"
    assert ticket["is_critical"] is False
    assert len(ticket["retrieved_sources"]) >= 1

    # Verify NO email sent before human approval
    emails_before = client.get(f"/api/emails?ticket_id={tid}").json()
    assert len(emails_before) == 0

    # 3. Admin edits & approves
    edited = ticket["ai_draft_response"] + "\n\nNote: Verified by IT Admin."
    approve_resp = client.post(
        f"/api/tickets/{tid}/approve",
        json={
            "edited_response": edited,
            "reviewed_by": "Alex Rivera",
            "review_notes": "Confirmed steps match SOP-NET-2026.",
        },
    )
    assert approve_resp.status_code == 200
    approved = approve_resp.json()
    assert approved["approval_status"] == "Approved"
    assert approved["ticket_status"] == "Resolved"
    assert approved["final_response"] == edited

    # Verify email dispatched ONLY after approval
    emails_after = client.get(f"/api/emails?ticket_id={tid}").json()
    assert len(emails_after) == 1
    assert emails_after[0]["recipient_email"] == "priya.nair@company.com"

    # Re-approving returns 409 Conflict
    dup = client.post(
        f"/api/tickets/{tid}/approve",
        json={"edited_response": edited, "reviewed_by": "Alex Rivera"},
    )
    assert dup.status_code == 409


def test_critical_ticket_escalation_and_rejection(tmp_path: Path):
    client = _make_test_client(tmp_path)

    resp = client.post(
        "/api/tickets",
        json={
            "employee_name": "Arjun Mehta",
            "employee_email": "arjun.mehta@company.com",
            "employee_department": "Engineering",
            "subject": "Production billing PostgreSQL database down",
            "description": "Production database is down and all checkout services are failing for all users.",
        },
    )
    assert resp.status_code == 201
    ticket = resp.json()
    assert ticket["category"] == "Database Issues"
    assert ticket["priority"] == "Critical"
    assert ticket["is_critical"] is True
    assert ticket["is_escalated"] is True
    assert "DBA" in (ticket["escalated_to"] or "")
    assert ticket["ticket_status"] == "Escalated"
    assert ticket["approval_status"] == "Pending"

    # Reject draft -> employee must NOT receive reply; ticket stays escalated
    rej = client.post(
        f"/api/tickets/{ticket['ticket_id']}/reject",
        json={
            "reviewed_by": "Senior DBA",
            "review_notes": "Handling live via war-room bridge.",
            "escalate_to_senior": True,
        },
    )
    assert rej.status_code == 200
    rejected = rej.json()
    assert rejected["approval_status"] == "Rejected"
    assert rejected["ticket_status"] == "Escalated"

    # Confirm employee did NOT receive a reply email (only internal escalation alert was logged)
    emails = client.get(f"/api/emails?ticket_id={ticket['ticket_id']}").json()
    assert all(e["recipient_email"] != "arjun.mehta@company.com" for e in emails)


def test_out_of_kb_ticket_does_not_hallucinate_and_analytics(tmp_path: Path):
    client = _make_test_client(tmp_path)

    resp = client.post(
        "/api/tickets",
        json={
            "employee_name": "Liam O'Connor",
            "employee_email": "liam.oconnor@company.com",
            "employee_department": "Operations",
            "subject": "Legacy CAD Plotter Dongle Error X99-PLOT",
            "description": "Custom CAD plotter dongle on Ubuntu fails with vendor code X99-PLOT.",
        },
    )
    assert resp.status_code == 201
    ticket = resp.json()
    assert ticket["is_critical"] is False
    assert ticket["retrieved_sources"] == []
    assert "did not find a direct automated match" in ticket["ai_draft_response"].lower()

    analytics = client.get("/api/analytics").json()
    assert analytics["total_tickets"] == 1
    assert analytics["pending_approval"] == 1


def test_web_portal_and_sample_tickets_served(tmp_path: Path):
    client = _make_test_client(tmp_path)

    for route, expected_text in [
        ("/", "Employee IT Helpdesk Portal"),
        ("/employee", "Raise a New Support Ticket"),
        ("/admin", "IT Technician &amp; Admin Review Console"),
        ("/testbench", "QA Scenario Test Bench"),
    ]:
        resp = client.get(route)
        assert resp.status_code == 200
        assert expected_text in resp.text

    for asset in ("shared.js", "employee.js", "admin.js", "testbench.js"):
        asset_resp = client.get(f"/static/{asset}")
        assert asset_resp.status_code == 200

    samples = client.get("/api/sample-tickets")
    assert samples.status_code == 200
    assert len(samples.json()) >= 6


def test_websocket_realtime_events(tmp_path: Path):
    client = _make_test_client(tmp_path)

    with client.websocket_connect("/ws/events") as ws:
        hello = ws.receive_json()
        assert hello["event"] == "connected"

        ws.send_text("ping")
        pong = ws.receive_json()
        assert pong["event"] == "pong"

        created_resp = client.post(
            "/api/tickets",
            json={
                "employee_name": "Priya Nair",
                "employee_email": "priya@company.com",
                "employee_department": "Engineering",
                "subject": "VPN Error 619 realtime check",
                "description": "Testing real-time WebSocket notification on ticket creation.",
            },
        )
        assert created_resp.status_code == 201
        tid = created_resp.json()["ticket_id"]

        created_evt = ws.receive_json()
        assert created_evt["event"] == "ticket_created"
        assert created_evt["data"]["ticket_id"] == tid

        approve_resp = client.post(
            f"/api/tickets/{tid}/approve",
            json={
                "edited_response": "Please enable SSL Fallback TCP 443 and retry VPN.",
                "reviewed_by": "IT Support Tech",
            },
        )
        assert approve_resp.status_code == 200

        approved_evt = ws.receive_json()
        assert approved_evt["event"] == "ticket_approved"
        assert approved_evt["data"]["ticket_id"] == tid
        assert approved_evt["data"]["ticket_status"] == "Resolved"
