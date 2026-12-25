from dataclasses import dataclass
from typing import Annotated, Literal, Self

from pydantic import Field, StrictBool, model_validator

from .. import repository
from ..database import Database
from ..packing.eligibility import carton_exclusion
from ..packing.explanations import individual_fit_issue
from ..packing.geometry import fits_dimensions, inside_dimensions
from ..packing.models import Item, MAX_ITEMS
from ..packing.orientations import padded_dimensions
from ..planning.models import Mode
from ..planning.usage import STARTER_ORDERS
from ..repository import Resource
from ..schemas import Identifier, Name, Nonnegative, Notes, Payload, Positive
from .pricing import FEATURES, MODULES, Feature, ModuleId, Quote, quote_modules

Priority = Literal["cost", "materials", "speed"]
Approach = Literal["new", "recovered", "mixed", "unknown"]


class ProductMeasurements(Payload):
    name: Name
    length_mm: Positive | None = None
    width_mm: Positive | None = None
    height_mm: Positive | None = None
    mass_g: Positive | None = None
    fragile: StrictBool | None = None
    clearance_mm: Nonnegative | None = None
    stackable: StrictBool | None = None
    max_top_load_g: Nonnegative | None = None
    handling_notes: Notes | None = None

    @model_validator(mode="after")
    def check_rating(self) -> Self:
        if self.max_top_load_g and self.stackable is not True:
            self.reject("max_top_load_g", "Confirm the product can support stacking before giving a top-load rating.")
        return self


class AssessmentRequest(Payload):
    product_skus: Annotated[list[Identifier], Field(max_length=30)] = Field(default_factory=list)
    manual_product: ProductMeasurements | None = None
    monthly_orders: Positive
    typical_items_per_order: Positive
    current_cost_per_order_minor: Nonnegative | None = None
    current_packaging: Approach = "unknown"
    use_catalogue_stock: StrictBool = True
    new_cartons: Nonnegative | None = None
    recovered_cartons: Nonnegative | None = None
    priorities: Annotated[list[Priority], Field(max_length=3)] = Field(default_factory=list)
    software_budget_minor: Nonnegative | None = None

    @model_validator(mode="after")
    def product_selection(self) -> Self:
        if bool(self.product_skus) == bool(self.manual_product):
            self.reject("product_skus", "Select catalogue products or provide one manually assessed product.")
        if len(set(self.product_skus)) != len(self.product_skus):
            self.reject("product_skus", "Select each product only once.")
        if len(set(self.priorities)) != len(self.priorities):
            self.reject("priorities", "Select each priority only once.")
        if self.use_catalogue_stock and (self.new_cartons is not None or self.recovered_cartons is not None):
            self.reject("new_cartons", "Choose catalogue stock or manually enter stock counts.")
        return self


@dataclass(frozen=True, slots=True)
class ProductReview:
    name: str
    sku: str | None
    dimensions_mm: tuple[int | None, int | None, int | None]
    mass_g: int | None
    eligible_carton_types: int | None
    confirmations: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Recommendation:
    feature: Feature
    level: Literal["essential", "optional", "not-needed", "planned"]
    reason: str


@dataclass(frozen=True, slots=True)
class Assessment:
    products: tuple[ProductReview, ...]
    new_cartons: int | None
    recovered_cartons: int | None
    mode: Mode
    recommendations: tuple[Recommendation, ...]
    suggested_quote: Quote
    confirmations: tuple[str, ...]


