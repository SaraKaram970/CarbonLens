"""Load and validate CarbonLens reference data."""

from functools import lru_cache
import math
from pathlib import Path
from typing import Any

import pandas as pd


REF = Path(__file__).resolve().parents[1] / "data" / "reference"


class MissingReferenceError(Exception):
    """Raised when required reference data is missing or invalid."""


@lru_cache(maxsize=None)
def _load_csv(filename: str) -> pd.DataFrame:
    path = REF / filename
    try:
        return pd.read_csv(path, dtype={"cn_code": str})
    except FileNotFoundError as error:
        raise MissingReferenceError(f"Reference file not found: {path.name}.") from error


def _clean(value: Any) -> Any:
    if pd.isna(value):
        return None
    if hasattr(value, "item"):
        return value.item()
    return value


def _required_number(value: Any, label: str) -> float:
    value = _clean(value)
    if value is None:
        raise MissingReferenceError(f"Missing numeric reference value: {label}.")
    try:
        number = float(value)
    except (TypeError, ValueError) as error:
        raise MissingReferenceError(f"Invalid numeric reference value: {label}.") from error
    if not math.isfinite(number):
        raise MissingReferenceError(f"Invalid numeric reference value: {label}.")
    return number


def _required_text(value: Any, label: str) -> str:
    value = _clean(value)
    if not isinstance(value, str) or not value.strip():
        raise MissingReferenceError(f"Missing text reference value: {label}.")
    return value.strip()


def _one_row(frame: pd.DataFrame, column: str, value: str, filename: str) -> pd.Series:
    if column not in frame.columns:
        raise MissingReferenceError(f"Missing column {column!r} in {filename}.")
    matches = frame.loc[frame[column].astype(str) == value]
    if len(matches) != 1:
        raise MissingReferenceError(
            f"Expected one {column}={value!r} row in {filename}; found {len(matches)}."
        )
    return matches.iloc[0]


def get_cn_row(cn_code: str) -> dict[str, Any]:
    """Return a CN-code row, preserving spaces in the code."""
    filename = "cbam-cn-codes-egypt-2026.csv"
    row = _one_row(_load_csv(filename), "cn_code", cn_code, filename)
    return {key: _clean(value) for key, value in row.to_dict().items()}


def get_default_and_benchmark(cn_code: str, year: int) -> dict[str, Any]:
    """Return the default, benchmark, markup, and source table for a year."""
    if year < 2026:
        raise MissingReferenceError(f"No CBAM default reference is available for {year}.")

    row = get_cn_row(cn_code)
    period = "2028_onwards" if year >= 2028 else str(year)
    default_key = f"default_with_markup_{period}"
    markup_key = f"markup_{period}"
    benchmark_key = "benchmark_tco2e_per_t"
    default_with_markup = _required_number(
        row.get(default_key), f"{cn_code} {default_key}"
    )
    benchmark = _required_number(row.get(benchmark_key), f"{cn_code} {benchmark_key}")
    markup = _required_number(row.get(markup_key), f"{cn_code} {markup_key}")
    default_table = _required_text(
        row.get("default_table_used"), f"{cn_code} default_table_used"
    )
    if default_with_markup < 0 or benchmark < 0 or markup < 0:
        raise MissingReferenceError(f"Negative default reference value for CN code {cn_code}.")
    return {
        "default_with_markup": default_with_markup,
        "benchmark": benchmark,
        "markup": markup,
        "default_table": default_table,
    }


def get_cbam_factor(year: int) -> float:
    """Return the factor for a year, using the 2028 factor for later years."""
    if year < 2026:
        raise MissingReferenceError(f"No CBAM factor is available for {year}.")
    reference_year = min(year, 2028)
    filename = "cbam_factors.csv"
    row = _one_row(_load_csv(filename), "year", str(reference_year), filename)
    factor = _required_number(row.get("cbam_factor"), f"{filename} {reference_year}")
    if not 0 < factor <= 1:
        raise MissingReferenceError(f"Suspicious CBAM factor for {reference_year}: {factor}.")
    return factor


def get_certificate_price(period: str) -> float:
    """Return the certificate price for a period."""
    filename = "certificate_prices.csv"
    row = _one_row(_load_csv(filename), "period", period, filename)
    price = _required_number(row.get("price_eur"), f"{filename} {period}")
    if price <= 0:
        raise MissingReferenceError(f"Suspicious certificate price for {period}: {price}.")
    return price


def get_emission_factor(name: str) -> dict[str, Any]:
    """Return an emission factor and its documented unit and status."""
    filename = "emission_factors.csv"
    row = _one_row(_load_csv(filename), "name", name, filename)
    value = _required_number(row.get("value"), f"{filename} {name}")
    unit = _required_text(row.get("unit"), f"{filename} {name} unit")
    source_status = _required_text(
        row.get("source_status"), f"{filename} {name} source_status"
    )
    if value <= 0:
        raise MissingReferenceError(f"Suspicious emission factor for {name}: {value}.")
    return {"value": value, "unit": unit, "source_status": source_status}
