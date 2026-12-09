"""Module 06 — Reports & Continuous Monitoring, audit trail explorer, CSV/PDF export."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import streamlit as st  # noqa: E402

from app.components.data_badge import badge, boundary_label  # noqa: E402
from app.components.i18n import t  # noqa: E402
from app.components.layout import display_dataframe, page, require_results, ui_text  # noqa: E402
from carbonlens.config import cfg  # noqa: E402
from carbonlens.reporting import export, reports  # noqa: E402

c = page("Reports")
require_results(c)
r = c.results

t1, t2, t3 = st.tabs([t("reports.reports"), t("reports.audit"), t("reports.methodology")])
with t1:
    a, b = st.columns([2, 1])
    kind = a.selectbox(t("reports.report"), list(reports.REPORTS), format_func=lambda k: t(f"reports.name.{k}"))
    use_ai = b.toggle(t("reports.summary_toggle"), value=False, help=t("reports.summary_help"))
    rep = reports.build(r, kind, use_ai)
    st.markdown(f"### {t(f'reports.name.{kind}')}")
    st.caption(t("reports.plant_grid", plant=ui_text(rep["meta"]["plant"]), grid=ui_text(rep["meta"]["grid_factor"])))
    st.markdown(ui_text(f'<div class="cl-card">{rep["narrative"]}</div>'), unsafe_allow_html=True)
    with st.expander(t("reports.preview_tables")):
        for name, df in rep["tables"]:
            st.markdown(f"**{name}**")
            display_dataframe(df, use_container_width=True, hide_index=True)
    d1, d2 = st.columns(2)
    d1.download_button(t("reports.download_csv"), export.to_csv_zip(rep), f"carbonlens_{kind}.zip", "application/zip", use_container_width=True)
    d2.download_button(t("reports.download_pdf"), export.to_pdf(rep), f"carbonlens_{kind}.pdf", "application/pdf", use_container_width=True, type="primary")

with t2:
    st.caption(t("reports.audit_hint"))
    tbl = r.audit.table()
    cat = st.multiselect(t("reports.category"), sorted(tbl.category.unique()), default=[])
    view = tbl[tbl.category.isin(cat)] if cat else tbl
    sel = st.selectbox(t("reports.number"), view.id, format_func=lambda i: f"{i} — {tbl.set_index('id').loc[i, 'label']}")
    rec = r.audit.get(sel)
    val = f"{rec.value:,.4f}" if isinstance(rec.value, float) and abs(rec.value) < 100 else f"{rec.value:,.0f}" if isinstance(rec.value, (int, float)) else str(rec.value)
    notes_html = t("reports.audit_notes", notes=rec.notes) if rec.notes else ""
    st.markdown(ui_text(t("reports.audit_card", category=rec.category, label=rec.label, value=val, unit=rec.unit,
                          badge=badge(rec.data_type), boundary=boundary_label(rec.boundary),
                          formula=rec.formula, notes_html=notes_html)), unsafe_allow_html=True)
    inp = r.audit.inputs_table(sel)
    if not inp.empty:
        st.markdown(f"**{t('reports.inputs')}**")
        display_dataframe(inp, use_container_width=True, hide_index=True)
        linked = [i for i in inp.ref_id if i in r.audit.records]
        if linked:
            st.caption(t("reports.calculated_inputs") + ", ".join(linked))
    st.markdown(f"**{t('reports.all_records')}**")
    display_dataframe(view, use_container_width=True, hide_index=True)
    st.download_button(t("reports.download_audit"), tbl.to_csv(index=False).encode(), "carbonlens_audit_trail.csv", "text/csv")

with t3:
    rp = cfg("reference_plant")
    st.markdown(f"#### {t('reports.methodology_intro')}")
    cap = rp["public_capacity_reference"]
    if r.meta.get("is_reference_plant"):
        detail = t(
            "reports.implied_detail",
            production=r.calibration["implied_production_t"],
            capacity=cap["value_mt_per_yr"],
            label=cap["label"],
            status=cap["verification_status"],
            note=" ".join(rp["implied_production_note"].split()),
            shipment=cfg("settings")["reporting"]["shipment_t"],
        )
        st.markdown(f'<div class="cl-insight"><b class="cl-insight-h">{detail}</b></div>', unsafe_allow_html=True)
        st.caption(t("reports.audit_calibration"))
    else:
        st.markdown(t("reports.uploaded_detail"))
    st.markdown(t("reports.methodology_docs"))
    st.markdown(t("reports.pending_verification"))
