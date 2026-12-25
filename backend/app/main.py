import sqlite3
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from .api import router
from .database import Database
from .errors import DataError, Issue, validation_issues
from .settings import Settings


def error_response(status: int, issues) -> JSONResponse:
    return JSONResponse(
        status_code=status, content={"detail": [issue.model_dump(exclude_none=True) for issue in issues]},
    )


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_environment()
    database = Database(settings.db_path)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        await run_in_threadpool(database.initialize)
        yield

    application = FastAPI(title="CartonLoop API", version="0.1.0", lifespan=lifespan)
    application.state.database = database
    application.state.settings = settings
    application.include_router(router)

    @application.exception_handler(DataError)
    async def domain_error(_request, error: DataError):
        return error_response(error.status, error.issues)

    @application.exception_handler(RequestValidationError)
    async def invalid_request(_request, error: RequestValidationError):
        return error_response(422, validation_issues(error.errors()))

    @application.exception_handler(sqlite3.DatabaseError)
    async def unavailable_database(_request, _error):
        return error_response(503, [Issue(field="database", message="The database is unavailable. Try again after checking the API service.")])

    return application


app = create_app()
