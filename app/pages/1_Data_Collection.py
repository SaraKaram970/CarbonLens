"""Module 01 — Smart Factory Data Collection."""
import copy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from app.components.illustrations import line_icon  # noqa: E402
from app.components.i18n import t  # noqa: E402
from app.components.layout import display_dataframe, page, ui_dataframe, ui_text  # noqa: E402
from carbonlens.agents.coordinator import Coordinator  # noqa: E402
from carbonlens.config import cfg, path  # noqa: E402
from carbonlens.ingestion.loaders import RawUpload, _clean_table  # noqa: E402

c = page("Data")
if "coordinator" in st.session_state:
    with st.container(key="use-reference-plant"):
        if st.button(t("data.use_reference"), key="use-reference-plant-button"):
            del st.session_state["coordinator"]
            st.rerun()
tpl = path("templates") / "CarbonLens_Data_Collection_Template.xlsx"
sample_dir = path("factory_inputs") / "test_uploads"
sample_files = sorted(sample_dir.glob("*.csv"))
ref = path("factory_inputs") / "reference_plant_inputs.xlsx"

upload_tab, manual_tab, validation_tab = st.tabs([t("data.title"), t("data.manual"), t("data.validation")])
with upload_tab:
    st.markdown(
        f'<div class="cl-upload-heading"><h2>{t("data.title")}</h2>'
        f'<p>{t("data.subtitle")}</p></div>',
        unsafe_allow_html=True,
    )
    columns = st.columns(3, gap="medium")
    uploaders = []
    cards = [
        ("workbook", "data.workbook", "data.workbook_desc", ["xlsx", "xlsm"], "workbook"),
        ("production", "data.production", "data.production_desc", ["csv"], "table"),
        ("other", "data.other", "data.other_desc", ["csv"], "energy"),
    ]
    for column, (key, title_key, description_key, file_types, icon) in zip(columns, cards):
        title = t(title_key)
        with column:
            with st.container(key=f"cl-upload-card-{key}"):
                st.markdown(
                    f'<div class="cl-upload-icon-tile">{line_icon(icon)}</div>'
                    f'<div class="cl-upload-title">{title}</div><div class="cl-upload-description">{t(description_key)}</div>',
                    unsafe_allow_html=True,
                )
                uploaded = st.file_uploader(
                    title,
                    type=file_types,
                    key=f"factory-upload-{key}",
                    label_visibility="collapsed",
                )
                uploaders.append(uploaded)
                if uploaded is None:
                    status_html = f'<div class="cl-upload-status"><span class="cl-status-dot"></span>{t("data.pending")}</div>'
                else:
                    status_html = (
                        '<div class="cl-upload-status is-uploaded"><span class="cl-status-dot"></span>'
                        f'{t("data.uploaded")} · {ui_text(uploaded.name)}</div>'
                    )
                st.markdown(status_html, unsafe_allow_html=True)

    chosen = [uploaded for uploaded in uploaders if uploaded is not None]
    f = chosen[0] if len(chosen) == 1 else None
    if len(chosen) > 1:
        st.warning(t("data.choose_one"))

    st.markdown(f'<div class="cl-sample-label">{t("data.samples")}</div>', unsafe_allow_html=True)
    sample_columns = st.columns(2 + len(sample_files), gap="small")
    with sample_columns[0]:
        st.download_button(t("data.template"), tpl.read_bytes(), tpl.name, use_container_width=True)
    with sample_columns[1]:
        st.download_button(t("data.reference"), ref.read_bytes(), ref.name, use_container_width=True)
    for column, sample in zip(sample_columns[2:], sample_files):
        with column:
            label = t("data.sample_prefix", name=sample.stem.replace("_", " ").replace("with errors", "CSV"))
            st.download_button("↓ " + label, sample.read_bytes(), sample.name, "text/csv", use_container_width=True)
    st.markdown(
        f'<div class="cl-upload-hint">{t("data.hint")}</div>',
        unsafe_allow_html=True,
    )

    _, action, _ = st.columns([1, 1.5, 1])
    with action:
        validate_clicked = st.button(
            t("data.validate"),
            type="primary",
            use_container_width=True,
            disabled=f is None,
            key="validate-factory-upload",
        )
    if validate_clicked and f is not None:
        with st.spinner(t("data.running")):
            st.session_state["coordinator"] = Coordinator(f, f.name)
            st.session_state.pop("answers", None)
        st.rerun()

    with st.expander(t("data.error_samples")):
        st.markdown(f"**{t('data.load_errors')}**")
        for sample in sample_files:
            if st.button(t("data.load_sample", name=sample.name), use_container_width=True):
                st.session_state["coordinator"] = Coordinator(sample)
                st.rerun()

