"""The single point where the AI agents call the calculation engine (Person A).

The engine lives on branch ``feat/engine-core`` and owns:

* ``schemas.calculation_schema.CalculationInput`` / ``Measurement`` / ``Issue``
* ``engine.validation.validate`` and ``is_blocking``
* ``engine.pipeline.run`` and ``BlockedByValidation``
* ``engine.reference`` (CBAM defaults, benchmarks, emission factors)
* ``engine.optimization.evaluate_lever``

This module re-implements none of it. It imports those names lazily so the
agents can be developed and tested before that branch is merged; until then
every call raises :class:`EngineUnavailable` and the agent reports that the
calculation step is pending instead of guessing numbers.
"""

from __future__ import annotations

import importlib
from typing import Any


class EngineUnavailable(RuntimeError):
    """The calculation engine (feat/engine-core) is not importable here."""


def _load(module: str, *names: str) -> tuple[Any, ...]:
    try:
        loaded = importlib.import_module(module)
        return tuple(getattr(loaded, name) for name in names)
    except (ImportError, AttributeError) as error:
        raise EngineUnavailable(
            f"{module}.{'/'.join(names)} is not available ({error}). "
            "Merge branch feat/engine-core to enable calculations."
        ) from error


def engine_available() -> bool:
    try:
        _load("engine.pipeline", "run")
        _load("schemas.calculation_schema", "CalculationInput")
        return True
    except EngineUnavailable:
        return False


def build_input(fields: dict[str, Any]) -> Any:
    """Build the engine's ``CalculationInput`` from approved field values.

    ``fields`` maps field name to either a plain value (cn_code, year,
    price_period, shipment_tonnes) or ``{"value": float, "unit": str}``.
    """
    CalculationInput, Measurement = _load("schemas.calculation_schema", "CalculationInput", "Measurement")
    payload: dict[str, Any] = {}
    for key in ("cn_code", "year", "price_period", "shipment_tonnes"):
        if fields.get(key) is not None:
            payload[key] = fields[key]
    for key in ("production", "natural_gas", "electricity"):
        measurement = fields.get(key)
        if measurement is not None:
            payload[key] = Measurement(value=measurement.get("value"), unit=measurement.get("unit"))
    return CalculationInput(**payload)


def validate(fields: dict[str, Any]) -> list[dict[str, str]]:
    """Run ``engine.validation.validate`` and return its issues as dicts."""
    (validate_fn,) = _load("engine.validation", "validate")
    return [issue.model_dump() for issue in validate_fn(build_input(fields))]


def run(fields: dict[str, Any], include_indirect: bool = False) -> dict[str, Any]:
    """Run ``engine.pipeline.run``; validation issues come back as ``{"blocked": [...]}``."""
    run_fn, Blocked = _load("engine.pipeline", "run", "BlockedByValidation")
    try:
        return run_fn(build_input(fields), include_indirect).model_dump()
    except Blocked as error:
        return {"blocked": [issue.model_dump() for issue in error.issues]}


def default_and_benchmark(cn_code: str, year: int) -> dict[str, Any]:
    (fn,) = _load("engine.reference", "get_default_and_benchmark")
    return fn(cn_code, year)


def cn_row(cn_code: str) -> dict[str, Any]:
    (fn,) = _load("engine.reference", "get_cn_row")
    return fn(cn_code)


def emission_factor(name: str) -> dict[str, Any]:
    (fn,) = _load("engine.reference", "get_emission_factor")
    return fn(name)


def emissions_by_source(fields: dict[str, Any]) -> dict[str, float]:
    """tCO2 per source from ``engine.benchmark.emissions_by_source``."""
    (fn,) = _load("engine.benchmark", "emissions_by_source")
    return fn(build_input(fields))


def hotspots(by_source: dict[str, float], include_indirect: bool = False) -> list[dict[str, Any]]:
    (fn,) = _load("engine.benchmark", "hotspots")
    return fn(by_source, include_indirect)


def compare_to_reference(actual_per_t: float, default_with_markup: float, benchmark: float) -> dict[str, Any]:
    (fn,) = _load("engine.benchmark", "compare_to_reference")
    return fn(actual_per_t, default_with_markup, benchmark)


def evaluate_lever(fields: dict[str, Any], lever: dict[str, Any], include_indirect: bool = False) -> dict[str, Any]:
    """Re-run the engine with one input reduced; see ``engine.optimization.evaluate_lever``.

    ``lever`` = {"name", "field", "reduction_pct", "source_status"}.
    """
    (fn,) = _load("engine.optimization", "evaluate_lever")
    return fn(build_input(fields), lever, include_indirect)
