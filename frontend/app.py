"""Streamlit Frontend for the AI-Based IT Support Ticket Triage & RAG Response System."""

import html
import json
import os
from pathlib import Path
from typing import Any, Dict, List

from dotenv import load_dotenv
import pandas as pd
import streamlit as st

from frontend.api_client import BackendClientError, SupportAPIClient
from frontend.components.styles import (
    category_badge,
    inject_styles,
    priority_badge,
    status_badge,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")

DEFAULT_BACKEND_URL = os.getenv("BACKEND_URL", "http://127.0.0.1:8000")
SAMPLE_TICKETS_PATH = PROJECT_ROOT / "sample_docs" / "sample_tickets.json"

CATEGORIES = [
    "Network Issues",
    "VPN Issues",
    "Hardware Issues",
    "Software Issues",
    "Email Issues",
    "Account and Password Issues",
    "Database Issues",
    "Other Issues",
]
PRIORITIES = ["Low", "Medium", "High", "Critical"]
DEPARTMENTS = [
    "Engineering",
    "Finance",
    "Human Resources",
    "Operations",
    "Sales",
    "Product",
    "Customer Success",
    "General",
]

st.set_page_config(
    page_title="AI IT Support Triage & RAG Desk",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded",
)
inject_styles()


def load_sample_tickets() -> List[Dict[str, str]]:
    if SAMPLE_TICKETS_PATH.exists():
        try:
            return json.loads(SAMPLE_TICKETS_PATH.read_text(encoding="utf-8"))
        except Exception:
            return []
    return []


def render_header() -> None:
    st.markdown(
        """
        <div class="hero-header">
            <h1>🛡️ AI-Based IT Support Ticket Triage &amp; Automated Response System</h1>
            <p>Gemini AI Triage · ChromaDB RAG Knowledge Base · Critical Escalation · Human-in-the-Loop Approval</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_sidebar(client: SupportAPIClient) -> str:
    st.sidebar.title("Navigation")
    page = st.sidebar.radio(
        "Select Workspace",
        [
            "📩 Submit & Track Support",
            "🧑‍💻 Admin Triage & Approval",
            "📚 Knowledge Base (RAG)",
            "📊 Analytics & Sent Outbox",
        ],
    )

    st.sidebar.divider()
    st.sidebar.subheader("System Status")
    try:
        health = client.health()
        st.sidebar.success("FastAPI Backend: Connected")
        if health.get("gemini_configured"):
            st.sidebar.info(f"Gemini AI: Live ({health.get('gemini_model')})")
        else:
            st.sidebar.warning(
                "Gemini AI: Fallback Mode (set GEMINI_API_KEY in .env for live Gemini)"
            )
        st.sidebar.caption(
            f"Embeddings: `{health.get('active_embedding_provider')}`  \n"
            f"KB Docs: `{health.get('kb_documents_count')}` "
            f"({health.get('kb_chunks_count')} chunks)  \n"
            f"Email Mode: `{health.get('email_mode')}`"
        )
    except BackendClientError as exc:
        st.sidebar.error("FastAPI Backend: Offline")
        st.sidebar.caption(str(exc))

    return page


def render_submit_and_track_page(client: SupportAPIClient) -> None:
    col_form, col_track = st.columns([1.15, 1.0], gap="large")

    with col_form:
        st.subheader("New Support Request")

        # Quick sample ticket loader for easy evaluation/testing
        samples = load_sample_tickets()
        if samples:
            sample_names = ["-- Enter Manually --"] + [s["label"] for s in samples]
            chosen = st.selectbox("Load Sample Test Ticket (Optional)", sample_names)
            if chosen != "-- Enter Manually --":
                matched = next((s for s in samples if s["label"] == chosen), None)
                if matched and st.button("Apply Sample Fields", type="secondary"):
                    st.session_state["form_name"] = matched["employee_name"]
                    st.session_state["form_email"] = matched["employee_email"]
                    st.session_state["form_dept"] = matched["employee_department"]
                    st.session_state["form_emp_id"] = matched.get("employee_id", "")
                    st.session_state["form_subject"] = matched["subject"]
                    st.session_state["form_desc"] = matched["description"]
                    st.rerun()

        with st.form("new_ticket_form", clear_on_submit=False):
            c1, c2 = st.columns(2)
            employee_name = c1.text_input(
                "Employee Name *",
                key="form_name",
                placeholder="e.g., Priya Nair",
            )
            employee_email = c2.text_input(
                "Corporate Email *",
                key="form_email",
                placeholder="e.g., priya.nair@company.com",
            )

            c3, c4 = st.columns(2)
            default_dept = st.session_state.get("form_dept", "Engineering")
            dept_idx = DEPARTMENTS.index(default_dept) if default_dept in DEPARTMENTS else 0
            employee_department = c3.selectbox("Department", DEPARTMENTS, index=dept_idx)
            employee_id = c4.text_input(
                "Employee ID (Optional)",
                key="form_emp_id",
                placeholder="e.g., EMP-1042",
            )

            subject = st.text_input(
                "Issue Subject *",
                key="form_subject",
                placeholder="Brief summary of the IT issue",
            )
            description = st.text_area(
                "Issue Description *",
                key="form_desc",
                height=160,
                placeholder="Include error messages, affected systems, impact scope, and when the issue started...",
            )

            submitted = st.form_submit_button(
                "Submit Support Request", type="primary", use_container_width=True
            )

        if submitted:
            payload = {
                "employee_name": employee_name,
                "employee_email": employee_email,
                "employee_department": employee_department,
                "employee_id": employee_id or None,
                "subject": subject,
                "description": description,
            }
            with st.spinner("Triaging ticket with Gemini AI and retrieving Knowledge Base solutions..."):
                try:
                    ticket = client.create_ticket(payload)
                    st.session_state["last_created_ticket"] = ticket
                    st.session_state["track_ticket_id"] = ticket["ticket_id"]
                    st.success(f"Support Request Created! Generated Ticket ID: **{ticket['ticket_id']}**")
                except BackendClientError as exc:
                    st.error(str(exc))

        if "last_created_ticket" in st.session_state:
            created = st.session_state["last_created_ticket"]
            if created["is_critical"]:
                st.markdown(
                    f"""
                    <div class="critical-banner">
                        <strong>🚨 CRITICAL ISSUE DETECTED &amp; ESCALATED</strong><br/>
                        Ticket <code>{html.escape(created['ticket_id'])}</code> has been prioritized as
                        <strong>Critical</strong> and escalated to <strong>{html.escape(created.get('escalated_to') or 'Senior IT Engineering')}</strong>.
                        No unverified automated solution will be sent before senior engineer review.
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            st.info(
                f"**Triage Summary for `{created['ticket_id']}`**\n\n"
                f"- **Category:** {created['category']}\n"
                f"- **Priority:** {created['priority']}\n"
                f"- **Ticket Status:** {created['ticket_status']}\n"
                f"- **Approval Status:** {created['approval_status']} (awaiting IT Admin review before reply email is sent)"
            )

    with col_track:
        st.subheader("Track Ticket Status")
        lookup_mode = st.radio(
            "Search by", ["Ticket ID", "Employee Email"], horizontal=True
        )

        if lookup_mode == "Ticket ID":
            tid_input = st.text_input(
                "Enter Ticket ID",
                value=st.session_state.get("track_ticket_id", ""),
                placeholder="e.g., TKT-20261128-0001",
            )
            if st.button("Check Ticket Status", use_container_width=True):
                if tid_input.strip():
                    try:
                        found = client.get_ticket(tid_input.strip())
                        st.session_state["tracked_tickets"] = [found]
                    except BackendClientError as exc:
                        st.error(str(exc))
                        st.session_state["tracked_tickets"] = []
        else:
            email_input = st.text_input(
                "Enter Employee Email",
                placeholder="e.g., priya.nair@company.com",
            )
            if st.button("Find My Tickets", use_container_width=True):
                if email_input.strip():
                    try:
                        found_list = client.list_tickets(
                            {"employee_email": email_input.strip()}
                        )
                        st.session_state["tracked_tickets"] = found_list
                        if not found_list:
                            st.warning("No tickets found for that email address.")
                    except BackendClientError as exc:
                        st.error(str(exc))

        # Recent tickets quick selector
        try:
            recent = client.list_tickets()[:8]
            if recent:
                options = {
                    f"{t['ticket_id']} — {t['subject'][:40]} ({t['ticket_status']})": t["ticket_id"]
                    for t in recent
                }
                picked = st.selectbox(
                    "Or select a recent ticket", ["-- Select --"] + list(options.keys())
                )
                if picked != "-- Select --" and st.button("Load Selected Ticket"):
                    st.session_state["tracked_tickets"] = [
                        client.get_ticket(options[picked])
                    ]
        except BackendClientError:
            pass

        for t in st.session_state.get("tracked_tickets", []):
            with st.container(border=True):
                badges = (
                    category_badge(t["category"])
                    + priority_badge(t["priority"])
                    + status_badge(t["ticket_status"])
                )
                st.markdown(
                    f"**{html.escape(t['ticket_id'])}** — {html.escape(t['subject'])}<br/>{badges}",
                    unsafe_allow_html=True,
                )
                st.caption(
                    f"Submitted: {t['created_at']} | Approval: {t['approval_status']}"
                )
                if t["is_escalated"]:
                    st.error(
                        f"Escalated to: {t.get('escalated_to')} — {t.get('escalation_reason') or 'Critical Severity'}"
                    )

                if t["approval_status"] == "Approved" and t.get("final_response"):
                    st.success("Approved IT Support Reply Sent:")
                    st.markdown(t["final_response"])
                elif t["approval_status"] == "Rejected":
                    st.warning(
                        f"Status Update: Under specialist review ({t.get('review_notes') or 'Escalated/Reassigned'})."
                    )
                else:
                    st.info(
                        "Your ticket is queued for IT Support Administrator review. "
                        "A verified reply will be emailed once approved."
                    )

                if t.get("events"):
                    with st.expander("View Status Timeline"):
                        for ev in t["events"]:
                            st.caption(
                                f"`{ev['created_at']}` · **{ev['event_type']}** ({ev['actor']}): {ev['details']}"
                            )


def render_admin_dashboard_page(client: SupportAPIClient) -> None:
    st.subheader("IT Support Admin Triage & Human Approval Dashboard")

    try:
        analytics = client.get_analytics()
        tickets = client.list_tickets()
    except BackendClientError as exc:
        st.error(str(exc))
        return

    # KPI Row
    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("Total Tickets", analytics["total_tickets"])
    m2.metric("Pending Approval", analytics["pending_approval"])
    m3.metric("🚨 Critical / Escalated", analytics["critical_tickets"])
    m4.metric("Resolved & Sent", analytics["resolved_tickets"])
    m5.metric("KB Chunks Indexed", analytics["kb_chunks_count"])

    # Critical Escalation Alert Section
    active_critical = [
        t for t in tickets if t["is_critical"] and t["approval_status"] == "Pending"
    ]
    if active_critical:
        crit_lines = "".join(
            f"<li><strong>{html.escape(t['ticket_id'])}</strong>: {html.escape(t['subject'])} "
            f"(<em>{html.escape(t.get('escalated_to') or 'Senior IT')}</em>)</li>"
            for t in active_critical
        )
        st.markdown(
            f"""
            <div class="critical-banner">
                <strong>🚨 CRITICAL TICKET ESCALATIONS REQUIRING SENIOR ATTENTION ({len(active_critical)})</strong>
                <ul style="margin: 0.4rem 0 0 1.2rem;">{crit_lines}</ul>
            </div>
            """,
            unsafe_allow_html=True,
        )

    # Filters
    with st.expander("Filter Ticket Queue", expanded=True):
        f1, f2, f3, f4, f5 = st.columns([1, 1, 1, 1, 1.3])
        cat_filter = f1.selectbox("Category", ["All"] + CATEGORIES)
        prio_filter = f2.selectbox("Priority", ["All"] + PRIORITIES)
        app_filter = f3.selectbox("Approval Status", ["All", "Pending", "Approved", "Rejected"])
        crit_only = f4.checkbox("Critical Only", value=False)
        search_txt = f5.text_input("Search ID / Subject / User", placeholder="Search...")

    try:
        filtered = client.list_tickets(
            {
                "category": cat_filter,
                "priority": prio_filter,
                "approval_status": app_filter,
                "critical_only": crit_only,
                "search": search_txt,
            }
        )
    except BackendClientError as exc:
        st.error(str(exc))
        return

    if not filtered:
        st.info("No tickets match the selected filters.")
        return

    left_col, right_col = st.columns([1.0, 1.45], gap="large")

    with left_col:
        st.markdown(f"**Ticket Queue ({len(filtered)})**")
        selected_id = st.session_state.get("admin_selected_ticket_id")
        valid_ids = {t["ticket_id"] for t in filtered}
        if selected_id not in valid_ids:
            selected_id = filtered[0]["ticket_id"]
            st.session_state["admin_selected_ticket_id"] = selected_id

        for t in filtered:
            card_cls = "ticket-card ticket-card-critical" if t["is_critical"] else "ticket-card"
            is_sel = t["ticket_id"] == selected_id
            border_style = "border: 2px solid #2563eb;" if is_sel else ""
            st.markdown(
                f"""
                <div class="{card_cls}" style="{border_style}">
                    <div style="display:flex; justify-content:space-between; align-items:center;">
                        <strong>{html.escape(t['ticket_id'])}</strong>
                        <span style="font-size:0.78rem; color:#64748b;">{html.escape(t['created_at'])}</span>
                    </div>
                    <div style="margin:0.35rem 0; font-weight:600; color:#0f172a;">
                        {html.escape(t['subject'])}
                    </div>
                    <div style="font-size:0.82rem; color:#475569; margin-bottom:0.45rem;">
                        {html.escape(t['employee_name'])} ({html.escape(t['employee_department'])})
                    </div>
                    <div>
                        {priority_badge(t['priority'])}
                        {category_badge(t['category'])}
                        {status_badge(t['ticket_status'])}
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            if st.button(
                f"Review {t['ticket_id']}" if not is_sel else f"✓ Selected: {t['ticket_id']}",
                key=f"select_{t['ticket_id']}",
                use_container_width=True,
                type="primary" if is_sel else "secondary",
            ):
                st.session_state["admin_selected_ticket_id"] = t["ticket_id"]
                st.rerun()

    with right_col:
        try:
            detail = client.get_ticket(st.session_state["admin_selected_ticket_id"])
        except BackendClientError as exc:
            st.error(str(exc))
            return

        st.markdown(f"### Ticket Review: `{detail['ticket_id']}`")
        st.markdown(
            priority_badge(detail["priority"])
            + category_badge(detail["category"])
            + status_badge(detail["ticket_status"])
            + status_badge(f"Approval: {detail['approval_status']}"),
            unsafe_allow_html=True,
        )

        if detail["is_critical"]:
            st.error(
                f"🚨 **CRITICAL ESCALATION** -> Assigned to **{detail.get('escalated_to')}**  \n"
                f"Reason: {detail.get('escalation_reason') or 'Critical severity issue.'}  \n"
                "Policy: Do NOT send unverified technical solutions before Senior Engineer review."
            )

        with st.container(border=True):
            st.markdown(f"**Subject:** {detail['subject']}")
            st.markdown(
                f"**Employee:** {detail['employee_name']} (`{detail['employee_email']}`) · "
                f"Dept: {detail['employee_department']}"
                + (f" · ID: `{detail['employee_id']}`" if detail.get("employee_id") else "")
            )
            st.markdown("**Issue Description:**")
            st.write(detail["description"])
            st.caption(
                f"AI Triage Reasoning ({detail.get('ai_model_used')}): "
                f"{detail.get('ai_reasoning') or 'N/A'}"
            )

        # Retrieved RAG Context
        sources = detail.get("retrieved_sources") or []
        with st.expander(
            f"📚 Retrieved Knowledge Base Context ({len(sources)} chunks)",
            expanded=bool(sources),
        ):
            if not sources:
                st.warning(
                    "No Knowledge Base excerpts exceeded the similarity threshold. "
                    "Verify the Knowledge Base or handle manually."
                )
            else:
                for idx, chunk in enumerate(sources, start=1):
                    st.markdown(
                        f"""
                        <div class="kb-chunk-box">
                            <strong>Source {idx}:</strong> {html.escape(chunk['filename'])}
                            (Page {chunk['page_number']} · Relevance: <code>{chunk['relevance_score']:.2f}</code>)
                            <div style="margin-top:0.35rem; white-space:pre-wrap;">{html.escape(chunk['content'])}</div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )

        # Human Approval Interface
        st.markdown("#### Human-in-the-Loop Response Approval")
        is_already_approved = detail["approval_status"] == "Approved"

        initial_text = detail.get("final_response") or detail["ai_draft_response"]
        edited_reply = st.text_area(
            "AI-Generated Email Draft (Editable before sending)",
            value=initial_text,
            height=240,
            key=f"reply_editor_{detail['ticket_id']}_{detail['updated_at']}",
            disabled=is_already_approved,
        )

        if is_already_approved:
            st.success(
                f"Approved and sent by **{detail.get('reviewed_by')}** at `{detail.get('reviewed_at')}`."
            )
            if detail.get("review_notes"):
                st.caption(f"Reviewer Notes: {detail['review_notes']}")
        else:
            r1, r2 = st.columns(2)
            reviewer_name = r1.text_input(
                "Reviewer Name",
                value="Senior IT Engineer" if detail["is_critical"] else "IT Support Admin",
                key=f"reviewer_{detail['ticket_id']}",
            )
            review_notes = r2.text_input(
                "Approval / Rejection Notes",
                placeholder="Optional note for approval, required for rejection...",
                key=f"notes_{detail['ticket_id']}",
            )

            # Regenerate option
            with st.expander("🔄 Regenerate AI Draft with Guidance"):
                guidance = st.text_input(
                    "Additional instruction for Gemini",
                    placeholder="e.g., Keep it brief and emphasize contacting the network desk.",
                    key=f"guidance_{detail['ticket_id']}",
                )
                if st.button("Regenerate AI Draft", key=f"regen_{detail['ticket_id']}"):
                    with st.spinner("Retrieving KB context and regenerating draft..."):
                        try:
                            client.regenerate_draft(detail["ticket_id"], guidance)
                            st.success("Draft regenerated.")
                            st.rerun()
                        except BackendClientError as exc:
                            st.error(str(exc))

            b1, b2, b3 = st.columns([1.2, 1.0, 1.0])
            if b1.button(
                "✅ Approve & Send Reply",
                type="primary",
                use_container_width=True,
                key=f"approve_{detail['ticket_id']}",
            ):
                try:
                    client.approve_ticket(
                        ticket_id=detail["ticket_id"],
                        edited_response=edited_reply,
                        reviewed_by=reviewer_name,
                        review_notes=review_notes,
                    )
                    st.success("Reply approved and dispatched to employee!")
                    st.rerun()
                except BackendClientError as exc:
                    st.error(str(exc))

            escalate_on_reject = b3.checkbox(
                "Escalate on Reject",
                value=detail["is_critical"],
                key=f"esc_chk_{detail['ticket_id']}",
            )
            if b2.button(
                "❌ Reject Draft",
                use_container_width=True,
                key=f"reject_{detail['ticket_id']}",
            ):
                if not review_notes.strip():
                    st.warning("Please enter a rejection reason in 'Approval / Rejection Notes'.")
                else:
                    try:
                        client.reject_ticket(
                            ticket_id=detail["ticket_id"],
                            reviewed_by=reviewer_name,
                            review_notes=review_notes,
                            escalate_to_senior=escalate_on_reject,
                        )
                        st.warning("Draft rejected. No email was sent to the employee.")
                        st.rerun()
                    except BackendClientError as exc:
                        st.error(str(exc))

        if detail.get("events"):
            with st.expander("Audit Trail Events"):
                for ev in detail["events"]:
                    st.caption(
                        f"`{ev['created_at']}` | **{ev['event_type']}** | "
                        f"Actor: {ev['actor']} | {ev['details']}"
                    )


def render_knowledge_base_page(client: SupportAPIClient) -> None:
    st.subheader("Knowledge Base Management (RAG + ChromaDB)")
    st.caption(
        "Upload IT troubleshooting PDF documents. Texts are extracted, chunked with overlap, "
        "embedded into vectors, and stored in ChromaDB for semantic retrieval."
    )

    c_up, c_actions = st.columns([1.4, 1.0], gap="large")
    with c_up:
        uploaded_files = st.file_uploader(
            "Upload Troubleshooting PDFs",
            type=["pdf"],
            accept_multiple_files=True,
        )
        if uploaded_files and st.button("Index Uploaded PDFs into ChromaDB", type="primary"):
            for uf in uploaded_files:
                with st.spinner(f"Extracting, chunking & embedding {uf.name}..."):
                    try:
                        res = client.upload_kb_pdf(uf.name, uf.getvalue())
                        st.success(
                            f"Indexed **{res['filename']}**: {res['page_count']} pages, "
                            f"{res['chunk_count']} chunks (`{res['embedding_provider']}` embeddings)."
                        )
                    except BackendClientError as exc:
                        st.error(f"Failed for {uf.name}: {exc}")

    with c_actions:
        st.markdown("**Quick Knowledge Base Actions**")
        if st.button("📥 Load Sample Troubleshooting PDFs", use_container_width=True):
            with st.spinner("Indexing bundled sample PDFs into ChromaDB..."):
                try:
                    docs = client.seed_sample_pdfs()
                    st.success(f"Indexed {len(docs)} sample PDF document(s)!")
                    st.rerun()
                except BackendClientError as exc:
                    st.error(str(exc))

        if st.button("🔄 Re-index All PDFs with Active Embedder", use_container_width=True):
            with st.spinner("Re-embedding all documents..."):
                try:
                    docs = client.reindex_kb()
                    st.success(f"Re-indexed {len(docs)} document(s).")
                    st.rerun()
                except BackendClientError as exc:
                    st.error(str(exc))

    st.divider()
    st.markdown("### Indexed PDF Documents")
    try:
        docs = client.list_kb_documents()
    except BackendClientError as exc:
        st.error(str(exc))
        return

    if not docs:
        st.info(
            "No documents indexed yet. Upload a PDF above or click **Load Sample Troubleshooting PDFs**."
        )
    else:
        for d in docs:
            with st.container(border=True):
                col1, col2 = st.columns([4, 1])
                col1.markdown(
                    f"**📄 {d['filename']}** (`{d['doc_id']}`)  \n"
                    f"Pages: `{d['page_count']}` · Chunks: `{d['chunk_count']}` · "
                    f"Embedder: `{d['embedding_provider']}` · Uploaded: `{d['uploaded_at']}`"
                )
                if col2.button("🗑️ Delete", key=f"del_{d['doc_id']}", use_container_width=True):
                    try:
                        client.delete_kb_document(d["doc_id"])
                        st.success(f"Deleted {d['filename']}.")
                        st.rerun()
                    except BackendClientError as exc:
                        st.error(str(exc))

    st.divider()
    st.markdown("### Semantic Similarity Search Tester")
    q_col1, q_col2 = st.columns([4, 1])
    search_query = q_col1.text_input(
        "Test RAG Retrieval Query",
        placeholder="e.g., VPN Error 619 MFA timeout on Windows",
    )
    top_k = q_col2.number_input("Top K", min_value=1, max_value=10, value=3)
    if st.button("Search ChromaDB") and search_query.strip():
        try:
            res = client.search_kb(search_query.strip(), int(top_k))
            results = res.get("results", [])
            if not results:
                st.warning("No matching chunks found in ChromaDB.")
            for idx, r in enumerate(results, start=1):
                st.markdown(
                    f"""
                    <div class="kb-chunk-box">
                        <strong>Match {idx}:</strong> {html.escape(r['filename'])}
                        (Page {r['page_number']} · Similarity Score: <code>{r['relevance_score']:.4f}</code>)
                        <div style="margin-top:0.35rem; white-space:pre-wrap;">{html.escape(r['content'])}</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
        except BackendClientError as exc:
            st.error(str(exc))


def render_analytics_and_outbox_page(client: SupportAPIClient) -> None:
    st.subheader("System Analytics & Approved Email Outbox")

    try:
        analytics = client.get_analytics()
        emails = client.list_emails()
    except BackendClientError as exc:
        st.error(str(exc))
        return

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total Tickets", analytics["total_tickets"])
    c2.metric("Critical Incidents", analytics["critical_tickets"])
    c3.metric("Resolved Tickets", analytics["resolved_tickets"])
    c4.metric("Emails Logged / Sent", analytics["emails_sent_count"])

    ch1, ch2, ch3 = st.columns(3)
    with ch1:
        st.markdown("**By Category**")
        if analytics["by_category"]:
            df_cat = pd.DataFrame(
                list(analytics["by_category"].items()), columns=["Category", "Count"]
            ).set_index("Category")
            st.bar_chart(df_cat)
        else:
            st.caption("No ticket data yet.")

    with ch2:
        st.markdown("**By Priority**")
        if analytics["by_priority"]:
            df_prio = pd.DataFrame(
                list(analytics["by_priority"].items()), columns=["Priority", "Count"]
            ).set_index("Priority")
            st.bar_chart(df_prio)
        else:
            st.caption("No ticket data yet.")

    with ch3:
        st.markdown("**By Ticket Status**")
        if analytics["by_status"]:
            df_stat = pd.DataFrame(
                list(analytics["by_status"].items()), columns=["Status", "Count"]
            ).set_index("Status")
            st.bar_chart(df_stat)
        else:
            st.caption("No ticket data yet.")

    st.divider()
    st.markdown("### Email Outbox & Escalation Dispatch Log")
    if not emails:
        st.info("No emails have been sent yet. Replies appear here only after Admin approval (or critical escalation).")
    else:
        for em in emails:
            with st.expander(
                f"✉️ {em['subject']} → {em['recipient_email']} ({em['status']} · {em['sent_at']})"
            ):
                st.caption(
                    f"Ticket: `{em['ticket_id']}` | Mode: `{em['delivery_mode']}` | Status: `{em['status']}`"
                )
                st.text(em["body"])


def main() -> None:
    render_header()
    client = SupportAPIClient(DEFAULT_BACKEND_URL)
    page = render_sidebar(client)

    if page == "📩 Submit & Track Support":
        render_submit_and_track_page(client)
    elif page == "🧑‍💻 Admin Triage & Approval":
        render_admin_dashboard_page(client)
    elif page == "📚 Knowledge Base (RAG)":
        render_knowledge_base_page(client)
    elif page == "📊 Analytics & Sent Outbox":
        render_analytics_and_outbox_page(client)


if __name__ == "__main__":
    main()
