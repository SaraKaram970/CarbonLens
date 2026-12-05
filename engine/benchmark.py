"""Benchmarking placeholder; no reference values are defined."""
"""Where do the emissions come from, and how do they compare with the reference?"""
from schemas.calculation_schema import CalculationInput
from engine.validation import validate, is_blocking
from engine.pipeline import BlockedByValidation
from engine.carbon_calculator import (direct_emissions_gas,
                                      indirect_emissions_electricity, to_mwh)


def emissions_by_source(data: CalculationInput) -> dict[str, float]:
    """tCO2 per source. Electricity is returned for information; see hotspots()."""
    issues = validate(data)
    if is_blocking(issues):
        raise BlockedByValidation(issues)
    result = {"natural_gas": direct_emissions_gas(data.natural_gas.value)}
    if data.electricity.value is not None:
        mwh = to_mwh(data.electricity.value, data.electricity.unit)
        result["electricity"] = indirect_emissions_electricity(mwh)
    return result


def hotspots(by_source: dict[str, float], include_indirect: bool = False) -> list[dict]:
    """Sources sorted by size, with share in %. Electricity only if include_indirect."""
    items = {k: v for k, v in by_source.items() if include_indirect or k != "electricity"}
    total = sum(items.values())
    if total <= 0:
        raise ValueError("total emissions must be > 0")
    rows = [{"source": k, "tco2": v, "share_pct": v / total * 100} for k, v in items.items()]
    return sorted(rows, key=lambda r: r["tco2"], reverse=True)


def compare_to_reference(actual_per_t: float, default_with_markup: float,
                         benchmark: float) -> dict:
    """Gap of the plant against the default value and the benchmark (in %)."""
    return {
        "vs_default_pct": (actual_per_t - default_with_markup) / default_with_markup * 100,
        "vs_benchmark_pct": (actual_per_t - benchmark) / benchmark * 100,
        "above_benchmark": actual_per_t > benchmark,
    }