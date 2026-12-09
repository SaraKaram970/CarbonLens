import pytest

from carbonlens.normalize.units import UnitClarification, normalise_energy, to_gj, to_kwh, to_tonnes


def test_electricity_units():
    assert to_kwh(1.5, "MWh") == pytest.approx(1500)
    assert to_kwh(1, "GJ") == pytest.approx(1 / 0.0036)


def test_mass_units():
    assert to_tonnes(2500, "kg") == pytest.approx(2.5)
    assert to_tonnes(1.2, "kt") == pytest.approx(1200)


def test_missing_unit_asks_question():
    with pytest.raises(UnitClarification) as e:
        to_kwh(12000, None)
    assert "kWh or MWh" in e.value.question


def test_unknown_mass_unit_is_not_guessed():
    with pytest.raises(UnitClarification):
        to_tonnes(5, "tons")


def test_hhv_needs_clarification():
    with pytest.raises(UnitClarification):
        to_gj(100, "GJ", "natural_gas", "HHV")


def test_volume_needs_property():
    with pytest.raises(UnitClarification):
        to_gj(1000, "m3", "natural_gas", "LHV")


def test_mmbtu_and_mass_ncv():
    assert to_gj(1, "MMBtu", "natural_gas", "LHV") == pytest.approx(1.055056)
    assert to_gj(1, "t", "natural_gas", "LHV") == pytest.approx(48.0)


def test_normalise_energy_routes_by_carrier():
    assert normalise_energy(2, "MWh", "electricity", None) == (pytest.approx(2000), "kWh")
    v, u = normalise_energy(10, "GJ", "natural_gas", "LHV")
    assert (v, u) == (pytest.approx(10), "GJ")
