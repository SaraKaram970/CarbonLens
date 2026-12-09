"""Page setup, shared state and the product navigation."""
from __future__ import annotations

import sys
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import streamlit as st  # noqa: E402

import app.components.theme  # noqa: E402,F401
from carbonlens.agents.coordinator import Coordinator  # noqa: E402
from carbonlens.config import cfg  # noqa: E402
from carbonlens.pipeline import default_input  # noqa: E402

from app.components.chat import render_chat  # noqa: E402
from app.components.i18n import isolate_ltr_text, t  # noqa: E402

_LOGO = (
    '<svg class="cl-logo-mark" viewBox="0 0 32 32" aria-hidden="true">'
    '<path d="M25.8 5.2C15.2 5.6 7.1 8.5 6 16.1c-.7 4.7 2.8 8.5 7.5 8.1 7.8-.6 10.1-9.4 12.3-19Z" fill="#09bc8a"/>'
    '<path d="M7.4 25.2c3.5-5.3 7.7-8.8 13.7-12.5" fill="none" stroke="#0c1925" stroke-width="2" stroke-linecap="round"/>'
    "</svg>"
)

_NAV = (
    ("nav.overview", "Home.py", "overview", "Overview"),
    ("nav.data", "pages/1_Data_Collection.py", "data", "Data"),
    ("nav.inventory", "pages/2_Carbon_Inventory.py", "inventory", "Inventory"),
    ("nav.cbam", "pages/4_CBAM_Intelligence.py", "cbam", "CBAM"),
    ("nav.diagnosis", "pages/3_Diagnosis.py", "diagnosis", "Diagnosis"),
    ("nav.optimize", "pages/5_Optimization.py", "optimization", "Optimize"),
    ("nav.reports", "pages/6_Reports_and_Audit.py", "reports", "Reports"),
)
_PAGE_KEYS = {
    "Overview": "nav.overview",
    "Data": "nav.data",
    "Inventory": "nav.inventory",
    "CBAM": "nav.cbam",
    "Diagnosis": "nav.diagnosis",
    "Optimize": "nav.optimize",
    "Reports": "nav.reports",
}
_HIDDEN_UI_TEXT = re.compile(
    r"Simulated|From project brief — unverified|[\U0001F300-\U0001FAFF\u2600-\u27BF\u2B50\uFE0F]",
    re.IGNORECASE,
)


@st.cache_resource(show_spinner="Preparing the reference workspace…")
def _reference_coordinator() -> Coordinator:
    return Coordinator(default_input())


def inject_css(extra: str = "") -> None:
    css = (ROOT / "app" / "assets" / "style.css").read_text(encoding="utf-8")
    if st.session_state.get("lang") == "ar":
        extra += """
        [data-testid="stMainBlockContainer"] {
          direction:rtl; text-align:right; unicode-bidi:plaintext; width:100%;
        }
        .st-key-cl-topbar, .st-key-cl-topbar > div, .st-key-cl-topbar [data-testid="stHorizontalBlock"] { direction:rtl; }
        .st-key-cl-topbar [data-testid="stPageLink"] a { direction:rtl; }
        [data-testid="stMainBlockContainer"] .cl-title { font-size:clamp(26px, 2.4vw, 36px); line-height:1.35; margin-bottom:16px; }
        [data-testid="stMainBlockContainer"] .cl-page-heading { width:100%; margin-bottom:16px; }
        [data-testid="stMainBlockContainer"] .cl-breadcrumb { text-align:right; }
        [data-testid="stMainBlockContainer"] [data-testid="stMarkdownContainer"] { width:100%; max-width:none; text-align:right; }
        [data-testid="stMainBlockContainer"] > div[data-testid="stVerticalBlock"] { width:100%; align-items:stretch; }
        .stApp [data-testid="stPlotlyChart"], .stApp [data-testid="stDataFrame"], .stApp [data-testid="stDataEditor"],
        .stApp [data-testid="stFileUploader"], .stApp pre, .stApp code { direction:ltr; text-align:left; unicode-bidi:isolate; }
        .cl-legal-footer { direction:rtl; text-align:right; }
        .cl-table { direction:rtl; text-align:right; }
        [data-testid="stMetricLabel"], [data-testid="stMetric"] > div:first-child { direction:rtl; text-align:right; }
        [data-testid="stMetricValue"], [data-testid="stMetricDelta"] { direction:ltr; unicode-bidi:isolate; text-align:right; }
        .st-key-cl_chat_fab, [data-testid="stPopoverBody"] { direction:rtl; text-align:right; }
        [data-testid="stPopoverBody"] {
          left:24px !important; right:auto !important; top:auto !important; bottom:68px !important;
          transform:none !important;
        }
        .st-key-cl_chat_fab { inset-inline-end:auto; inset-inline-start:24px; }
        .st-key-cl_chat_fab .cl-chat-fab-icon { left:41px; right:auto; }
        .cl-hl { border-inline-start:3px solid var(--mint); box-shadow:none !important; }
        .cl-visual-progress, .cl-rank-first, .cl-rank-second, .cl-rank-third { transform-origin:right !important; }
        """
    css = "\n".join(line.strip() for line in f"{css}\n{extra}".splitlines() if line.strip())
    st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)


