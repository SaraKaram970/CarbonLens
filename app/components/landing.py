"""Landing screen for the CarbonLens product experience."""
from __future__ import annotations

import streamlit as st

from app.components.illustrations import flow_connector, flow_illustration
from app.components.chat import render_chat
from app.components.i18n import t
from app.components.layout import coordinator, inject_css, language_toggle


_LANDING_CSS = """
section[data-testid="stSidebar"], [data-testid="stSidebarCollapseButton"],
[data-testid="stSidebarCollapsedControl"], [data-testid="collapsedControl"],
[data-testid="stExpandSidebarButton"], button[kind="header"][aria-label*="sidebar"] { display: none !important; }
[data-testid="stMainBlockContainer"] { max-width: 1260px; padding-top: .65rem; }
.cl-hero { padding:.3rem 0 .8rem; }
.cl-hero h1 { font-size:clamp(38px,4vw,58px); line-height:1.1; letter-spacing:-.02em; margin:.2rem 0 1.1rem; max-width:680px; }
.cl-hero-copy { max-width:640px; color:var(--muted); line-height:1.7; font-size:.96rem; }
.cl-preview {
  position:relative; overflow:hidden; padding:1rem; background:linear-gradient(145deg,rgba(29,53,72,.94),rgba(23,42,58,.92));
  border:1px solid rgba(116,179,206,.24); border-radius:18px; box-shadow:0 20px 70px rgba(0,0,0,.24),0 0 70px rgba(0,67,70,.2);
}
.cl-preview:before { content:""; position:absolute; width:270px; height:270px; inset-inline-end:-130px; top:-150px; border-radius:50%;
  background:rgba(9,188,138,.11); filter:blur(20px); }
.cl-preview:after { content:""; pointer-events:none; position:absolute; inset:9px; border:1px dashed rgba(116,179,206,.12); border-radius:12px; }
.cl-preview-head { display:flex; justify-content:space-between; align-items:center; gap:.5rem; padding-bottom:.7rem; border-bottom:1px solid var(--line); }
.cl-preview-title { color:var(--text); font-weight:650; font-size:.86rem; }
.cl-preview-label { color:var(--muted); font-size:.65rem; white-space:nowrap; }
.cl-preview-grid { display:grid; grid-template-columns:1fr 1fr; gap:.55rem; padding-top:.7rem; }
.cl-preview-tile { position:relative; min-height:94px; padding:.7rem; background:rgba(12,25,37,.62); border:1px solid var(--line); border-radius:11px; }
.cl-preview-tile:first-child { grid-column:1 / -1; min-height:86px; }
.cl-preview-kicker { color:var(--muted); font-size:.62rem; line-height:1.4; }
.cl-preview-value { color:var(--text); font-size:1.45rem; font-weight:700; letter-spacing:-.04em; font-variant-numeric:tabular-nums; margin-top:.3rem; }
.cl-preview-unit { color:var(--muted); font-size:.65rem; font-weight:400; letter-spacing:0; }
.cl-preview-delta { color:var(--mint); font-size:.64rem; margin-top:.2rem; }
.cl-connector { height:1px; margin:.55rem 1rem 0; border-top:1px dashed rgba(116,179,206,.3); }
.cl-how { padding:0; }
.cl-section-head { display:flex; align-items:baseline; gap:.65rem; margin-bottom:16px; }
.cl-section-kicker { color:var(--mint); font-size:.64rem; text-transform:uppercase; letter-spacing:.14em; }
.cl-section-title { color:var(--text); font-size:1.25rem; letter-spacing:-.04em; margin:0; }
.cl-flow-wrap { position:relative; }
.cl-flow-card {
  --stage-delay: 0s;
  --enter-delay: 0s;
  position:relative; height:100%; min-height:154px; padding:.8rem .85rem .75rem;
  border:1px solid var(--line); background:linear-gradient(145deg,rgba(29,53,72,.9),rgba(23,42,58,.9));
  border-radius:14px; opacity:0; animation:flow-enter .65s ease-out forwards; animation-delay:var(--enter-delay);
  transition:border-color .2s ease, box-shadow .2s ease, transform .2s ease;
}
.cl-flow-card:hover { border-color:rgba(9,188,138,.48); box-shadow:0 0 26px rgba(9,188,138,.13); transform:translateY(-2px); }
.cl-flow-card:before { content:""; position:absolute; width:7px; height:7px; inset-inline-end:12px; top:14px; border-radius:50%; background:var(--mint);
  box-shadow:0 0 0 0 rgba(9,188,138,.5); opacity:.25; animation:stage-glow 12s ease-in-out infinite; animation-delay:var(--stage-delay); }
.cl-flow-connector { position:absolute; top:19px; inset-inline-end:-12px; width:8px; height:8px; z-index:5; overflow:visible; }
.cl-flow-connector:before { content:""; position:absolute; inset-inline:0; top:3px; border-top:1px dashed rgba(116,179,206,.55); }
.cl-flow-connector-svg { display:block; width:100%; height:100%; overflow:visible; }
.cl-flow-connector-svg path { fill:none; stroke:rgba(9,188,138,.9); stroke-width:2.5; stroke-dasharray:4 3;
  animation:flow-dashes 12s linear infinite; animation-delay:var(--stage-delay); }
.cl-flow-step { display:inline-flex; align-items:center; justify-content:center; width:1.35rem; height:1.35rem; border-radius:50%;
  color:var(--mint); background:rgba(0,67,70,.72); border:1px solid rgba(9,188,138,.28); font-size:.62rem; font-weight:700; }
.cl-flow-title { display:inline-block; margin-inline-start:.35rem; color:var(--text); font-size:.85rem; font-weight:650; }
.cl-flow-description { color:var(--muted); font-size:.67rem; line-height:1.4; min-height:2em; margin-top:.35rem; }
.cl-flow-visual { height:46px; margin-top:.38rem; color:var(--sky); }
.cl-visual-svg { display:block; width:100%; height:100%; overflow:visible; }
.cl-visual-stroke, .cl-visual-axis, .cl-visual-grid { fill:none; stroke:rgba(116,179,206,.45); stroke-width:1.5; stroke-linecap:round; stroke-linejoin:round; }
.cl-visual-track, .cl-rank-track { fill:rgba(116,179,206,.13); }
.cl-visual-progress { fill:var(--mint); transform-origin:left center; animation:progress-fill 3.2s ease-in-out infinite alternate; }
.cl-visual-pill { fill:rgba(9,188,138,.16); stroke:rgba(9,188,138,.55); stroke-width:1; }
.cl-visual-check { fill:none; stroke:var(--mint); stroke-width:2; stroke-linecap:round; stroke-linejoin:round; }
.cl-scope-one { fill:var(--mint); transform-box:fill-box; transform-origin:bottom; animation:scope-rise 2.8s ease-in-out infinite alternate; }
.cl-scope-two { fill:var(--sky); transform-box:fill-box; transform-origin:bottom; animation:scope-rise 2.8s .25s ease-in-out infinite alternate; }
.cl-scope-three { fill:var(--cyan); transform-box:fill-box; transform-origin:bottom; animation:scope-rise 2.8s .5s ease-in-out infinite alternate; }
.cl-diagnose-line { fill:none; stroke:var(--sky); stroke-width:2; stroke-linecap:round; stroke-linejoin:round; stroke-dasharray:180; stroke-dashoffset:180; animation:draw-trend 3.2s ease-in-out infinite alternate; }
.cl-anomaly-ring { fill:rgba(227,166,63,.12); stroke:rgba(227,166,63,.42); stroke-width:1; animation:anomaly-pulse 1.8s ease-out infinite; transform-origin:center; }
.cl-anomaly-dot { fill:var(--amber); }
.cl-rank-first { fill:var(--mint); animation:rank-grow 3.2s ease-in-out infinite alternate; transform-origin:left; }
.cl-rank-second { fill:var(--sky); animation:rank-grow 3.2s .18s ease-in-out infinite alternate; transform-origin:left; }
.cl-rank-third { fill:var(--cyan); animation:rank-grow 3.2s .36s ease-in-out infinite alternate; transform-origin:left; }
.cl-landing-footer { border-top:1px solid var(--line); padding:.85rem 100px .85rem 0; color:var(--muted); font-size:.68rem; line-height:1.5; text-align:start; }
@keyframes flow-enter { from { opacity:0; transform:translateY(10px); } to { opacity:1; transform:translateY(0); } }
@keyframes flow-dashes { to { stroke-dashoffset:-14; } }
@keyframes stage-glow {
  0%, 19%, 100% { opacity:.18; box-shadow:0 0 0 0 rgba(9,188,138,.25); }
  8%, 13% { opacity:1; box-shadow:0 0 14px 5px rgba(9,188,138,.55); }
}
@keyframes progress-fill { from { transform:scaleX(.25); } to { transform:scaleX(1); } }
@keyframes scope-rise { from { transform:scaleY(.42); } to { transform:scaleY(1); } }
@keyframes draw-trend { from { stroke-dashoffset:180; } to { stroke-dashoffset:0; } }
@keyframes anomaly-pulse { 0%, 100% { opacity:.55; transform:scale(.8); } 50% { opacity:1; transform:scale(1.2); } }
@keyframes rank-grow { from { transform:scaleX(.66); } to { transform:scaleX(1); } }
@media (max-width:850px) {
  .cl-flow-connector { top:auto; inset-inline-start:50%; inset-inline-end:auto; bottom:-.8rem; width:1px; height:.8rem; }
  .cl-flow-connector:before { inset-inline-start:0; inset-inline-end:auto; top:0; bottom:0; border-top:0; border-inline-start:1px dashed rgba(116,179,206,.55); }
  .cl-flow-connector-svg { transform:rotate(90deg); }
}
@media (prefers-reduced-motion: reduce) {
  .cl-flow-card, .cl-flow-card:before, .cl-flow-connector-svg path, .cl-visual-svg *,
  .cl-visual-progress, .cl-scope-one, .cl-scope-two, .cl-scope-three, .cl-diagnose-line,
  .cl-anomaly-ring, .cl-rank-first, .cl-rank-second, .cl-rank-third {
    animation:none !important; opacity:1 !important; stroke-dashoffset:0 !important;
  }
}
"""

