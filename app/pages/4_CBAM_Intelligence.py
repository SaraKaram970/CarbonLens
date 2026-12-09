"""Module 04 — CBAM Intelligence: actual vs default, cost per t and per shipment, readiness."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from app.components import charts  # noqa: E402
from app.components.data_badge import status_badge, unverified  # noqa: E402
from app.components.insight import pellet_insight, supplier_item  # noqa: E402
from app.components.i18n import t  # noqa: E402
from app.components.kpi_card import kpi_card  # noqa: E402
from app.components.layout import display_dataframe, page, require_results, ui_text  # noqa: E402
from carbonlens.config import cfg  # noqa: E402
from carbonlens.engine import cbam as E  # noqa: E402
from carbonlens.pipeline import cbam_chain  # noqa: E402

c = page("CBAM")
require_results(c)
r = c.results
rules = cfg("cbam_rules")
st.markdown(f'<div class="cl-legal">{t("cbam.legal")}</div>', unsafe_allow_html=True)

prods = [p for p, x in r.cbam.items() if "error" not in x]
if not prods:
    st.warning(t("cbam.no_product", errors="; ".join(x.get("error", "") for x in r.cbam.values())))
    st.stop()

st.markdown(f"#### {t('cbam.assessment')}")
i1, i2, i3, i4, i5, i6 = st.columns(6)
prod = i1.selectbox(t("cbam.product"), prods)
base = r.cbam[prod]
cn = i2.text_input(t("cbam.cn"), base["cn_code"])
tonnes = i3.number_input(t("cbam.shipment"), min_value=1.0, value=float(cfg("settings")["reporting"]["shipment_t"]), step=1000.0)
dest = i4.text_input(t("cbam.destination"), base.get("destination", ""))
year = i5.selectbox(t("cbam.year"), sorted(rules["cbam_factor"]["values"])[1:5], index=0)
quarters = [q for q, v in rules["certificate_price_eur_per_t"]["quarterly_2026"].items() if v]
qsel = i6.selectbox(t("cbam.price"), quarters + ["Custom"], index=0)
price_override = st.number_input(t("cbam.custom_price"), value=80.0) if qsel == "Custom" else None
bc1, bc2 = st.columns([3, 2])
basis = bc1.radio(t("cbam.pellet_basis"), ["other_countries", "annex_iv", "supplier"], horizontal=True,
                  format_func=lambda x: t({
                      "other_countries": "cbam.basis_default",
                      "annex_iv": "cbam.basis_annex",
                      "supplier": "cbam.basis_supplier",
                  }[x]))
pel_override = None
if basis == "supplier":
    pel_override = bc2.number_input(t("cbam.supplier_see"), min_value=0.0, value=None, step=0.01,
                                    help=t("cbam.supplier_help"))
    basis = "other_countries"

em = r.emissions
P = r.factory.production.quantity_t.sum()
chain = cbam_chain(r.factory, r.calibration)
try:
    x = E.assess(E.CbamInputs(prod, cn, year, tonnes, None if qsel == "Custom" else qsel, price_override, basis, dest, pellet_see_override=pel_override),
                 em[em.scope == 1].tco2e.sum() / P, r.factory.energy[r.factory.energy.carrier == "electricity"].quantity.sum() / P,
                 {k: chain[k] for k in ("cs_per_t", "dri_per_cs", "pellets_per_dri")})
except KeyError as e:
    st.error(t("cbam.not_found", error=e))
    st.stop()

st.markdown(t("cbam.certificate_meta", price=x["price"],
              badge=unverified(x["price_label"] if qsel != "Custom" else "User input"),
              markup=x["markup"], factor=x["cbam_factor"], cscf=x["cscf"]), unsafe_allow_html=True)
k1, k2, k3 = st.columns(3)
with k1:
    kpi_card(t("cbam.default_cost"), f"€{x['default']['cost_per_t']:,.2f}", "/t", "Literature", "CBAM_direct",
             sub=f"€{x['default']['cost_per_shipment']:,.0f} per {tonnes:,.0f} t shipment", tone="alert")
with k2:
    kpi_card(t("cbam.actual_cost"), f"€{x['actual']['cost_per_t']:,.2f}", "/t", "Calculated", "CBAM_direct",
             sub=f"€{x['actual']['cost_per_shipment']:,.0f} per shipment · estimate, not verified", tone="primary")
with k3:
    kpi_card(t("cbam.saving"), f"€{x['difference_per_t']:,.2f}", "/t", "Calculated", "CBAM_direct",
             sub=f"€{x['difference_per_shipment']:,.0f} per shipment", tone="good")
pellet_insight(x, r.factory.evidence, prod, link=False)
if pel_override is not None:
    st.caption(t("cbam.pellet_user", value=pel_override))

a, b = st.columns(2)
with a:
    st.plotly_chart(charts.cbam_compare(x), use_container_width=True, config={"displayModeBar": False})
with b:
    st.plotly_chart(charts.cbam_waterfall(x), use_container_width=True, config={"displayModeBar": False})

st.markdown(f"#### {t('cbam.two_ways')}")
d = x["drivers"]
chain_values = x["actual"]["chain"]
st.markdown(t(
    "cbam.two_ways_content",
    default_dv=x["default"]["dv"]["value"],
    default_id=x["default"]["dv"]["id"],
    applies_via=x["default"]["dv"]["applies_via"].replace("_", " "),
    markup=x["markup"],
    default_see=x["default"]["see"],
    direct=x["actual"]["direct_onsite"],
    pellets=x["actual"]["pellets_per_t"],
    pellet_see=x["actual"]["pellets_see"],
    actual_see=x["actual"]["see"],
    emissions_effect=d["emissions_effect_per_t"],
    default_route=x["default"]["benchmark"]["route"],
    default_benchmark=x["default"]["benchmark"]["value"],
    good=chain_values["good"]["value"],
    cs_per_t=chain_values["cs_per_t"],
    semis=chain_values["semis"]["value"],
    dri_per_cs=chain_values["dri_per_cs"],
    dri=chain_values["dri"]["value"],
    pellets_per_dri=chain_values["pellets_per_dri"],
    pellet_value=chain_values["pellets"]["value"],
    chain_sum=chain_values["sum"],
    benchmark_effect=-d["benchmark_effect_per_t"],
    benchmark_effect_sub=-d["benchmark_effect_per_t"],
    saving=x["difference_per_t"],
))
with st.expander(t("cbam.sensitivity")):
    st.markdown(t("cbam.annex", cost=x["sensitivity"]["pellets_annex_iv_cost_per_t"]))
    indirect_ref = E.ref(x["indirect_info"]["grid_id"])
    st.markdown(t("cbam.indirect_line", value=x["indirect_info"]["t_per_t"],
                  grid=x["indirect_info"]["grid_id"], factor=indirect_ref.value,
                  status=x["indirect_info"]["status"], source=indirect_ref.source_location))
    direct_cost = max(0, x["actual"]["direct_onsite"] - x["actual"]["sefa"]) * x["price"]
    st.markdown(t("cbam.bcg", verified=x["bcg"]["verified"], default=x["bcg"]["default"],
                  badge=unverified(x["bcg"]["label"]), default_cost=x["default"]["cost_per_t"],
                  precursor=x["actual"]["precursor_emissions"], direct_cost=direct_cost), unsafe_allow_html=True)

st.markdown("---")
st.markdown(f"#### {t('cbam.readiness')}")
rd = r.analysis["readiness"]
g1, g2 = st.columns([1, 2])
with g1:
    st.plotly_chart(charts.readiness_gauge(rd["score_pct"]), use_container_width=True, config={"displayModeBar": False})
    st.caption(t("cbam.readiness_score", score=rd["score_pct"]))
with g2:
    display_dataframe(pd.DataFrame(rd["groups"]).rename(columns={"score_pct": "score %"}).round(0), use_container_width=True, hide_index=True)
ev = r.factory.evidence
st.markdown(f"**{t('cbam.evidence')}**")
hl = supplier_item(ev)["item_id"]
rows = ""
for e in ev.to_dict("records"):
    row_class = ' class="cl-hl"' if e.get("item_id") == hl else ""
    notes = e.get("notes", "") if isinstance(e.get("notes"), str) else ""
    rows += (f"<tr{row_class}><td>{ui_text(e.get('item_id', ''))}</td><td>{ui_text(e.get('item', ''))}</td>"
             f"<td>{ui_text(e.get('template_ref', ''))}</td>"
             f"<td>{status_badge(ui_text(e.get('status') or 'Missing'))}</td><td>{ui_text(notes)}</td></tr>")
st.markdown(f'<div class="cl-card"><table class="cl-table" style="font-size:.85rem"><tr><th>ID</th><th>Item</th><th>Template ref</th><th>Status</th><th>Notes</th></tr>{rows}</table></div>',
            unsafe_allow_html=True)
