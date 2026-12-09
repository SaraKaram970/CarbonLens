"""Data-type and status badges (HTML), styles in app/assets/style.css."""
from __future__ import annotations

from html import escape

import streamlit as st

from app.components.i18n import ltr, t
from carbonlens.normalize.boundary import BOUNDARY_LABELS


def badge(data_type: str) -> str:
    dt = data_type or "Calculated"
    if dt.casefold() == "simulated":
        return ""
    key = {
        "actual": "badge.actual",
        "literature": "badge.literature",
        "calculated": "badge.calculated",
        "estimated": "badge.estimated",
        "user input": "badge.user_input",
    }.get(dt.casefold())
    return f'<span class="cl-badge cl-{dt.lower()}">{t(key) if key else dt}</span>'


def status_badge(status: str) -> str:
    s = (status or "").replace(" ", "_")
    key = {
        "complete": "status.complete",
        "verified": "status.verified",
        "partial": "status.partial",
        "review": "status.review",
        "missing": "status.missing",
        "to_verify": "status.to_verify",
    }.get(s.lower())
    return f'<span class="cl-status cl-st-{s.lower()}">{t(key) if key else status}</span>'


def boundary_label(boundary: str) -> str:
    label = BOUNDARY_LABELS.get(boundary, boundary)
    if st.session_state.get("lang") == "ar":
        label = ltr(label)
    return f'<span class="cl-boundary">⟂ {label}</span>'


def unverified(label: str = "From project brief — unverified") -> str:
    title = escape(label, quote=True)
    return (
        f'<span class="cl-unverified" title="{title}">'
        '<svg viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="8" r="6.25" fill="none" '
        'stroke="currentColor" stroke-width="1.5"/><path d="M8 7v4M8 4.8h.01" stroke="currentColor" '
        'stroke-width="1.5" stroke-linecap="round"/></svg></span>'
    )