_LOGO = (
    '<svg class="cl-logo-mark" viewBox="0 0 32 32" aria-hidden="true">'
    '<path d="M25.8 5.2C15.2 5.6 7.1 8.5 6 16.1c-.7 4.7 2.8 8.5 7.5 8.1 7.8-.6 10.1-9.4 12.3-19Z" fill="#09bc8a"/>'
    '<path d="M7.4 25.2c3.5-5.3 7.7-8.8 13.7-12.5" fill="none" stroke="#0c1925" stroke-width="2" stroke-linecap="round"/>'
    "</svg>"
)


def render_landing() -> None:
    language = st.session_state.get("lang", "en")
    st.set_page_config(page_title=f"CarbonLens · {t('landing.snapshot', lang=language)}", layout="wide", initial_sidebar_state="collapsed")
    st.session_state.setdefault("lang", language)
    inject_css(_LANDING_CSS)

    c = coordinator()
    with st.container(key="cl-landing-root"):
        with st.container(key="cl-landing-header"):
            brand, language_col = st.columns([1, 1], vertical_alignment="center")
            with brand:
                st.markdown(f'<div class="cl-brand-row">{_LOGO}<span class="cl-brand">CarbonLens</span></div>',
                            unsafe_allow_html=True)
            with language_col:
                language_toggle()

        with st.container(key="cl-landing-hero"):
            left, right = st.columns([1.08, .92], gap="large", vertical_alignment="center")
            with left:
                st.markdown(
                    f'<div class="cl-hero"><h1>{t("landing.headline")}</h1>'
                    f'<div class="cl-hero-copy">{t("landing.subtitle")}</div></div>',
                    unsafe_allow_html=True,
                )
                if st.button(t("landing.launch"), type="primary", use_container_width=False):
                    st.session_state["entered"] = True
                    st.switch_page("pages/1_Data_Collection.py")

            with right:
                try:
                    results = c.results
                    pcf = results.pcf["HRC"]["value"]
                    cbam_actual = results.cbam["HRC"]["actual"]["cost_per_t"]
                    cbam_default = results.cbam["HRC"]["default"]["cost_per_t"]
                    readiness = results.analysis["readiness"]["score_pct"]
                    preview = (
                        f'<div class="cl-preview"><div class="cl-preview-head"><span class="cl-preview-title">{t("landing.snapshot")}</span>'
                        f'<span class="cl-preview-label">{t("landing.reference")}</span></div>'
                        '<div class="cl-preview-grid">'
                        f'<div class="cl-preview-tile"><div class="cl-preview-kicker">{t("landing.pcf")}</div><div class="cl-preview-value">{pcf:,.0f}'
                        '<span class="cl-preview-unit"> kg CO2e/t</span></div><div class="cl-connector"></div></div>'
                        f'<div class="cl-preview-tile"><div class="cl-preview-kicker">{t("landing.cbam_cost")}</div>'
                        f'<div class="cl-preview-value">€{cbam_actual:,.0f}</div><div class="cl-preview-delta">{t("landing.actual")}</div>'
                        f'<div class="cl-preview-kicker" style="margin-top:.45rem">€{cbam_default:,.0f} · {t("landing.default")}</div></div>'
                        f'<div class="cl-preview-tile"><div class="cl-preview-kicker">{t("landing.readiness")}</div>'
                        f'<div class="cl-preview-value">{readiness:.0f}<span class="cl-preview-unit">%</span></div>'
                        f'<div class="cl-preview-delta">{t("landing.evidence")}</div></div></div></div>'
                    )
                except (AttributeError, KeyError, TypeError, ValueError):
                    preview = (
                        f'<div class="cl-preview"><div class="cl-preview-head"><span class="cl-preview-title">{t("landing.snapshot")}</span>'
                        f'<span class="cl-preview-label">{t("landing.reference")}</span></div>'
                        f'<div class="cl-preview-tile" style="margin-top:.85rem"><div class="cl-preview-kicker">{t("landing.pcf")}</div>'
                        f'<div class="cl-preview-kicker" style="margin-top:.55rem">{t("landing.preview_fallback")}</div></div></div>'
                    )
                st.markdown(preview, unsafe_allow_html=True)

        with st.container(key="cl-landing-flow"):
            st.markdown(
                f'<section class="cl-how"><div class="cl-section-head"><div class="cl-section-title">{t("landing.how")}</div></div></section>',
                unsafe_allow_html=True,
            )
            stages = [
                ("landing.collect", "landing.collect_desc", "collect"),
                ("landing.calculate", "landing.calculate_desc", "calculate"),
                ("landing.diagnose", "landing.diagnose_desc", "diagnose"),
                ("landing.decide", "landing.decide_desc", "decide"),
            ]
            columns = st.columns(4, gap="small")
            for step, (column, (title_key, description_key, visual)) in enumerate(zip(columns, stages), start=1):
                with column:
                    connector = f'<div class="cl-flow-connector">{flow_connector()}</div>' if step < len(stages) else ""
                    st.markdown(
                        f'<div class="cl-flow-card" style="z-index:{len(stages) - step + 1};--stage-delay:{(step - 1) * 3}s;--enter-delay:{(step - 1) * 0.18}s">'
                        f'<span class="cl-flow-step">{step:02d}</span><span class="cl-flow-title">{t(title_key)}</span>'
                        f'<div class="cl-flow-description">{t(description_key)}</div>'
                        f'<div class="cl-flow-visual">{flow_illustration(visual)}</div>'
                        f'{connector}</div>',
                        unsafe_allow_html=True,
                    )
        with st.container(key="cl-landing-footer-wrap"):
            st.markdown(f'<div class="cl-landing-footer">{t("legal.landing")}</div>', unsafe_allow_html=True)
    render_chat(c)