with manual_tab:
    st.markdown(t("data.manual_hint"))
    sch = cfg("template_schema")
    lists = sch["lists"]
    ecols = [x["key"] for x in sch["sheets"]["Energy"]["columns"]]
    pcols = [x["key"] for x in sch["sheets"]["Production"]["columns"]]
    data_type_options = [value for value in lists["data_type"] if value.casefold() != "simulated"]
    prod0 = pd.DataFrame([{"month": "2026-01", "product": "HRC", "cn_code": "7208 39 00", "quantity_produced": None, "unit": "t",
                           "quantity_exported_eu": None, "destination_country": "", "data_type": "Actual", "evidence_file": ""}], columns=pcols)
    en0 = pd.DataFrame([{"month": "2026-01", "stage": "EAF", "carrier": "electricity", "quantity": None, "unit": "MWh",
                         "calorific_basis": "not applicable", "meter_id": "", "data_type": "Actual", "evidence_file": ""}], columns=ecols)
    cc = st.column_config
    prod = st.data_editor(prod0, num_rows="dynamic", use_container_width=True, key="man_prod", column_config={
        "product": cc.SelectboxColumn(options=lists["product"]), "unit": cc.SelectboxColumn(options=lists["mass_unit"]),
        "data_type": cc.SelectboxColumn(options=data_type_options)})
    en = st.data_editor(en0, num_rows="dynamic", use_container_width=True, key="man_en", column_config={
        "stage": cc.SelectboxColumn(options=lists["stage"]), "carrier": cc.SelectboxColumn(options=lists["energy_carrier"]),
        "unit": cc.SelectboxColumn(options=lists["energy_unit"]), "calorific_basis": cc.SelectboxColumn(options=lists["calorific_basis"]),
        "data_type": cc.SelectboxColumn(options=data_type_options)})
    if st.button(t("data.manual_validate"), type="primary"):
        up = RawUpload(installation={}, source_name="manual entry")
        up.tables["Production"] = _clean_table(prod.copy(), sch["sheets"]["Production"]["columns"], 1)
        up.tables["Energy"] = _clean_table(en.copy(), sch["sheets"]["Energy"]["columns"], 1)
        for sheet in ("Materials", "Precursors"):
            up.tables[sheet] = _clean_table(pd.DataFrame(), sch["sheets"][sheet]["columns"], 1)
        st.session_state["coordinator"] = Coordinator(upload=up)
        st.rerun()

with validation_tab:
    r = c.results
    out = c.data_agent.run()
    st.info(ui_text(out.text))
    df = out.data["issues"]
    n = df.severity.value_counts()
    m1, m2, m3, m4 = st.columns(4)
    m1.metric(t("data.errors"), int(n.get("error", 0)))
    m2.metric(t("data.warnings"), int(n.get("warning", 0)))
    m3.metric(t("data.info"), int(n.get("info", 0)))
    m4.metric(t("data.excluded"), r.factory.excluded_rows)

    qs = [issue for issue in r.issues if issue.question and issue.options]
    if qs:
        st.markdown(f"#### {t('data.clarifications')}")
        st.caption(t("data.clarifications_hint"))
        answers = {}
        for j, q in enumerate(qs):
            answers[j] = st.selectbox(ui_text(q.question), [t("data.choose")] + list(q.options), key=f"q{j}")
        if st.button(t("data.apply"), type="primary"):
            up = copy.deepcopy(c.upload)
            applied = 0
            for j, q in enumerate(qs):
                value = answers[j]
                if value == t("data.choose") or q.row is None or q.sheet not in up.tables:
                    continue
                table = up.tables[q.sheet]
                table.loc[table["_row"] == q.row, q.column] = value
                applied += 1
            st.session_state["coordinator"] = Coordinator(upload=up)
            st.toast(t("data.applied", count=applied))
            st.rerun()

    def _sev(value):
        return {"error": "color:#ec6b5c;font-weight:700", "warning": "color:#e3a63f;font-weight:700"}.get(value, "color:#74b3ce")

    st.markdown(f"#### {t('data.findings')}")
    clean_issues = ui_dataframe(df.drop(columns=["options"]))
    st.dataframe(clean_issues.style.map(_sev, subset=["severity"]), use_container_width=True, hide_index=True)
    st.markdown(f"#### {t('data.preview')}")
    p1, p2, p3 = st.tabs([t("data.production_tab"), t("data.energy_tab"), t("data.materials_tab")])
    with p1:
        display_dataframe(r.factory.production, use_container_width=True, hide_index=True)
    with p2:
        display_dataframe(r.factory.energy, use_container_width=True, hide_index=True)
    with p3:
        display_dataframe(r.factory.materials, use_container_width=True, hide_index=True)
