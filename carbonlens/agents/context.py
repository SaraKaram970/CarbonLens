"""Compact JSON of pipeline results — the ONLY numbers the LLM sees."""
from __future__ import annotations

from carbonlens.config import cfg


def _r(x, n=1):
    try:
        return round(float(x), n)
    except (TypeError, ValueError):
        return x


def compact_context(res) -> dict:
    an = res.analysis or {}
    m = res.monthly
    ctx = {
        "plant": cfg("reference_plant")["name"] if res.meta.get("is_reference_plant") else res.factory.installation.get("installation_name_en", res.meta.get("source")),
        "data_note": ("Annual CBAM totals and the implied production are calibration artefacts: report CBAM only per tonne and per shipment, and never state an annual production tonnage. Monthly activity data are SIMULATED (reference plant calibrated to Ezz Steel public data; not Ezz's own data). "
                      "Prices and BCG figures are 'From project brief — unverified'. Grid factor IFI OM is Review."
                      if res.meta.get("is_reference_plant") else "Uploaded factory data; see data_type per value."),
        "kpis": {k: {"value": _r(d.value), "unit": d.unit, "data_type": d.data_type, "boundary": d.boundary} for k, d in res.kpis.items()
                 if not (k == "production_t" and res.meta.get("is_reference_plant"))},   # implied production: methodology view only
        "pcf_kg_per_t": {p: {"total": _r(d["value"], 0), "scope1": _r(d["scope1"], 0), "scope2": _r(d["scope2"], 0), "scope3": _r(d["scope3"], 0),
                             "data_type": d["data_type"], "boundary": d["boundary_note"]} for p, d in res.pcf.items()},
        "grid_factor": {"id": res.meta["grid_id"], "kg_per_kwh": _r(res.meta["grid_value"], 4)},
        "monthly": [{"month": r.month, "production_t": _r(r.production_t, 0), "onsite_tco2e": _r(r.onsite_t, 0), "total_tco2e": _r(r.total_t, 0),
                     "onsite_intensity_kg_t": _r(r.onsite_intensity_kg_t, 0), "elec_kwh_per_t": _r(r.elec_kwh_per_t, 0),
                     "ng_gj_per_t": _r(r.ng_gj_per_t, 2), "data_type": r.data_type} for r in m.itertuples()],
        "cbam": {},
    }
    for p, c in res.cbam.items():
        if "error" in c:
            continue
        ctx["cbam"][p] = {
            "cn_code": c["cn_code"], "certificate_price_eur": c["price"], "certificate_price_label (applies to the price only)": c["price_label"], "markup": c["markup"], "cbam_factor": c["cbam_factor"],
            "default": {"see": _r(c["default"]["see"], 3), "benchmark": c["default"]["benchmark"]["value"], "benchmark_route": c["default"]["benchmark"]["route"],
                        "sefa": _r(c["default"]["sefa"], 3), "cost_eur_per_t": _r(c["default"]["cost_per_t"], 2),
                        "cost_per_shipment_eur": _r(c["default"]["cost_per_shipment"], 0), "data_type": "Literature (regulatory default)"},
            "actual": {"see": _r(c["actual"]["see"], 3), "onsite_direct": _r(c["actual"]["direct_onsite"], 3),
                       "pellet_emissions_tco2e_per_t_product": _r(c["actual"]["precursor_emissions"], 3), "pellets_t_per_t_product": _r(c["actual"]["pellets_per_t"], 3), "pellet_see_tco2e_per_t_pellets": _r(c["actual"]["pellets_see"], 3), "pellet_basis": c["actual"]["pellets_basis"],
                       "benchmark_chain": _r(c["actual"]["chain"]["sum"], 3), "sefa": _r(c["actual"]["sefa"], 3),
                       "cost_eur_per_t": _r(c["actual"]["cost_per_t"], 2),
                       "cost_per_shipment_eur": _r(c["actual"]["cost_per_shipment"], 0), "data_type": "Calculated estimate from Simulated data"},
            "saving_eur_per_t": _r(c["difference_per_t"], 2), "emissions_effect_eur_per_t": _r(c["drivers"]["emissions_effect_per_t"], 2),
            "benchmark_effect_eur_per_t": _r(c["drivers"]["benchmark_effect_per_t"], 2),
            "shipment_t": _r(c["tonnes"], 0), "saving_per_shipment_eur": _r(c["difference_per_shipment"], 0),
            "pellet_lever": {"cost_now_eur_per_t": _r(c["pellet_lever"]["cost_now"], 2),
                             "cost_if_pellets_zero_eur_per_t": _r(c["pellet_lever"]["cost_floor_zero_pellets"], 2),
                             "max_saving_eur_per_t": _r(c["pellet_lever"]["max_saving_per_t"], 2),
                             "note": "Biggest remaining CBAM lever: supplier (verified) emissions data for purchased pellets; "
                                     "floor assumes zero pellet emissions — real value depends on the supplier SEE. Readiness item G5.2."},
            "pellets_annex_iv_cost_eur_per_t": _r(c["sensitivity"]["pellets_annex_iv_cost_per_t"], 2),
            "bcg_reference": {"verified": c["bcg"]["verified"], "default": c["bcg"]["default"], "label": c["bcg"]["label"]},
        }
    if an:
        h = an["hotspots"]
        ctx["hotspots"] = {"by_stage": [{"stage": r.stage, "tco2e": _r(r.tco2e, 0), "share_pct": _r(r.share * 100)} for r in h["stage"].itertuples()],
                           "highest_month_total": h["highest_month_total"], "highest_month_intensity": h["highest_month_intensity"],
                           "drivers_highest_total": _round(h["drivers_highest_total"]), "drivers_highest_intensity": _round(h["drivers_highest_intensity"])}
        ctx["anomalies"] = [{k: _r(v, 1) if isinstance(v, float) else v for k, v in f.items()} for f in an["anomalies"]["flags"]]
        rd = an["readiness"]
        ctx["readiness"] = {"score_pct": _r(rd["score_pct"], 0), "label": rd["label"],
                            "gaps": [f"{g['item_id']} {g['item']} ({g['status']})" for g in rd["gaps"]]}
        ctx["benchmark_t_per_t_crude_steel"] = [{k: (_r(v, 2) if isinstance(v, float) else v) for k, v in b.items() if k in ("product", "route", "plant", "benchmark")}
                                                for b in an["benchmark"]["rows"]]
        ctx["top_options"] = [{"rank": o["rank"], "name": o["name"], "reduction_tco2e_per_yr": _r(o["reduction_t"], 0),
                               "cbam_saving_eur_per_t": {p: _r(-v, 2) for p, v in o["cbam_delta_per_t"].items()},
                               "energy_saving_eur": None if o["energy_saving_eur"] is None else _r(o["energy_saving_eur"], 0),
                               "cost_status": o["cost_status"]} for o in an["priorities"]]
    return ctx


def _round(d: dict) -> dict:
    out = {}
    for k, v in d.items():
        if isinstance(v, float):
            out[k] = _r(v, 1)
        elif isinstance(v, list):
            out[k] = [{kk: _r(vv, 1) if isinstance(vv, float) else vv for kk, vv in x.items()} for x in v]
        else:
            out[k] = v
    return out