def assess(database: Database, request: AssessmentRequest) -> Assessment:
    with database.connect() as connection:
        connection.execute("BEGIN")
        products = [repository.require(connection, Resource.PRODUCTS, sku) for sku in request.product_skus]
        cartons = (
            [box for box in repository.list_records(connection, Resource.CARTONS) if carton_exclusion(box) is None]
            if request.use_catalogue_stock else []
        )
    new = sum(box.stock for box in cartons if box.kind == "new") if request.use_catalogue_stock else request.new_cartons
    recovered = sum(box.stock for box in cartons if box.kind == "recovered") if request.use_catalogue_stock else request.recovered_cartons

    reviews = []
    notes = []
    for product in products:
        count = (
            sum(individual_fit_issue(Item(f"{product.sku}:1", product), box) is None for box in cartons)
            if request.use_catalogue_stock else None
        )
        warnings = _handling_checks(product.fragile, product.clearance_mm, product.stackable, product.max_top_load_g)
        if product.handling_notes:
            warnings.append("Review the saved handling notes before packing.")
        if count == 0:
            warnings.append("Review inventory. No available catalogue carton fits this item by itself under the recorded rotations, clearance and payload.")
        reviews.append(ProductReview(
            product.name, product.sku, (product.length_mm, product.width_mm, product.height_mm),
            product.mass_g, count, tuple(warnings),
        ))
    if sample := request.manual_product:
        dimensions = sample.length_mm, sample.width_mm, sample.height_mm
        warnings = _handling_checks(sample.fragile, sample.clearance_mm, sample.stackable, sample.max_top_load_g)
        if None in dimensions:
            warnings.append("Measure any missing product dimensions in millimetres.")
        if sample.mass_g is None:
            warnings.append("Weigh the product in grams to check payload.")
        warnings.append("Confirm allowed rotations before adding the measured product to a packing run.")
        count = None
        if request.use_catalogue_stock and None not in dimensions and sample.mass_g is not None and sample.clearance_mm is not None:
            envelope = padded_dimensions(dimensions, sample.clearance_mm)
            count = sum(
                sample.mass_g <= box.max_payload_g and fits_dimensions(envelope, inside_dimensions(box))
                for box in cartons
            )
            warnings.append("Carton fit is screened in the entered orientation using the measured padded envelope.")
            if count == 0:
                warnings.append("No available catalogue carton passes this orientation and payload screen.")
        if sample.handling_notes:
            warnings.append("Review the entered handling notes before packing.")
        reviews.append(ProductReview(sample.name, None, dimensions, sample.mass_g, count, tuple(warnings)))
    if not request.use_catalogue_stock:
        notes.append("Manual stock counts do not establish carton dimensions, approval, or product compatibility.")
    if request.current_cost_per_order_minor is None:
        notes.append("Confirm current packaging cost before making a savings comparison.")
    if request.typical_items_per_order > MAX_ITEMS:
        notes.append(f"The planner accepts up to {MAX_ITEMS} physical items per order. Assess this workflow separately.")
    if request.software_budget_minor is None:
        notes.append("Confirm a software budget before adding priced modules to the suggested quote.")

    wants_batch = request.typical_items_per_order > 1 or request.monthly_orders >= 100
    wants_circular = bool(recovered) and ("materials" in request.priorities or request.current_packaging in {"recovered", "mixed"})
    needs = {
        "more-orders": (request.monthly_orders > STARTER_ORDERS,
                        f"Monthly volume exceeds the {STARTER_ORDERS}-order starter allowance.",
                        "Stated monthly volume fits within the starter allowance."),
        "batch-insights": (wants_batch, "Multi-item or recurring high-volume work can benefit from comparing batch outcomes.",
                           "Start with individual packing for this lower-volume, single-item workflow."),
        "circular-planning": (wants_circular, "Recovered stock and your packing priorities make reuse and shortage comparisons relevant.",
                              "Start with essential packing. Revisit recovery scenarios when eligible stock and reuse priorities warrant it."),
    }
    essential = {
        "catalogue": "Recorded dimensions, weights and stock anchor packing decisions.",
        "packing": "Every proposed layout needs dimensional, rotation, payload and coverage checks.",
        "protection": "Handle clearance and stacking constraints in every plan, especially for fragile or unconfirmed items.",
        "guide": "Operators need reproducible placement instructions and any required manual review.",
    }
    recommendations = []
    selected: list[ModuleId] = []
    available_budget = request.software_budget_minor or 0
    for entry in FEATURES:
        if entry.id in essential:
            recommendations.append(Recommendation(entry, "essential", essential[entry.id]))
        elif entry.id in needs:
            needed, yes, no = needs[entry.id]
            if needed and available_budget >= entry.monthly_fee_minor:
                selected.append(entry.id)
                available_budget -= entry.monthly_fee_minor
            elif needed:
                yes += " The suggested quote leaves this module out at the stated or unconfirmed budget."
            recommendations.append(Recommendation(entry, "optional" if needed else "not-needed", yes if needed else no))
        elif entry.id == "dielines":
            recommendations.append(Recommendation(entry, "not-needed", "Start with available cartons. Use the sizing workspace when you are considering a custom fit."))
        elif entry.id == "carbon":
            level = "optional" if "materials" in request.priorities else "not-needed"
            recommendations.append(Recommendation(entry, level, "Use recorded packaging mass and applicable factors when your business needs a carbon comparison."))
        else:
            recommendations.append(Recommendation(entry, "planned", "Use the implemented assessment and planning tools for this workflow."))

    proposal = quote_modules(selected)
    if request.monthly_orders > proposal.proposed_monthly_orders:
        notes.append("The suggested quote covers fewer orders than your stated monthly volume.")
    priorities = set(request.priorities)
    mode: Mode = (
        "cost-first" if priorities == {"cost"} else "eco-first" if priorities == {"materials"} else "balanced"
    )
    return Assessment(tuple(reviews), new, recovered, mode, tuple(recommendations), proposal, tuple(notes))


def _handling_checks(fragile, clearance, stackable, rating) -> list[str]:
    checks = []
    if fragile is None:
        checks.append("Confirm fragility before packing. Use conservative handling until then.")
    if clearance is None or (fragile and clearance == 0):
        checks.append("Confirm protective clearance per face, including whether zero is appropriate.")
    if stackable is None:
        checks.append("Confirm stacking restrictions.")
    elif stackable and rating is None:
        checks.append("Confirm the top-load rating. Treat an unknown rating as unable to support stacked items.")
    return checks
