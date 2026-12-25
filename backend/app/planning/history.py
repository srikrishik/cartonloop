from datetime import datetime
from sqlite3 import Connection
from uuid import UUID

from pydantic import TypeAdapter

from ..database import Database
from ..errors import DataError, Issue
from .models import Run, RunSummary

_RUN = TypeAdapter(Run)


def save_run(database: Database, run: Run) -> None:
    with database.connect(write=True) as connection:
        insert_run(connection, run)


def insert_run(connection: Connection, run: Run) -> None:
    global_plan = next(plan for plan in run.plans if plan.strategy == "global")
    document = _RUN.dump_json(run).decode("utf-8")
    connection.execute(
        """
        INSERT INTO planning_runs (
            run_id, created_at, kind, mode, parent_run_id, requested_orders, global_assigned_orders,
            solution_available, document
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            str(run.run_id), run.created_at.isoformat(timespec="microseconds"), run.kind, run.objective.mode,
            str(run.parent_run_id) if run.parent_run_id else None,
            global_plan.metrics.requested_orders, global_plan.metrics.assigned_orders,
            global_plan.solution_available, document,
        ),
    )


def get_run(database: Database, run_id: UUID) -> Run:
    with database.connect() as connection:
        return read_run(connection, run_id)


def read_run(connection: Connection, run_id: UUID) -> Run:
    row = connection.execute("SELECT document FROM planning_runs WHERE run_id = ?", (str(run_id),)).fetchone()
    if row is None:
        raise DataError(404, Issue(field="run_id", message="The planning run was not found."))
    return _RUN.validate_json(row["document"])


def list_runs(database: Database, limit: int, offset: int) -> tuple[RunSummary, ...]:
    with database.connect() as connection:
        rows = connection.execute(
            """
            SELECT run_id, created_at, kind, mode, parent_run_id, requested_orders,
                   global_assigned_orders, solution_available
            FROM planning_runs ORDER BY created_at DESC, run_id DESC LIMIT ? OFFSET ?
            """,
            (limit, offset),
        ).fetchall()
    return tuple(RunSummary(
        UUID(row["run_id"]), datetime.fromisoformat(row["created_at"]), row["kind"], row["mode"],
        UUID(row["parent_run_id"]) if row["parent_run_id"] else None, row["requested_orders"],
        row["global_assigned_orders"], bool(row["solution_available"]),
    ) for row in rows)
