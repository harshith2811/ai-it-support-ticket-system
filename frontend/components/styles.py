"""Styling helpers and HTML badge components for the Streamlit dashboard."""

import html
import streamlit as st


CUSTOM_CSS = """
<style>
    .block-container {
        padding-top: 1.5rem;
        padding-bottom: 2rem;
        max-width: 1280px;
    }
    .hero-header {
        background: linear-gradient(135deg, #0f172a 0%, #1e3a8a 100%);
        color: #ffffff;
        padding: 1.25rem 1.5rem;
        border-radius: 12px;
        margin-bottom: 1.25rem;
        box-shadow: 0 4px 14px rgba(15, 23, 42, 0.15);
    }
    .hero-header h1 {
        margin: 0;
        font-size: 1.6rem;
        font-weight: 700;
        letter-spacing: -0.02em;
    }
    .hero-header p {
        margin: 0.35rem 0 0 0;
        color: #cbd5e1;
        font-size: 0.95rem;
    }
    .critical-banner {
        background: #fef2f2;
        border: 1.5px solid #dc2626;
        border-left: 6px solid #dc2626;
        color: #7f1d1d;
        padding: 0.9rem 1.1rem;
        border-radius: 8px;
        margin-bottom: 1rem;
    }
    .ticket-card {
        background: #ffffff;
        border: 1px solid #e2e8f0;
        border-radius: 10px;
        padding: 1rem 1.15rem;
        margin-bottom: 0.75rem;
        box-shadow: 0 1px 3px rgba(15, 23, 42, 0.05);
    }
    .ticket-card-critical {
        border: 1.5px solid #ef4444;
        border-left: 6px solid #dc2626;
        background: #fffafa;
    }
    .badge {
        display: inline-block;
        padding: 0.2rem 0.55rem;
        border-radius: 9999px;
        font-size: 0.76rem;
        font-weight: 600;
        margin-right: 0.35rem;
    }
    .badge-critical { background: #fee2e2; color: #b91c1c; border: 1px solid #fca5a5; }
    .badge-high { background: #ffedd5; color: #c2410c; border: 1px solid #fdba74; }
    .badge-medium { background: #fef9c3; color: #a16207; border: 1px solid #fde047; }
    .badge-low { background: #dcfce7; color: #15803d; border: 1px solid #86efac; }
    .badge-category { background: #e0e7ff; color: #3730a3; border: 1px solid #c7d2fe; }
    .badge-status-resolved { background: #dcfce7; color: #166534; }
    .badge-status-escalated { background: #fee2e2; color: #991b1b; }
    .badge-status-pending { background: #dbeafe; color: #1e40af; }
    .badge-status-rejected { background: #f1f5f9; color: #475569; }
    .kb-chunk-box {
        background: #f8fafc;
        border: 1px solid #cbd5e1;
        border-left: 4px solid #2563eb;
        border-radius: 6px;
        padding: 0.75rem 0.9rem;
        margin-bottom: 0.6rem;
        font-size: 0.88rem;
    }
</style>
"""


def inject_styles() -> None:
    st.markdown(CUSTOM_CSS, unsafe_allow_html=True)


def priority_badge(priority: str) -> str:
    cls_map = {
        "Critical": "badge-critical",
        "High": "badge-high",
        "Medium": "badge-medium",
        "Low": "badge-low",
    }
    cls = cls_map.get(priority, "badge-medium")
    icon = "🚨 " if priority == "Critical" else ""
    return f'<span class="badge {cls}">{icon}{html.escape(priority)}</span>'


def status_badge(status_val: str) -> str:
    cls_map = {
        "Resolved": "badge-status-resolved",
        "Approved": "badge-status-resolved",
        "Escalated": "badge-status-escalated",
        "Rejected": "badge-status-rejected",
        "Pending Approval": "badge-status-pending",
        "Pending": "badge-status-pending",
    }
    cls = cls_map.get(status_val, "badge-status-pending")
    return f'<span class="badge {cls}">{html.escape(status_val)}</span>'


def category_badge(category: str) -> str:
    return f'<span class="badge badge-category">{html.escape(category)}</span>'
