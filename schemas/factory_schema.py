
from pydantic import BaseModel, Field
from typing import Optional


class FactoryInfo(BaseModel):
    factory_name: str
    country: str
    industry: str
    reporting_year: int


class ProductionData(BaseModel):
    product_name: str
    production_quantity: float = Field(gt=0)
    production_unit: str


class ElectricityData(BaseModel):
    consumption: float = Field(ge=0)
    unit: str  # kWh or MWh
    source: Optional[str] = None


class FuelData(BaseModel):
    fuel_type: str
    consumption: float = Field(ge=0)
    unit: str


class FactoryInput(BaseModel):
    factory: FactoryInfo
    production: list[ProductionData]
    electricity: list[ElectricityData]
    fuels: list[FuelData] = []
