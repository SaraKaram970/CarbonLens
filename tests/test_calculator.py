import pytest

from engine.cbam_cost import certificates_per_tonne, cost_per_tonne
from engine.reference import (
    MissingReferenceError,
    get_cbam_factor,
    get_default_and_benchmark,
)


def test_golden_certificates_and_cost() -> None:
    certificates = certificates_per_tonne(4.049, 1.37, 0.975, markup=0.10)
    assert certificates == pytest.approx(3.118, abs=0.001)
    assert 234 < cost_per_tonne(certificates, 75.36) < 236


@pytest.mark.parametrize(
    ("year", "expected"),
    [(2026, 3.1182), (2027, 3.5573), (2028, 4.0307)],
)
def test_reference_certificates_match_source_csv(year: int, expected: float) -> None:
    reference = get_default_and_benchmark("7208", year)
    certificates = certificates_per_tonne(
        reference["default_with_markup"],
        reference["benchmark"],
        get_cbam_factor(year),
    )
    assert certificates == pytest.approx(expected, abs=0.001)


@pytest.mark.parametrize(
    ("emissions", "benchmark", "factor"),
    [(0.0, 1.37, 0.975), (1.0, 1.37, 0.975), (10.0, 1.37, 0.975)],
)
def test_certificates_are_never_negative(
    emissions: float, benchmark: float, factor: float
) -> None:
    assert certificates_per_tonne(emissions, benchmark, factor) >= 0


def test_missing_benchmark_raises_reference_error() -> None:
    with pytest.raises(MissingReferenceError, match="benchmark"):
        get_default_and_benchmark("2523 30 00", 2026)
