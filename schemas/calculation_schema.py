"""Pydantic contracts shared with the CarbonLens app."""

from typing import Literal

from pydantic import BaseModel, Field


# DRAFT - agree any change with Person B before editing
class Measurement(BaseModel):
    value: float | None = None
    unit: str | None = None


class CalculationInput(BaseModel):
    cn_code: str
    year: int = 2026
    price_period: str = "2026-Q1"
    production: Measurement = Field(default_factory=Measurement)
    natural_gas: Measurement = Field(default_factory=Measurement)
    electricity: Measurement = Field(default_factory=Measurement)
    shipment_tonnes: float | None = None


class Issue(BaseModel):
    field: str
    status: Literal["missing", "suspect"]
    message: str


class CalculationOutput(BaseModel):
    cn_code: str
    year: int
    emissions_per_tonne_actual: float
    emissions_per_tonne_default: float
    certificates_per_tonne_actual: float
    certificates_per_tonne_default: float
    cost_per_tonne_actual_eur: float
    cost_per_tonne_default_eur: float
    saving_per_tonne_eur: float
    shipment_tonnes: float | None = None
    shipment_saving_eur: float | None = None
    indirect_included: bool = False
    audit: list[str] = Field(default_factory=list)
