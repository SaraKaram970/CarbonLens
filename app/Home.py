"""CarbonLens — Home / Overview.  Run:  streamlit run app/Home.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import streamlit as st  # noqa: E402

from app.components import charts  # noqa: E402
from app.components.data_badge import unverified  # noqa: E402
from app.components.insight import pellet_insight  # noqa: E402
from app.components.i18n import t  # noqa: E402
from app.components.kpi_card import kpi_card  # noqa: E402
from app.components.landing import render_landing  # noqa: E402
from app.components.layout import fmt, page  # noqa: E402
from carbonlens.config import cfg  # noqa: E402
from carbonlens.normalize.tagging import data_quality_mix  # noqa: E402

if not st.session_state.get("entered"):
    render_landing()
    st.stop()

c = page("Overview")
r = c.results
if r.meta.get("blocked"):
    st.error(t("home.blocked"))
    st.stop()

k = r.kpis
cols = st.columns(5)
with cols[0]:
    kpi_card(t("home.total"), fmt(k["total_tco2e"].value), "t CO2e/yr", k["total_tco2e"].data_type, k["total_tco2e"].boundary,
             sub=t("home.scope_line", scope1=fmt(k["scope1"].value), scope2=fmt(k["scope2"].value),
                   scope3=fmt(k["scope3"].value)), tone="primary")
for i, p in enumerate([p for p in ("HRC", "Rebar") if p in r.pcf], start=1):
    with cols[i]:
        d = r.pcf[p]
        kpi_card(t("home.pcf", product=p), fmt(d["value"]), "kg CO2e/t", d["data_type"], d["boundary"],
                 sub=t("home.scope_factor", grid=r.meta["grid_id"]), tone="primary")
cb = {p: x for p, x in r.cbam.items() if "error" not in x}
if cb:
    p0 = "HRC" if "HRC" in cb else next(iter(cb))
    x = cb[p0]
    with cols[3]:
        ship = cfg("settings")["reporting"]["shipment_t"]
        kpi_card(t("home.cbam_cost", product=p0), f"€{x['actual']['cost_per_t']:,.0f} vs €{x['default']['cost_per_t']:,.0f}", "/t", "Calculated", "CBAM_direct",
                 sub=t("home.actual_vs_default", saving=x["difference_per_t"], shipment=x["difference_per_t"] * ship,
                       tonnes=ship, badge=unverified()), tone="good")
rd = r.analysis.get("readiness", {})
with cols[4]:
    kpi_card(t("home.readiness"), f"{rd.get('score_pct', 0):.0f}", "%", "Calculated", "", sub=t("home.readiness_note"))

if cb:
    pellet_insight(cb[p0], r.factory.evidence, p0)

st.markdown(f"##### {t('home.data_quality')}")
st.plotly_chart(charts.quality_bar(data_quality_mix(r.factory.production, r.factory.energy, r.factory.materials)), use_container_width=True,
                config={"displayModeBar": False})

a, b = st.columns([3, 2])
with a:
    flags = r.analysis.get("anomalies", {}).get("flags", [])
    st.plotly_chart(charts.scope_stack_monthly(r.monthly, sorted({f["month"] for f in flags})), use_container_width=True,
                    config={"displayModeBar": False})
with b:
    st.markdown(f"#### {t('home.digest')}")
    h = r.analysis.get("hotspots", {})
    if h:
        st.markdown(f"- **{t('home.largest_source')}:** {t('home.largest_detail', stage=h['top_onsite_stage']['stage'], share=h['top_onsite_stage']['share'])}")
        st.markdown(f"- **{t('home.highest_month')}:** {t('home.highest_detail', month=h['highest_month_total'])}")
    for f in flags[:2]:
        st.markdown(f"- **{t('home.anomaly')} {f['month']}:** {t('home.anomaly_detail', stage=f['stage'], carrier=f['carrier'].replace('_', ' '), excess=f['excess_pct'])}")
    if cb:
        st.markdown(f"- **{t('home.actual_defaults')} ({p0}):** {t('home.actual_detail', product=p0, saving=x['difference_per_t'], shipment=x['difference_per_t'] * ship, tonnes=ship)}")
    pri = r.analysis.get("priorities", [])
    if pri:
        st.markdown(f"- **{t('home.top_action')}:** {t('home.top_action_detail', name=pri[0]['name'])}")

st.page_link("pages/3_Diagnosis.py", label=t("home.continue"), use_container_width=True)
