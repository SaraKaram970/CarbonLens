import pytest

from carbonlens.config import ref_value
from carbonlens.pipeline import Overrides, run_pipeline


def test_pcf_structure(results):
    for p, d in results.pcf.items():
        assert d["value"] == pytest.approx(d["scope1"] + d["scope2"] + d["scope3"])
        assert d["data_type"] == "Simulated"
        assert d["boundary"] == "EPD_cradle_to_gate"
    assert results.pcf["HRC"]["value"] > results.pcf["Rebar"]["value"]


def test_pcf_at_epd_grid_reproduces_epd():
    """With the EPD's own grid factor the annual PCF returns to the EPD A1-A3 (simulation noise ≤ 3 %)."""
    r = run_pipeline(overrides=Overrides(grid_id="EG_GRID_EPD_GABI", run_analysis=False))
    assert r.pcf["HRC"]["value"] == pytest.approx(ref_value("EZZ_HRC_A1A3"), rel=0.03)
    assert r.pcf["Rebar"]["value"] == pytest.approx(ref_value("EZZ_REBAR_A1A3"), rel=0.03)


def test_scope_totals_match_emissions(results):
    em = results.emissions
    assert results.kpis["total_tco2e"].value == pytest.approx(em.tco2e.sum())
    assert results.audit.get("SCOPE1_TOTAL").value == pytest.approx(em[em.scope == 1].tco2e.sum())


def test_every_audit_record_has_formula(results):
    t = results.audit.table()
    assert (t.formula.str.len() > 0).all()