def coordinator() -> Coordinator:
    """Active factory: an upload from Data Collection, else the pre-loaded reference plant."""
    return st.session_state.get("coordinator") or _reference_coordinator()


def _set_language() -> None:
    st.session_state["lang"] = "ar" if st.session_state["cl-language-choice"] == "عربي" else "en"


def language_toggle() -> None:
    language = st.session_state.get("lang", "en")
    st.session_state.setdefault("lang", language)
    st.radio(
        t("language.label"),
        ("EN", "عربي"),
        index=1 if language == "ar" else 0,
        key="cl-language-choice",
        horizontal=True,
        label_visibility="collapsed",
        on_change=_set_language,
        help=t("language.label"),
    )


def page(title: str) -> Coordinator:
    language = st.session_state.get("lang", "en")
    st.session_state.setdefault("lang", language)
    page_key = _PAGE_KEYS.get(title, title)
    st.set_page_config(page_title=f"CarbonLens · {t(page_key, lang=language, isolate=False)}", layout="wide", initial_sidebar_state="collapsed")
    inject_css()
    c = coordinator()

    with st.container(key="cl-topbar"):
        logo, nav, actions = st.columns([1.2, 6.8, 1.7], vertical_alignment="center", gap="small")
        with logo:
            st.markdown(f'<div class="cl-brand-row">{_LOGO}<span class="cl-brand">CarbonLens</span></div>',
                        unsafe_allow_html=True)
        nav_columns = nav.columns(len(_NAV), gap="small")
        for column, (label_key, target, key, page_title) in zip(nav_columns, _NAV):
            active = key == {
                "Overview": "overview",
                "Data": "data",
                "Inventory": "inventory",
                "CBAM": "cbam",
                "Diagnosis": "diagnosis",
                "Optimize": "optimization",
                "Reports": "reports",
            }.get(title)
            with column:
                with st.container(key=f"cl-nav-{key}{'-active' if active else ''}"):
                    st.page_link(target, label=t(label_key), use_container_width=True)
        action_cols = actions.columns([1.05, .8], vertical_alignment="center", gap="small")
        with action_cols[0]:
            language_toggle()
        if action_cols[1].button(t("nav.intro"), help=t("nav.intro"), use_container_width=True, key="back-to-intro"):
            st.session_state["entered"] = False
            st.switch_page("Home.py")

    st.markdown(
        f'<div class="cl-page-heading"><div class="cl-breadcrumb"><span class="cl-breadcrumb-brand">CarbonLens</span>'
        f'<span class="cl-breadcrumb-separator">/</span><span class="cl-breadcrumb-page">{t(page_key)}</span></div>'
        f'<h1 class="cl-title">{t(page_key)}</h1></div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        f'<div class="cl-legal-footer">{t("legal.footer")}</div>',
        unsafe_allow_html=True,
    )
    render_chat(c)
    return c


def require_results(c: Coordinator) -> None:
    """Stop a results page when the active upload has no usable production + energy data."""
    if c.results.meta.get("blocked"):
        st.warning(t("results.blocked"))
        st.stop()


def fmt(x, n: int = 0) -> str:
    return "—" if x is None else f"{x:,.{n}f}"


def ui_text(value) -> str:
    text = _HIDDEN_UI_TEXT.sub("", str(value))
    if st.session_state.get("lang") == "ar" and "<bdi " not in text:
        return isolate_ltr_text(text)
    return text


def ui_dataframe(frame):
    if hasattr(frame, "copy") and hasattr(frame, "replace"):
        return frame.copy().replace(_HIDDEN_UI_TEXT, "", regex=True)
    return frame


def display_dataframe(frame, *args, **kwargs):
    return st.dataframe(ui_dataframe(frame), *args, **kwargs)
