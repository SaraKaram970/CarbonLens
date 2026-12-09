"""Highlighted insight: the purchased-pellet supplier-data lever (numbers from the CBAM engine)."""
from __future__ import annotations

import streamlit as st

from app.components.i18n import t
from carbonlens.config import cfg


def supplier_item(evidence) -> dict:
    """Readiness checklist row for supplier emissions data (id in settings.reporting.supplier_data_item)."""
    iid = cfg("settings")["reporting"]["supplier_data_item"]
    rows = [e for e in evidence.to_dict("records") if e.get("item_id") == iid] if evidence is not None and not evidence.empty else []
    return rows[0] if rows else {"item_id": iid, "item": "Supplier emissions data", "status": "Missing"}


def pellet_insight(cb: dict, evidence, product: str, link: bool = True) -> None:
    lv = cb["pellet_lever"]
    it = supplier_item(evidence)
    st.markdown(
        f'<div class="cl-insight"><b class="cl-insight-h">{t("insight.head", now=lv["cost_now"], floor=lv["cost_floor_zero_pellets"], product=product)}</b><br>'
        f'{t("insight.body", pellets=cb["actual"]["pellets_per_t"], see=cb["actual"]["pellets_see"], emissions=cb["actual"]["precursor_emissions"], saving=lv["max_saving_per_t"])}'
        f'<div class="cl-insight-n">{t("insight.checklist", item_id=it["item_id"], item=it["item"], status=it.get("status") or "Missing")}</div></div>',
        unsafe_allow_html=True)
    if link:
        st.page_link("pages/4_CBAM_Intelligence.py", label=t("insight.link", item_id=it["item_id"]))
