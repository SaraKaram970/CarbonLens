import pytest
from schemas.calculation_schema import CalculationInput, Measurement
from engine.optimization import rank_levers, evaluate_lever, price_sensitivity, load_levers
from engine.pipeline import run


def make(**kw):
    base = dict(cn_code="7208", production=Measurement(value=1000, unit="tonne"),
                natural_gas=Measurement(value=1_000_000, unit="m3"),
                electricity=Measurement(value=450, unit="MWh"), shipment_tonnes=10_000)
    base.update(kw)
    return CalculationInput(**base)


def test_levers_are_ranked_biggest_saving_first():
    r = rank_levers(make())
    savings = [x["saving_per_tonne_eur"] for x in r]
    assert savings == sorted(savings, reverse=True)
    assert r[0]["reduction_pct"] == 20


def test_10pct_gas_reduction_by_hand():
    # emissions 2.0196 -> 1.81764 ; certs 0.68385 -> 0.48189 ; saving = 0.20196 * 75.36
    lever = {"name": "x", "field": "natural_gas", "reduction_pct": 10, "source_status": "test"}
    r = evaluate_lever(make(), lever)
    assert r["saving_per_tonne_eur"] == pytest.approx(0.20196 * 75.36, abs=0.01)
    assert r["saving_shipment_eur"] == pytest.approx(r["saving_per_tonne_eur"] * 10_000)


def test_input_is_not_modified():
    data = make()
    rank_levers(data)
    assert data.natural_gas.value == 1_000_000


def test_lever_on_missing_field_raises():
    data = make(electricity=Measurement(value=None, unit="MWh"))
    with pytest.raises(ValueError):
        evaluate_lever(data, {"name": "e", "field": "electricity", "reduction_pct": 10, "source_status": "t"})


def test_price_sensitivity_matches_pipeline_at_base_price():
    out = run(make())
    row = price_sensitivity(make(), [75.36])[0]
    assert row["actual_cost_per_tonne_eur"] == pytest.approx(out.cost_per_tonne_actual_eur)
    assert row["default_cost_per_tonne_eur"] == pytest.approx(out.cost_per_tonne_default_eur)


def test_levers_file_loads():
    assert len(load_levers()) >= 1