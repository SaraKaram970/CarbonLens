"""KPI card: label, value, unit, data-type badge and boundary (rule: boundary next to every headline number)."""
from __future__ import annotations

import textwrap

import streamlit as st

from app.components.data_badge import badge, boundary_label
from app.components.i18n import isolate_ltr_runs, ltr


def kpi_card(label: str, value: str, unit: str = "", data_type: str = "", boundary: str = "", sub: str = "", tone: str = "") -> None:
    is_arabic = st.session_state.get("lang") == "ar"
    value_html = ltr(value) if is_arabic else value
    unit_html = ltr(unit) if is_arabic and unit else unit
    sub_value = sub if "<bdi " in sub else isolate_ltr_runs(sub) if is_arabic else sub
    sub_html = f'<div class="cl-kpi-sub">{sub_value}</div>' if sub else ""
    html = textwrap.dedent(f"""\
        <div class="cl-card cl-kpi {("cl-" + tone) if tone else ""}">
          <div class="cl-kpi-label">{label}</div>
          <div class="cl-kpi-value">{value_html}<span class="cl-kpi-unit"> {unit_html}</span></div>
          <div class="cl-kpi-meta">{badge(data_type) if data_type else ""} {boundary_label(boundary) if boundary else ""}</div>
          {sub_html}
        </div>
        """)
    st.html(html)
