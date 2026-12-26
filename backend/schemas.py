"""Request and response models with input validation."""
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Status = Literal["expired", "near_expiry", "ok"]


class MedicineIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    name: str = Field(min_length=1, max_length=100)
    batch_no: str = Field(min_length=1, max_length=40)
    category: str = Field(min_length=1, max_length=50)
    manufacturer: str = Field(default="", max_length=100)
    expiry_date: date
    quantity: int = Field(ge=0, le=1_000_000)
    unit_price: float = Field(gt=0, le=1_000_000, allow_inf_nan=False)

    @field_validator("expiry_date")
    @classmethod
    def sensible_year(cls, value: date) -> date:
        if not 2000 <= value.year <= 2100:
            raise ValueError("expiry_date year must be between 2000 and 2100")
        return value


class Medicine(MedicineIn):
    id: int
    days_left: int
    status: Status


class DispenseIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    quantity: int = Field(gt=0, le=1_000_000)


class Dispensing(BaseModel):
    id: int
    medicine_id: int
    name: str
    batch_no: str
    quantity: int
    dispensed_at: str


class Summary(BaseModel):
    total_batches: int
    total_units: int
    expired: int
    near_expiry: int
    ok: int
    expired_value: float
    near_expiry_value: float
