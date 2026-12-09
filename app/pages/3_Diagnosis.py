"""Module 03 — Carbon Intelligence & Diagnosis: hotspots, anomalies, benchmark, Ask CarbonLens."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from app.components import charts  # noqa: E402
from app.components.i18n import isolate_ltr_runs, t  # noqa: E402
from app.components.layout import display_dataframe, page, require_results  # noqa: E402

c = page("Diagnosis")
require_results(c)
r = c.results
an = r.analysis
flags = an["anomalies"]["flags"]

t_hot, t_anom, t_bench = st.tabs([t("diagnosis.hotspots"), t("diagnosis.anomalies"), t("diagnosis.benchmark")])

with t_hot:
    a, b = st.columns(2)
    st_df = an["hotspots"]["stage"]
    with a:
        st.plotly_chart(charts.hbar(st_df, "tco2e", "stage", t("chart.emissions_stage", isolate=False),
                                    unit="t CO2e/yr"), use_container_width=True, config={"displayModeBar": False})
    with b:
        src = an["hotspots"]["source"].head(8).assign(label=lambda d: d.stage + " · " + d.source.str.replace("_", " "))
        st.plotly_chart(charts.hbar(src, "tco2e", "label", t("chart.top_sources", isolate=False),
                                    unit="t CO2e/yr"), use_container_width=True, config={"displayModeBar": False})
    d = an["hotspots"]["drivers_highest_total"]
    st.markdown(isolate_ltr_runs(t("diagnosis.decomposition", month=d["month"], onsite=d["onsite_t"],
                  average=d["avg_onsite_t"], production=d["production_effect_t"], intensity=d["intensity_effect_t"],
                  isolate=False)),
                unsafe_allow_html=True)
    st.caption(t("diagnosis.upstream"))

with t_anom:
    st.plotly_chart(charts.intensity_trend(r.monthly, flags), use_container_width=True, config={"displayModeBar": False})
    if flags:
        df = pd.DataFrame(flags)[["month", "stage", "carrier", "intensity", "median_intensity", "unit", "excess_pct", "robust_z", "isolation_forest", "reasons"]]
        df["reasons"] = df.reasons.map("; ".join)
        display_dataframe(df.round(2), use_container_width=True, hide_index=True)
    if r.meta.get("is_reference_plant"):
        st.caption(t("diagnosis.reference_anomaly"))
    with st.expander(t("diagnosis.anomaly_details")):
        st.markdown(t("diagnosis.methods", sigma=an["anomalies"]["noise_sigma_log"],
                      shift=an["anomalies"]["min_detectable_shift_pct"]))
    u = an.get("uci_validation", {})
    if "curve" in u:
        with st.expander(t("diagnosis.uci")):
            st.markdown(t("diagnosis.uci_details", source=u["source"], method=u["method"],
                          sigma=u["noise_sigma_log"], shift=u["min_detectable_shift_pct"],
                          conclusion=u["conclusion"]), unsafe_allow_html=True)
            display_dataframe(pd.DataFrame(u["curve"]).round(3), use_container_width=True, hide_index=True)

with t_bench:
    b = an["benchmark"]
    prods = sorted({x["product"] for x in b["rows"]})
    p = st.radio(t("diagnosis.product"), prods, horizontal=True)
    st.plotly_chart(charts.benchmark_chart(b["rows"], p), use_container_width=True, config={"displayModeBar": False})
    st.markdown(t("diagnosis.harmonisation", details=" · ".join(b["adjustments"][p])))
    st.caption(t("diagnosis.benchmark_source"))
    if b["guard_example"]:
        st.markdown(f'<div class="cl-card cl-alert">{t("diagnosis.boundary_guard")}<br><code>{b["guard_example"]}</code></div>',
                    unsafe_allow_html=True)

