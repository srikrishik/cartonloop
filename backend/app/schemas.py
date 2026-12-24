from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StringConstraints, ValidationError, model_validator

MAX_INTEGER = 2_147_483_647
Identifier = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
Notes = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
Positive = Annotated[int, Field(strict=True, gt=0, le=MAX_INTEGER)]
Nonnegative = Annotated[int, Field(strict=True, ge=0, le=MAX_INTEGER)]
Rotation = Literal["LWH", "LHW", "WLH", "WHL", "HLW", "HWL"]


class Payload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    def reject(self, field: str, message: str) -> None:
        raise ValidationError.from_exception_data(type(self).__name__, [{
            "type": "value_error", "loc": (field,), "ctx": {"error": ValueError(message)},
        }])


class Product(Payload):
    sku: Identifier
    name: Name
    length_mm: Positive
    width_mm: Positive
    height_mm: Positive
    mass_g: Positive
    rotations: Annotated[list[Rotation], Field(min_length=1, max_length=6)]
    fragile: StrictBool = True
    clearance_mm: Nonnegative
    stackable: StrictBool = False
    max_top_load_g: Nonnegative | None = None
    handling_notes: Notes | None = None

    @model_validator(mode="after")
    def validate_handling(self) -> Self:
        if len(self.rotations) != len(set(self.rotations)):
            self.reject("rotations", "Allowed rotations must be unique.")
        if not self.stackable and self.max_top_load_g:
            self.reject("max_top_load_g", "Use zero or leave blank for a non-stackable product.")
        return self


class Carton(Payload):
    sku: Identifier
    name: Name
    internal_length_mm: Positive
    internal_width_mm: Positive
    internal_height_mm: Positive
    external_length_mm: Positive
    external_width_mm: Positive
    external_height_mm: Positive
    tare_g: Positive
    max_payload_g: Positive
    material: Name
    material_mass_g: Positive | None = None
    unit_cost_minor: Nonnegative
    preparation_cost_minor: Nonnegative = 0
    stock: Nonnegative
    kind: Literal["new", "recovered"]
    condition: Name
    inspection: Literal["uninspected", "passed", "failed"] = "uninspected"
    approval: Literal["pending", "approved", "rejected"] = "pending"
    individual_asset: StrictBool = False
    compatibility_notes: Notes | None = None

    @model_validator(mode="after")
    def validate_carton(self) -> Self:
        for axis in ("length", "width", "height"):
            if getattr(self, f"internal_{axis}_mm") > getattr(self, f"external_{axis}_mm"):
                self.reject(f"internal_{axis}_mm", f"Internal {axis} cannot exceed external {axis}.")
        if self.material_mass_g is not None and self.material_mass_g > self.tare_g:
            self.reject("material_mass_g", "Material mass cannot exceed tare mass.")
        if self.approval == "approved" and self.inspection != "passed":
            self.reject("approval", "Approval requires a passed inspection.")
        if self.kind == "new" and self.preparation_cost_minor:
            self.reject("preparation_cost_minor", "Use zero preparation cost for new cartons.")
        if self.individual_asset and (self.kind != "recovered" or self.stock > 1):
            self.reject("individual_asset", "An individual asset must be a recovered carton with stock of zero or one.")
        return self


class OrderLine(Payload):
    product_sku: Identifier
    quantity: Positive


class Order(Payload):
    order_id: Identifier
    lines: Annotated[list[OrderLine], Field(min_length=1, max_length=1000)]

    @model_validator(mode="after")
    def validate_unique_products(self) -> Self:
        skus = [line.product_sku for line in self.lines]
        if len(skus) != len(set(skus)):
            self.reject("lines", "Each product may appear once per order. Set its total quantity on that line.")
        return self


class ImportResult(Payload):
    records_created: int
    rows_imported: int
