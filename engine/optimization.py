"""Optimization placeholder."""
"""What-if scenarios. Re-runs the SAME engine with a changed input.
Lever sizes come from data/reference/levers.csv and are ASSUMPTIONS."""
import pandas as pd
from schemas.calculation_schema import CalculationInput
from engine.reference import REF
from engine.pipeline import run


def load_levers() -> list[dict]:
    return pd.read_csv(REF / "levers.csv").to_dict("records")


def evaluate_lever(data: CalculationInput, lever: dict, include_indirect: bool = False) -> dict:
    baseline = run(data, include_indirect)
    changed = data.model_copy(deep=True)
    measurement = getattr(changed, lever["field"])
    if measurement.value is None:
        raise ValueError(f"cannot apply lever to missing field {lever['field']}")
    measurement.value *= 1 - lever["reduction_pct"] / 100
    after = run(changed, include_indirect)
    saving = baseline.cost_per_tonne_actual_eur - after.cost_per_tonne_actual_eur
    return {
        "lever": lever["name"],
        "reduction_pct": lever["reduction_pct"],
        "emissions_per_tonne_before": baseline.emissions_per_tonne_actual,
        "emissions_per_tonne_after": after.emissions_per_tonne_actual,
        "cost_per_tonne_before_eur": baseline.cost_per_tonne_actual_eur,
        "cost_per_tonne_after_eur": after.cost_per_tonne_actual_eur,
        "saving_per_tonne_eur": saving,
        "saving_shipment_eur": saving * data.shipment_tonnes if data.shipment_tonnes else None,
        "source_status": lever["source_status"],
    }


def rank_levers(data: CalculationInput, include_indirect: bool = False) -> list[dict]:
    """All levers, biggest saving first."""
    results = [evaluate_lever(data, l, include_indirect) for l in load_levers()]
    return sorted(results, key=lambda r: r["saving_per_tonne_eur"], reverse=True)


def price_sensitivity(data: CalculationInput, prices: list[float],
                      include_indirect: bool = False) -> list[dict]:
    """Cost per tonne (actual vs default) under different certificate prices."""
    out = run(data, include_indirect)
    rows = []
    for p in prices:
        a = out.certificates_per_tonne_actual * p
        d = out.certificates_per_tonne_default * p
        rows.append({"price_eur": p, "actual_cost_per_tonne_eur": a,
                     "default_cost_per_tonne_eur": d, "saving_per_tonne_eur": d - a})
    return rows