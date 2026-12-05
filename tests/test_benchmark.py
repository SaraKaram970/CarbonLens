import pytest
from schemas.calculation_schema import CalculationInput, Measurement
from engine.benchmark import emissions_by_source, hotspots, compare_to_reference
from engine.pipeline import BlockedByValidation


def make(**kw):
    base = dict(cn_code="7208", production=Measurement(value=1000, unit="tonne"),
                natural_gas=Measurement(value=1_000_000, unit="m3"),
                electricity=Measurement(value=450, unit="MWh"))
    base.update(kw)
    return CalculationInput(**base)


def test_gas_emissions_by_hand():
    # 1,000,000 m3 * 0.000036 TJ/m3 * 56.1 tCO2/TJ = 2019.6
    assert emissions_by_source(make())["natural_gas"] == pytest.approx(2019.6)


def test_hotspots_exclude_electricity_by_default():
    rows = hotspots(emissions_by_source(make()))
    assert [r["source"] for r in rows] == ["natural_gas"]
    assert rows[0]["share_pct"] == pytest.approx(100)


def test_hotspots_with_indirect_sorted_and_sum_100():
    rows = hotspots(emissions_by_source(make()), include_indirect=True)
    assert rows[0]["tco2"] >= rows[1]["tco2"]
    assert sum(r["share_pct"] for r in rows) == pytest.approx(100)


def test_missing_gas_blocks():
    with pytest.raises(BlockedByValidation):
        emissions_by_source(make(natural_gas=Measurement(value=None, unit="m3")))


def test_compare_to_reference():
    r = compare_to_reference(2.0, 4.0, 1.0)
    assert r["vs_default_pct"] == pytest.approx(-50)
    assert r["vs_benchmark_pct"] == pytest.approx(100)
    assert r["above_benchmark"] is True