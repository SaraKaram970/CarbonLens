import pytest

from carbonlens.config import cfg, ref_value
from carbonlens.reference.calibration import calibrate
from carbonlens.reference.simulate_monthly import simulate


def test_calibration_matches_epd():
    cal = calibrate()
    tol = cfg("settings")["tolerances"]["calibration_pcf_rel"]
    for p, c in cal["products"].items():
        assert c["upstream_t_per_t"] > 0
        assert c["rel_error"] <= tol
        assert c["modelled_pcf_epd_grid"] == pytest.approx(ref_value(f"EZZ_{'HRC' if p == 'HRC' else 'REBAR'}_A1A3") / 1000, rel=tol)


def test_implied_production_is_calculated():
    cal = calibrate()
    assert cal["production_data_type"] == "Calculated"
    assert cal["implied_production_t"] == pytest.approx(ref_value("EZZ_ENERGY_2024") / cal["process_model"].energy_gj)


def test_simulation_is_deterministic_and_labelled():
    cal = calibrate()
    a, b = simulate(cal), simulate(cal)
    assert a["energy"].equals(b["energy"])
    for k in ("production", "energy", "materials"):
        assert set(a[k].data_type) == {"Simulated"}
    assert {x["id"] for x in a["anomaly_log"]} == {x["id"] for x in cfg("reference_plant")["simulation"]["anomalies"]}


def test_simulated_energy_matches_ezz_total():
    cal = calibrate()
    s = simulate(cal)
    e = s["energy"]
    gj = e.loc[e.unit == "GJ", "quantity"].sum() + e.loc[e.unit == "MWh", "quantity"].sum() * 3.6
    assert gj == pytest.approx(ref_value("EZZ_ENERGY_2024"), rel=1e-4)
