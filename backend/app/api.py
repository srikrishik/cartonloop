from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Body, Depends, Header, Query, Request, Response
from starlette.concurrency import run_in_threadpool

from . import repository
from .customer.assessment import Assessment, AssessmentRequest, assess
from .customer.pricing import FEATURES, Feature, Quote, QuoteRequest, Savings, SavingsRequest, calculate_savings, quote_modules
from .customer.support import (
    Answer, QuestionRequest, SupportInfo, Ticket, TicketRequest, answer_question, create_ticket, read_ticket, support_info,
)
from .database import Database
from .errors import DataError, Issue
from .imports import MAX_CSV_BYTES, import_csv
from .packing.candidates import generate_candidates
from .packing.carton_design import CartonDesign, DesignRequest, design_carton
from .packing.inputs import load_input
from .packing.models import GenerationResult, PackRequest
from .planning.carbon import CarbonEstimate, CarbonRequest, estimate_carbon
from .planning.history import get_run, list_runs
from .planning.models import BatchRequest, Run, RunSummary, ScenarioRequest
from .planning.service import create_batch, create_scenario
from .planning.usage import Usage, get_usage
from .repository import Resource
from .schemas import Identifier, ImportResult

router = APIRouter(prefix="/api")


def get_database(request: Request) -> Database:
    return request.app.state.database


Db = Annotated[Database, Depends(get_database)]
RequestKey = Annotated[UUID | None, Header(alias="Idempotency-Key")]


@router.get("/health")
def health(database: Db):
    with database.connect() as connection:
        connection.execute("SELECT 1 FROM products LIMIT 1").fetchone()
    return {"status": "ok", "database": "connected"}


@router.get("/overview")
def overview(database: Db):
    with database.connect() as connection:
        row = connection.execute("""
            SELECT (SELECT COUNT(*) FROM products) AS products,
                   (SELECT COUNT(*) FROM cartons) AS cartons,
                   (SELECT COUNT(*) FROM orders) AS orders
        """).fetchone()
    return dict(row)


@router.post("/packing/candidates", response_model=GenerationResult, tags=["packing"])
def packing_candidates(request: PackRequest, database: Db) -> GenerationResult:
    """Generate advisory layouts for one existing order from a read-only stock snapshot."""
    return generate_candidates(load_input(database, request.order_id), request)


@router.post("/planning/optimize", response_model=Run, status_code=201, tags=["planning"])
def optimize_batch(request: BatchRequest, database: Db, idempotency_key: RequestKey = None) -> Run:
    return create_batch(database, request, "optimization", idempotency_key)


@router.post("/planning/benchmark", response_model=Run, status_code=201, tags=["planning"])
def benchmark_batch(request: BatchRequest, database: Db, idempotency_key: RequestKey = None) -> Run:
    return create_batch(database, request, "benchmark", idempotency_key)


@router.post("/planning/scenario", response_model=Run, status_code=201, tags=["planning"])
def preview_scenario(request: ScenarioRequest, database: Db) -> Run:
    return create_scenario(database, request)


@router.get("/planning/runs", response_model=tuple[RunSummary, ...], tags=["planning"])
def recent_runs(
    database: Db, limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
) -> tuple[RunSummary, ...]:
    return list_runs(database, limit, offset)


@router.get("/planning/runs/{run_id}", response_model=Run, tags=["planning"])
def saved_run(run_id: UUID, database: Db) -> Run:
    return get_run(database, run_id)


@router.post("/packing/carton-design", tags=["packing"])
def custom_carton(request: DesignRequest, database: Db) -> CartonDesign:
    return design_carton(database, request)


@router.get("/planning/runs/{run_id}/carbon", tags=["planning"])
def carbon_inputs(run_id: UUID, database: Db) -> CarbonEstimate:
    return estimate_carbon(database, run_id, CarbonRequest())


@router.post("/planning/runs/{run_id}/carbon", tags=["planning"])
def carbon_comparison(run_id: UUID, request: CarbonRequest, database: Db) -> CarbonEstimate:
    return estimate_carbon(database, run_id, request)


@router.get("/usage", tags=["customer"])
def starter_usage(database: Db) -> Usage:
    return get_usage(database)


@router.get("/customer/features", tags=["customer"])
def feature_catalogue() -> tuple[Feature, ...]:
    return FEATURES


@router.post("/customer/assessment", tags=["customer"])
def recommend_features(request: AssessmentRequest, database: Db) -> Assessment:
    return assess(database, request)


@router.post("/customer/quote", tags=["customer"])
def service_quote(request: QuoteRequest) -> Quote:
    return quote_modules(request.modules)


@router.post("/customer/savings", tags=["customer"])
def estimate_savings(request: SavingsRequest, database: Db) -> Savings:
    return calculate_savings(database, request)


@router.get("/support/info", tags=["support"])
def support_details(request: Request) -> SupportInfo:
    settings = request.app.state.settings
    return support_info(settings.support_email, settings.support_phone)


@router.post("/support/answer", tags=["support"])
def local_answer(request: QuestionRequest) -> Answer:
    return answer_question(request.question)


@router.post("/support/tickets", status_code=201, tags=["support"])
def submit_ticket(request: TicketRequest, database: Db) -> Ticket:
    return create_ticket(database, request)


@router.get("/support/tickets/{reference}", tags=["support"])
def ticket_status(reference: UUID, database: Db) -> Ticket:
    return read_ticket(database, reference)


@router.post(
    "/imports/{resource}", response_model=ImportResult, status_code=201,
    openapi_extra={"requestBody": {
        "required": True, "content": {"text/csv": {"schema": {"type": "string"}}},
    }},
)
async def upload_csv(resource: Resource, request: Request, database: Db):
    content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if content_type != "text/csv":
        raise DataError(415, Issue(field="file", message="Send UTF-8 CSV as text/csv."))
    contents = bytearray()
    async for chunk in request.stream():
        if len(contents) + len(chunk) > MAX_CSV_BYTES:
            raise DataError(413, Issue(field="file", message="Maximum CSV size is 1 MiB."))
        contents.extend(chunk)
    return await run_in_threadpool(import_csv, database, resource, bytes(contents))


def resource_routes(resource: Resource) -> APIRouter:
    routes = APIRouter(prefix=f"/{resource}", tags=[str(resource)])
    model = resource.model

    @routes.get("", response_model=list[model], name=f"list_{resource}")
    def list_records(database: Db):
        with database.connect() as connection:
            return repository.list_records(connection, resource)

    @routes.get("/{identifier}", response_model=model, name=f"get_{resource}")
    def get_record(identifier: Identifier, database: Db):
        with database.connect() as connection:
            return repository.require(connection, resource, identifier)

    @routes.post("", response_model=model, status_code=201, name=f"create_{resource}")
    def create_record(record: Annotated[model, Body()], database: Db):
        with database.connect(write=True) as connection:
            return repository.save(connection, resource, record)

    @routes.put("/{identifier}", response_model=model, name=f"update_{resource}")
    def update_record(identifier: Identifier, record: Annotated[model, Body()], database: Db):
        if identifier != getattr(record, resource.identifier):
            raise DataError(422, Issue(field=resource.identifier, message="The identifier cannot be changed."))
        with database.connect(write=True) as connection:
            return repository.save(connection, resource, record, update=True)

    @routes.delete("/{identifier}", status_code=204, name=f"delete_{resource}")
    def delete_record(identifier: Identifier, database: Db):
        with database.connect(write=True) as connection:
            repository.delete(connection, resource, identifier)
        return Response(status_code=204)

    return routes


for resource in Resource:
    router.include_router(resource_routes(resource))
