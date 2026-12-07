import pytest

from engine.pipeline import BlockedByValidation, run
from engine.validation import validate
from schemas.calculation_schema import CalculationInput, Measurement


def complete_data() -> CalculationInput:
    return CalculationInput(
        cn_code="7208",
        production=Measurement(value=1000, unit="t"),
        natural_gas=Measurement(value=1_000_000, unit="m3"),
        electricity=Measurement(value=450, unit="MWh"),
        shipment_tonnes=10_000,
    )


def test_complete_data_passes_validation() -> None:
    assert validate(complete_data()) == []


def test_missing_gas_blocks_validation_and_run() -> None:
    data = complete_data()
    data.natural_gas = Measurement(unit="m3")
    assert any(issue.field == "natural_gas" for issue in validate(data))
    with pytest.raises(BlockedByValidation):
        run(data)


def test_unknown_unit_is_suspect() -> None:
    data = complete_data()
    data.production = Measurement(value=1000, unit="kg")
    assert any(
        issue.field == "production" and issue.status == "suspect"
        for issue in validate(data)
    )


def test_negative_measurement_is_suspect() -> None:
    data = complete_data()
    data.natural_gas = Measurement(value=-1, unit="m3")
    assert any(
        issue.field == "natural_gas" and issue.status == "suspect"
        for issue in validate(data)
    )


def test_synthetic_end_to_end_case_excludes_indirect_emissions() -> None:
    result = run(complete_data())
    assert result.emissions_per_tonne_actual < result.emissions_per_tonne_default
    assert result.cost_per_tonne_actual_eur < result.cost_per_tonne_default_eur
    assert result.shipment_saving_eur == pytest.approx(
        result.saving_per_tonne_eur * 10_000
    )
    assert result.indirect_included is False


def test_including_indirect_emissions_requires_electricity() -> None:
    data = complete_data()
    data.electricity = Measurement()
    with pytest.raises(BlockedByValidation) as error:
        run(data, include_indirect=True)
    assert any(issue.field == "electricity" for issue in error.value.issues)
