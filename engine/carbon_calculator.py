"""Calculate plant emissions from production activity data."""

import math

from engine.reference import get_emission_factor


def direct_emissions_gas(m3: float) -> float:
    """Return natural-gas emissions in tonnes of CO2."""
    if not math.isfinite(m3) or m3 < 0:
        raise ValueError("Natural gas volume must be a finite, non-negative value.")
    ncv = get_emission_factor("natural_gas_ncv")["value"]
    co2_factor = get_emission_factor("natural_gas_co2")["value"]
    return m3 * ncv * co2_factor


def indirect_emissions_electricity(mwh: float) -> float:
    """Return electricity emissions in tonnes of CO2."""
    if not math.isfinite(mwh) or mwh < 0:
        raise ValueError("Electricity use must be a finite, non-negative value.")
    factor = get_emission_factor("grid_electricity_egypt")["value"]
    return mwh * factor


def to_mwh(value: float, unit: str) -> float:
    """Convert MWh or kWh to MWh."""
    normalized_unit = unit.strip().lower()
    if normalized_unit == "mwh":
        return value
    if normalized_unit == "kwh":
        return value / 1000
    raise ValueError(f"Unsupported electricity unit: {unit!r}.")


def emissions_per_tonne(
    direct_t: float,
    indirect_t: float | None,
    tonnes: float,
    include_indirect: bool = False,
) -> float:
    """Return emissions per tonne of product."""
    if not math.isfinite(tonnes) or tonnes <= 0:
        raise ValueError("Production tonnes must be a finite value greater than zero.")
    emissions = direct_t
    if include_indirect:
        if indirect_t is None:
            raise ValueError("Indirect emissions are required when they are included.")
        emissions += indirect_t
    return emissions / tonnes
