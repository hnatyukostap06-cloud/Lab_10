from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class CategoryRead(BaseModel):
    id: int
    name: str

    model_config = ConfigDict(from_attributes=True)


class CategoryStatistics(BaseModel):
    category_id: int
    product_count: int
    stock_units: int
    inventory_value: Decimal
    average_price: Decimal


class ProductCreate(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    description: str | None = Field(default=None, max_length=2000)
    price: Decimal = Field(ge=0, max_digits=10, decimal_places=2)
    stock: int = Field(ge=0, le=1_000_000)
    category_id: int = Field(gt=0)

    @field_validator("name")
    @classmethod
    def strip_and_validate_name(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Product name must not be blank")
        return normalized


class ProductUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=150)
    description: str | None = Field(default=None, max_length=2000)
    price: Decimal | None = Field(
        default=None, ge=0, max_digits=10, decimal_places=2
    )
    stock: int | None = Field(default=None, ge=0, le=1_000_000)
    category_id: int | None = Field(default=None, gt=0)

    @field_validator("name")
    @classmethod
    def strip_and_validate_name(cls, value: str | None) -> str | None:
        if value is None:
            return value
        normalized = value.strip()
        if not normalized:
            raise ValueError("Product name must not be blank")
        return normalized

    @model_validator(mode="after")
    def require_at_least_one_field(self) -> "ProductUpdate":
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided")
        nullable_fields = {"description"}
        invalid_nulls = [
            field
            for field in self.model_fields_set - nullable_fields
            if getattr(self, field) is None
        ]
        if invalid_nulls:
            raise ValueError(
                f"Fields cannot be null: {', '.join(sorted(invalid_nulls))}"
            )
        return self


class ProductRead(BaseModel):
    id: int
    name: str
    description: str | None
    price: Decimal
    stock: int
    category_id: int

    model_config = ConfigDict(from_attributes=True)


class ProductPage(BaseModel):
    items: list[ProductRead]
    total: int
    page: int
    page_size: int


class ProductStatistics(BaseModel):
    product_count: int
    inventory_value: Decimal
    most_expensive: ProductRead | None


class PurchaseRequest(BaseModel):
    quantity: int = Field(gt=0, le=1_000_000)


class PurchaseReceipt(BaseModel):
    product_id: int
    quantity: int
    unit_price: Decimal
    total: Decimal
    remaining_stock: int


class ProductBatchRequest(BaseModel):
    product_ids: list[int] = Field(min_length=1, max_length=50)

    @model_validator(mode="after")
    def require_unique_ids(self) -> "ProductBatchRequest":
        if len(set(self.product_ids)) != len(self.product_ids):
            raise ValueError("product_ids must be unique")
        if any(product_id <= 0 for product_id in self.product_ids):
            raise ValueError("product_ids must contain positive integers")
        return self


ProductSortField = Literal["id", "name", "price", "stock"]
SortOrder = Literal["asc", "desc"]
