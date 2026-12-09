"""Module 05 — Smart Optimization & Decision Engine."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from app.components import charts  # noqa: E402
from app.components.data_badge import unverified  # noqa: E402
from app.components.i18n import t  # noqa: E402
from app.components.layout import display_dataframe, page, require_results, ui_text  # noqa: E402
from carbonlens.config import cfg  # noqa: E402
from carbonlens.optimization import macc  # noqa: E402
from carbonlens.optimization.lbnl import usd2010_to_eur2026  # noqa: E402
from carbonlens.optimization.whatif import base_dri_share, compare, grid_sensitivity  # noqa: E402

c = page("Optimize")
require_results(c)
r = c.results
w = cfg("analysis")["whatif"]
ec = cfg("economics")

t1, t2, t3 = st.tabs([t("opt.whatif"), t("opt.recommendations"), t("opt.macc")])

with t1:
    st.caption(t("opt.levers"))
    a, b = st.columns([1, 2])
    with a:
        lo, hi = w["grid_factor_range_kg_per_kwh"]
        gf = st.slider(t("opt.grid"), float(lo), float(hi), float(round(r.meta["grid_value"], 3)), 0.01,
                       help=t("opt.grid_help", low=lo, high=hi))
        ren = st.slider(t("opt.renewable"), 0.0, 0.6, 0.0, 0.05)
        dmin, dmax = w["dri_share_range"]
        dri = st.slider(t("opt.dri"), float(dmin), float(dmax), float(base_dri_share()), 0.05)
        eaf = st.slider(t("opt.eaf"), 0.0, 0.2, 0.0, 0.01)
        dgas = st.slider(t("opt.dri_eff"), 0.0, 0.2, 0.0, 0.01)
        reh = st.slider(t("opt.reheat"), 0.0, 0.3, 0.0, 0.01)
        use_actual = st.toggle(t("opt.verified"), value=True)
        ngk = st.radio(t("opt.gas"), ["base", "scenario"], horizontal=True,
                       format_func=lambda k: t("opt.gas_price", kind=t(f"opt.gas_{k}"),
                                               price=ec["natural_gas_usd_per_mmbtu"][k]["value"]))
    lv = {"grid_factor": gf, "renewable_share": ren, "dri_share": dri if abs(dri - base_dri_share()) > 1e-9 else None,
          "eaf_eff": eaf, "dri_gas_eff": dgas, "reheat_eff": reh, "use_actual": use_actual, "ng_price": ngk}
    res = compare(r, lv)
    B, S = res["baseline"], res["scenario"]
    with b:
        prods = list(S["pcf"])
        m = st.columns(len(prods) * 2)
        for i, p in enumerate(prods):
            m[2 * i].metric(f"{t('home.pcf', product=p)} (kg/t)", f"{S['pcf'][p]['value']:,.0f}", f"{res['delta']['pcf'][p]:+,.0f}", delta_color="inverse")
            if p in S["cbam"]:
                m[2 * i + 1].metric(f"{t('home.cbam_cost', product=p)} (€/t, {S['cbam'][p]['basis']})", f"{S['cbam'][p]['cost_per_t']:,.2f}",
                                    f"{S['cbam'][p]['cost_per_t'] - B['cbam'][p]['cost_per_t']:+,.2f}", delta_color="inverse")
        x1, x2 = st.columns(2)
        with x1:
            st.plotly_chart(charts.before_after([f"PCF {p}" for p in prods], [B["pcf"][p]["value"] for p in prods],
                                                [S["pcf"][p]["value"] for p in prods], t("opt.before_after_pcf", isolate=False), "kg CO2e/t"),
                            use_container_width=True, config={"displayModeBar": False})
        with x2:
            cp = list(S["cbam"])
            st.plotly_chart(charts.before_after([f"CBAM {p}" for p in cp], [B["cbam"][p]["cost_per_t"] for p in cp],
                                                [S["cbam"][p]["cost_per_t"] for p in cp], t("opt.before_after_cbam", isolate=False), "EUR/t"),
                            use_container_width=True, config={"displayModeBar": False})
        ship = cfg("settings")["reporting"]["shipment_t"]
        cb_txt = " · ".join(
            t("opt.cbam_line", product=p, cost=S["cbam"][p]["cost_per_t"],
              shipment=S["cbam"][p]["cost_per_t"] * ship, tonnes=ship,
              change=(S["cbam"][p]["cost_per_t"] - B["cbam"][p]["cost_per_t"]) * ship)
            for p in S["cbam"]
        )
        totals = t("opt.plant_totals", total=S["total_t"], delta=res["delta"]["total_t"],
                   energy=S["energy_cost_eur"], energy_delta=res["delta"]["energy_cost_eur"])
        st.markdown(t("opt.cbam_summary", summary=cb_txt) + "  \n" + totals)
    with st.expander(t("opt.grid_detail")):
        st.markdown(f"##### {t('opt.grid_heading')}")
        display_dataframe(pd.DataFrame(grid_sensitivity(r)).round(2), use_container_width=True, hide_index=True)
        st.markdown(t("opt.energy_prices", badge=unverified(ec["label"]),
                      electricity=ec["electricity_egp_per_kwh"]["base"]["value"],
                      gas=ec["natural_gas_usd_per_mmbtu"][ngk]["value"], eur_egp=ec["fx"]["eur_egp"]["value"],
                      usd_egp=ec["fx"]["usd_egp"]["value"]), unsafe_allow_html=True)
    st.caption(t("opt.cbam_grid_note"))

with t2:
    use_ai = st.toggle(t("opt.ai_toggle"), value=False)
    cards = c.recommender.cards(use_ai=use_ai)
    st.caption(t("opt.cards_note"))
    for o in cards.data["cards"][:3]:
        pcf_txt = ", ".join(f"{p} {v:+,.0f} kg/t" for p, v in o["pcf_delta"].items())
        st.markdown(ui_text(f"""<div class="cl-rec"><h4><span class="cl-rank">#{o['rank']}</span>{o['name']}</h4>
        <div>{o['text']}</div>
        {t("opt.card_meta", lever=o['lever'], pcf=pcf_txt, data=o['evidence_ids'], risks=o['notes'], score=o['score'])}</div></div>"""),
                    unsafe_allow_html=True)
    st.markdown(f"##### {t('opt.priorities')}")
    pt = pd.DataFrame([{"rank": o["rank"], "option": o["name"], "reduction t/yr": o["reduction_t"], "CBAM saving €/t HRC": -o["cbam_delta_per_t"].get("HRC", 0.0),
                        "CBAM saving €/t Rebar": -o["cbam_delta_per_t"].get("Rebar", 0.0),
                        "energy saving €/yr": o["energy_saving_eur"], "difficulty": o["difficulty"], "cost": o["cost_status"], "score": o["score"]}
                       for o in cards.data["cards"]])
    display_dataframe(pt.round(2), use_container_width=True, hide_index=True)
    wts = cfg("analysis")["prioritization_weights"]
    st.caption(t("opt.score", reduction=wts["reduction"], savings=wts["savings"], difficulty=wts["difficulty"]))

with t3:
    lb = cfg("analysis")["lbnl"]
    cc = ec["cost_conversion"]
    st.caption(t("opt.macc_note"))
    with st.expander(t("opt.cost_conversion")):
        st.markdown(t(
            "opt.conversion_html",
            inflation=cc["usd_inflation_2010_to_2026"]["value"],
            inflation_type=cc["usd_inflation_2010_to_2026"]["data_type"],
            inflation_status=cc["usd_inflation_2010_to_2026"]["verification_status"],
            usd_egp=ec["fx"]["usd_egp"]["value"],
            eur_egp=ec["fx"]["eur_egp"]["value"],
            location=cc["location_factor"]["value"],
            location_status=cc["location_factor"]["verification_status"],
            converted=usd2010_to_eur2026(),
            years=lb["lifetime_years"]["value"],
            lifetime_type=lb["lifetime_years"]["data_type"],
            lifetime_status=lb["lifetime_years"]["verification_status"],
        ), unsafe_allow_html=True)
    opts = r.analysis["options"]
    q1, q2 = st.columns(2)
    dr = q1.number_input(t("opt.discount"), 0.0, 0.3, float(cfg("analysis")["macc"]["discount_rate"]), 0.01)
    inc = q2.toggle(t("opt.include_cbam"), value=bool(lb["include_cbam_savings_in_macc"]))
    phys = [o for o in opts if o["reduction_t"] > 0]
    edit = pd.DataFrame([{"option_id": o["option_id"], "name": o["name"], "capex_eur": o["capex"], "lifetime_years": o["lifetime"],
                          "cost source": o["cost_status"]} for o in phys])
    ed = st.data_editor(edit, use_container_width=True, hide_index=True, disabled=["option_id", "name", "cost source"], key="macc_ed")
    dflt = {o["option_id"]: (o["capex"], o["lifetime"]) for o in phys}
    user = {}
    for row in ed.itertuples():
        if pd.notna(row.capex_eur) and pd.notna(row.lifetime_years) and row.lifetime_years > 0:
            c0, l0 = dflt[row.option_id]
            if c0 is None or l0 is None or abs(float(row.capex_eur) - c0) > 0.5 or abs(float(row.lifetime_years) - l0) > 1e-9:
                user[row.option_id] = {"capex": float(row.capex_eur), "lifetime": float(row.lifetime_years)}
    m = macc.build(opts, user, dr, inc)
    if m["included"]:
        st.plotly_chart(charts.macc_chart(m), use_container_width=True, config={"displayModeBar": False})
        tbl = pd.DataFrame(m["included"])[["name", "reduction_t", "cost_eur_per_t", "capex_eur", "lifetime_years", "annual_saving_eur", "payback_years", "capex_source"]]
        display_dataframe(tbl.rename(columns={"reduction_t": "t CO2e/yr", "cost_eur_per_t": "€/t CO2e", "capex_eur": "capex €", "lifetime_years": "life yr",
                                              "annual_saving_eur": "saving €/yr", "payback_years": "payback yr", "capex_source": "capex source"}).round(1),
                          use_container_width=True, hide_index=True)
        st.caption(t("opt.negative_saving"))
    else:
        st.info(t("opt.no_capex"))
    if m["excluded"]:
        st.markdown(t("opt.excluded", items="; ".join(
            t("opt.excluded_note", name=e["name"], reason=e["reason"]) for e in m["excluded"]
        )))
        st.caption(ui_text(m["note"]))
