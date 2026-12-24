from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Body, Depends, Query, Request, Response
from starlette.concurrency import run_in_threadpool

from . import repository
from .database import Database
from .errors import DataError, Issue
from .imports import MAX_CSV_BYTES, import_csv
from .packing.candidates import generate_candidates
from .packing.inputs import load_input
from .packing.models import GenerationResult, PackRequest
from .planning.history import get_run, list_runs
from .planning.models import BatchRequest, Run, RunSummary, ScenarioRequest
from .planning.service import create_batch, create_scenario
from .repository import Resource
from .schemas import Identifier, ImportResult

router = APIRouter(prefix="/api")


def get_database(request: Request) -> Database:
    return request.app.state.database


Db = Annotated[Database, Depends(get_database)]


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
def optimize_batch(request: BatchRequest, database: Db) -> Run:
    return create_batch(database, request, "optimization")


@router.post("/planning/benchmark", response_model=Run, status_code=201, tags=["planning"])
def benchmark_batch(request: BatchRequest, database: Db) -> Run:
    return create_batch(database, request, "benchmark")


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
