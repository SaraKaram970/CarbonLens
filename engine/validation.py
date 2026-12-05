"""Validate calculation inputs before running the engine."""

import math

from schemas.calculation_schema import CalculationInput, Issue


_KNOWN_UNITS = {
    "production": {"tonne", "t"},
    "natural_gas": {"m3"},
    "electricity": {"mwh", "kwh"},
}
_REQUIRED_FIELDS = {"production", "natural_gas"}


def validate(data: CalculationInput) -> list[Issue]:
    """Return missing or suspect input issues."""
    issues: list[Issue] = []
    for field_name, known_units in _KNOWN_UNITS.items():
        measurement = getattr(data, field_name)
        required = field_name in _REQUIRED_FIELDS
        if measurement.value is None:
            if required:
                issues.append(
                    Issue(
                        field=field_name,
                        status="missing",
                        message=f"{field_name} value is required.",
                    )
                )
            if measurement.unit is None:
                continue
        elif not math.isfinite(measurement.value) or measurement.value <= 0:
            issues.append(
                Issue(
                    field=field_name,
                    status="suspect",
                    message=f"{field_name} value must be finite and greater than zero.",
                )
            )

        if measurement.value is not None and (
            measurement.unit is None
            or measurement.unit.strip().lower() not in known_units
        ):
            issues.append(
                Issue(
                    field=field_name,
                    status="suspect",
                    message=(
                        f"Unsupported {field_name} unit {measurement.unit!r}; "
                        f"expected one of {sorted(known_units)}."
                    ),
                )
            )
    if data.shipment_tonnes is not None and (
        not math.isfinite(data.shipment_tonnes) or data.shipment_tonnes <= 0
    ):
        issues.append(
            Issue(
                field="shipment_tonnes",
                status="suspect",
                message="Shipment tonnes must be finite and greater than zero.",
            )
        )
    return issues


def is_blocking(issues: list[Issue]) -> bool:
    """Return whether any validation issue blocks calculation."""
    return bool(issues)
