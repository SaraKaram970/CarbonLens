"""Module 02 — Carbon Calculation Engine: Scope 1/2/3, PCF, emission factor registry."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import streamlit as st  # noqa: E402

from app.components import charts  # noqa: E402
from app.components.data_badge import badge, boundary_label  # noqa: E402
from app.components.i18n import t  # noqa: E402
from app.components.kpi_card import kpi_card  # noqa: E402
from app.components.layout import display_dataframe, fmt, page, require_results, ui_text  # noqa: E402
from carbonlens.engine.emission_factors import registry  # noqa: E402

c = page("Inventory")
require_results(c)
r = c.results
k = r.kpis

cols = st.columns(4)
for col, key in zip(cols, ("scope1", "scope2", "scope3", "total_tco2e")):
    with col:
        d = k[key]
        label_key = "inventory.total" if key == "total_tco2e" else f"inventory.{key}"
        kpi_card(t(label_key), fmt(d.value), d.unit, d.data_type, d.boundary, sub=d.notes)
st.caption(t("inventory.scope3_note"))

a, b = st.columns(2)
with a:
    st.plotly_chart(charts.pcf_stack(r.pcf), use_container_width=True, config={"displayModeBar": False})
with b:
    st.markdown(f"#### {t('inventory.product_footprint')}")
    for p, d in r.pcf.items():
        epd = r.calibration["products"].get(p, {}).get("epd_a1a3")
        st.markdown(ui_text(f'<div class="cl-card"><b>{p}</b>: <span style="font-size:1.4rem;font-weight:700">{d["value"]:,.0f}</span> kg CO2e/t '
                    f'{badge(d["data_type"])} {boundary_label(d["boundary"])}<br><span style="font-size:.8rem">{d["boundary_note"]}. '
                    + (t("inventory.epd_note", epd=epd * 1000, grid=r.meta["grid_id"], factor=r.meta["grid_value"])
                       if epd else "") + "</span></div>"),
                    unsafe_allow_html=True)
    st.caption(t("inventory.pcf_note"))

with st.expander(t("inventory.details")):
    st.markdown(f"#### {t('inventory.scope')}")
    h = r.analysis["hotspots"]["source"].copy()
    h["share"] = (h["share"] * 100).round(1)
    h["tco2e"] = h["tco2e"].round(0)
    display_dataframe(h.rename(columns={"tco2e": "t CO2e", "share": "share %"}), use_container_width=True, hide_index=True)

    st.markdown(f"#### {t('inventory.monthly')}")
    display_dataframe(r.monthly.round(1), use_container_width=True, hide_index=True)

    st.markdown(f"#### {t('inventory.registry')}")
    st.caption(t("inventory.registry_note", grid=r.meta["grid_id"], value=r.meta["grid_value"]))
    display_dataframe(registry(), use_container_width=True, hide_index=True)
