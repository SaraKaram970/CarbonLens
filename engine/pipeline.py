"""Run a validated CarbonLens CBAM cost calculation."""

from schemas.calculation_schema import CalculationInput, CalculationOutput, Issue

from engine.carbon_calculator import (
    direct_emissions_gas,
    emissions_per_tonne,
    indirect_emissions_electricity,
    to_mwh,
)
from engine.cbam_cost import certificates_per_tonne, cost_per_tonne
from engine.reference import (
    get_cbam_factor,
    get_certificate_price,
    get_default_and_benchmark,
    get_emission_factor,
)
from engine.validation import is_blocking, validate


class BlockedByValidation(Exception):
    """Raised when input issues prevent a calculation."""

    def __init__(self, issues: list[Issue]) -> None:
        self.issues = issues
        super().__init__("Calculation blocked by input validation.")


def run(
    data: CalculationInput, include_indirect: bool = False
) -> CalculationOutput:
    """Calculate actual and default CBAM certificate costs."""
    issues = validate(data)
    if include_indirect and data.electricity.value is None:
        issues.append(
            Issue(
                field="electricity",
                status="missing",
                message="Electricity data is required when indirect emissions are included.",
            )
        )
    if is_blocking(issues):
        raise BlockedByValidation(issues)

    production_tonnes = data.production.value
    gas_volume = data.natural_gas.value
    if production_tonnes is None or gas_volume is None:
        raise BlockedByValidation(validate(data))

    direct_t = direct_emissions_gas(gas_volume)
    indirect_t: float | None = None
    audit: list[str] = []

    gas_ncv = get_emission_factor("natural_gas_ncv")
    gas_co2 = get_emission_factor("natural_gas_co2")
    audit.append(
        f"emission_factors.csv: natural_gas_ncv={gas_ncv['value']} {gas_ncv['unit']} "
        f"({gas_ncv['source_status']})"
    )
    audit.append(
        f"emission_factors.csv: natural_gas_co2={gas_co2['value']} {gas_co2['unit']} "
        f"({gas_co2['source_status']})"
    )

    if data.electricity.value is not None:
        if data.electricity.unit is None:
            raise BlockedByValidation(
                [
                    Issue(
                        field="electricity",
                        status="missing",
                        message="Electricity unit is required when electricity use is provided.",
                    )
                ]
            )
        electricity_mwh = to_mwh(data.electricity.value, data.electricity.unit)
        indirect_t = indirect_emissions_electricity(electricity_mwh)
        electricity_factor = get_emission_factor("grid_electricity_egypt")
        audit.append(
            f"emission_factors.csv: grid_electricity_egypt="
            f"{electricity_factor['value']} {electricity_factor['unit']} "
            f"({electricity_factor['source_status']})"
        )

    emissions_actual = emissions_per_tonne(
        direct_t, indirect_t, production_tonnes, include_indirect
    )
    reference = get_default_and_benchmark(data.cn_code, data.year)
    cbam_factor = get_cbam_factor(data.year)
    price = get_certificate_price(data.price_period)

    certs_default = certificates_per_tonne(
        reference["default_with_markup"],
        reference["benchmark"],
        cbam_factor,
        markup=0.0,
    )
    certs_actual = certificates_per_tonne(
        emissions_actual,
        reference["benchmark"],
        cbam_factor,
        markup=0.0,
    )
    cost_default = cost_per_tonne(certs_default, price)
    cost_actual = cost_per_tonne(certs_actual, price)
    saving = cost_default - cost_actual
    shipment_saving = (
        saving * data.shipment_tonnes
        if data.shipment_tonnes is not None
        else None
    )

    audit.extend(
        [
            f"cbam-cn-codes-egypt-2026.csv: cn_code={data.cn_code}, "
            f"default_table_used={reference['default_table']}",
            f"cbam_factors.csv: year={min(data.year, 2028)}, cbam_factor={cbam_factor}",
            f"certificate_prices.csv: period={data.price_period}, price_eur={price}",
            f"Indirect emissions included: {include_indirect}",
        ]
    )
    return CalculationOutput(
        cn_code=data.cn_code,
        year=data.year,
        emissions_per_tonne_actual=emissions_actual,
        emissions_per_tonne_default=reference["default_with_markup"],
        certificates_per_tonne_actual=certs_actual,
        certificates_per_tonne_default=certs_default,
        cost_per_tonne_actual_eur=cost_actual,
        cost_per_tonne_default_eur=cost_default,
        saving_per_tonne_eur=saving,
        shipment_tonnes=data.shipment_tonnes,
        shipment_saving_eur=shipment_saving,
        indirect_included=include_indirect,
        audit=audit,
    )
