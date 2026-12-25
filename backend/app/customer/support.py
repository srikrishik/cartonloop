import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID, uuid4

from pydantic import StringConstraints, field_validator

from ..database import Database
from ..errors import DataError, Issue
from ..planning.usage import STARTER_ORDERS
from ..schemas import Payload

Question = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=500)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, min_length=10, max_length=2000)]
Contact = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=160)]
Category = Literal["catalogue", "packing", "usage-pricing", "technical", "other"]
EMAIL = re.compile(r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
PHONE = re.compile(r"\+?[0-9(). -]+")


def is_email(value: str) -> bool:
    return EMAIL.fullmatch(value) is not None


def is_phone(value: str) -> bool:
    return bool(PHONE.fullmatch(value) and 7 <= sum(char.isdigit() for char in value) <= 15)


class QuestionRequest(Payload):
    question: Question


class TicketRequest(Payload):
    category: Category
    description: Description
    contact: Contact | None = None

    @field_validator("contact")
    @classmethod
    def contact_format(cls, value):
        if value is not None and not (is_email(value) or is_phone(value)):
            raise ValueError("Enter an email address or telephone number, or leave contact blank.")
        return value


@dataclass(frozen=True, slots=True)
class Shortcut:
    label: str
    href: str


@dataclass(frozen=True, slots=True)
class Topic:
    question: str
    answer: str
    phrases: tuple[str, ...]
    action: Shortcut


TOPICS = (
    Topic("How do I manage products and cartons?",
          "Products stores measured size, mass, rotations, clearance and handling. Cartons stores internal and external size, payload and stock. Save records using Add or Edit.",
          ("products", "cartons", "catalogue", "product management", "carton management", "add product", "edit carton"),
          Shortcut("Open Products", "#products")),
    Topic("How do I import a CSV?",
          "Use Import CSV on Products, Cartons or Orders. Use the headers and units listed in the catalogue guide. Import products before orders. The whole file is rejected if a row fails, with a row number and field to correct.",
          ("csv", "import", "upload csv", "duplicate row", "spreadsheet"),
          Shortcut("Open catalogue imports", "#products")),
    Topic("What do the optimization modes mean?",
          "All modes prioritize the number of assigned orders. Cost-first then favors declared packaging costs. Eco-first favors known new material mass, or new-carton count when mass is missing. Balanced weighs cost, material and void. Solver proofs apply to the generated candidates.",
          ("modes", "cost first", "eco first", "balanced", "optimization mode", "solver"),
          Shortcut("Open Optimization", "#optimization")),
    Topic("How do I view packing instructions?",
          "Open a saved run and inspect packing. Select an assigned order and carton, then step through the saved positions. Packing table gives the same coordinates when WebGL is unavailable.",
          ("3d", "webgl", "packing guide", "packing instructions", "packing table", "visualization"),
          Shortcut("Open planning History", "#history")),
    Topic("Why does a fragile item need manual review?",
          "Record fragility, allowed rotations, protective clearance and stacking limits. Read the saved handling warnings and confirm unknown measurements or ratings before packing. The cuboid model checks declared constraints. Physical protection requires operator review.",
          ("fragile", "padding", "clearance", "manual review", "stacking", "top load", "damage"),
          Shortcut("Open Assessment", "#assessment")),
    Topic("How do I simulate a stock shortage?",
          "In Scenarios, select a saved run and reduce recorded carton availability. Set stock to zero to simulate an unavailable carton or asset. The preview works on a copy of the saved snapshot and keeps actual stock unchanged.",
          ("shortage", "scenario", "scenarios", "out of stock", "stock conflict", "recovered asset"),
          Shortcut("Open Scenarios", "#scenarios")),
    Topic("What counts toward the free allowance?",
          f"The single-workspace starter counts up to {STARTER_ORDERS} assigned orders each UTC calendar month. A benchmark counts its global assignments once. Scenario previews, failed requests, and history are free. The same idempotency key reopens the saved request without another charge.",
          ("usage", "allowance", "quota", "free starter", "free plan", "limit", "429"),
          Shortcut("Open Pricing & Savings", "#affordability")),
    Topic("What does CartonLoop cost?",
          "The starter is free within the local allowance. Pricing & Savings shows illustrative INR fees for optional modules. Your selections change the estimate only. Commercial operation would still need infrastructure, maintenance and support.",
          ("pricing", "price", "subscription", "fees", "affordability", "software cost", "modules"),
          Shortcut("Open Pricing & Savings", "#affordability")),
    Topic("Why is my optimization unavailable?",
          "Confirm the frontend sees the local backend and the order and products exist. Batches accept up to 50 orders, with up to 10 products per order. An unassigned result may reflect stock, compatibility or a bounded search. Check order decisions and the solver details in the saved run.",
          ("error", "backend", "unassigned", "no candidate", "not working", "failed", "no incumbent"),
          Shortcut("Inspect a planning run", "#history")),
    Topic("How should I read benchmark savings?",
          "Compare assigned-order coverage first. Matched-order costs only use orders assigned by both strategies. Void volume and material proxies are packaging indicators. The comparison gives no direct carbon estimate.",
          ("savings", "benchmark", "matched orders", "void volume", "carbon", "material proxy"),
          Shortcut("Open Pricing & Savings", "#affordability")),
    Topic("How do I contact support?",
          "File a local ticket below and keep its reference to check status. The prototype saves tickets locally. The contact section only shows email or telephone links when an operator has configured them.",
          ("support", "contact support", "ticket", "tickets", "email", "telephone", "human"),
          Shortcut("Create a local ticket", "#support/ticket")),
)


@dataclass(frozen=True, slots=True)
class Answer:
    matched: bool
    answer: str
    actions: tuple[Shortcut, ...]


@dataclass(frozen=True, slots=True)
class SupportInfo:
    email: str | None
    phone: str | None
    categories: tuple[str, ...]
    suggested_questions: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Ticket:
    reference: UUID
    category: Category
    created_at: datetime
    status: Literal["saved"]


def support_info(email: str | None, phone: str | None) -> SupportInfo:
    suggested = (TOPICS[1].question, TOPICS[4].question, TOPICS[5].question, TOPICS[6].question)
    return SupportInfo(
        email if email and is_email(email) else None, phone if phone and is_phone(phone) else None,
        ("catalogue", "packing", "usage-pricing", "technical", "other"), suggested,
    )


def _normalize(value: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", value.casefold()))


def answer_question(question: str) -> Answer:
    normalized = _normalize(question)
    for topic in TOPICS:
        if normalized == _normalize(topic.question):
            return Answer(True, topic.answer, (topic.action,))
    padded = f" {normalized} "
    ranked = []
    weak = {"products", "cartons", "error", "failed", "limit", "support", "import", "price", "fees"}
    for topic in TOPICS:
        matches = [phrase for phrase in topic.phrases if f" {phrase} " in padded]
        score = sum(1 if phrase in weak else 3 if " " in phrase else 2 for phrase in matches)
        if score >= 2:
            ranked.append((score, topic))
    ranked.sort(key=lambda result: -result[0])
    if ranked and (len(ranked) == 1 or ranked[0][0] > ranked[1][0]):
        topic = ranked[0][1]
        return Answer(True, topic.answer, (topic.action,))
    return Answer(
        False, "I don’t have a confident answer in the CartonLoop knowledge base. You can submit a local support ticket.",
        (Shortcut("Create a local ticket", "#support/ticket"),),
    )


def create_ticket(database: Database, request: TicketRequest) -> Ticket:
    reference, created = uuid4(), datetime.now(UTC)
    with database.connect(write=True) as connection:
        connection.execute(
            "INSERT INTO support_tickets (reference, category, description, contact, created_at) VALUES (?, ?, ?, ?, ?)",
            (str(reference), request.category, request.description, request.contact, created.isoformat()),
        )
    return Ticket(reference, request.category, created, "saved")


def read_ticket(database: Database, reference: UUID) -> Ticket:
    with database.connect() as connection:
        row = connection.execute(
            "SELECT category, created_at, status FROM support_tickets WHERE reference = ?", (str(reference),)
        ).fetchone()
    if row is None:
        raise DataError(404, Issue(field="reference", message="No local ticket matches that reference."))
    return Ticket(reference, row["category"], datetime.fromisoformat(row["created_at"]), row["status"])
