import pytest

from carbonlens.normalize.boundary import BoundaryMismatch, Bounded, compare


def test_mismatch_raises():
    with pytest.raises(BoundaryMismatch):
        compare(Bounded(2.28, "t CO2e/t", "EPD_cradle_to_gate", "PCF"), Bounded(1.66, "t CO2e/t crude steel", "Worldsteel_crude_steel", "ws"))


def test_same_boundary_compares():
    assert compare(Bounded(2.0, "t", "CBAM_direct"), Bounded(1.5, "t", "CBAM_direct")) == pytest.approx(0.5)


def test_benchmark_uses_harmonised_values(results):
    b = results.analysis["benchmark"]
    assert b["guard_example"] and "harmonisation" in b["guard_example"]
    assert all(r["unit"] == "t CO2e/t crude steel" for r in b["rows"])
