import json
from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
from sqlite3 import Connection
from uuid import UUID

from ..database import Database
from ..errors import DataError, Issue
from .history import insert_run, read_run
from .models import BatchRequest, Run, RunKind

STARTER_ORDERS = 50


@dataclass(frozen=True, slots=True)
class Usage:
    limit: int
    used: int
    remaining: int
    month_utc: str
    resets_at_utc: datetime


def now_utc() -> datetime:
    return datetime.now(UTC)


def _usage(connection: Connection) -> Usage:
    now = now_utc()
    month = now.strftime("%Y-%m")
    reset = datetime(now.year + (now.month == 12), now.month % 12 + 1, 1, tzinfo=UTC)
    used = connection.execute(
        "SELECT COALESCE(SUM(assigned_orders), 0) FROM planning_usage WHERE month_utc = ?", (month,)
    ).fetchone()[0]
    return Usage(STARTER_ORDERS, used, max(STARTER_ORDERS - used, 0), month, reset)


def get_usage(database: Database) -> Usage:
    with database.connect() as connection:
        return _usage(connection)


@dataclass(frozen=True, slots=True)
class BatchCharge:
    order_count: int
    key: str | None
    signature: str

    @classmethod
    def for_request(cls, request: BatchRequest, kind: RunKind, key: UUID | None) -> "BatchCharge":
        fields = request.model_dump()
        fields["order_ids"] = sorted(request.order_ids)
        document = json.dumps([kind, fields], sort_keys=True, separators=(",", ":"))
        return cls(len(request.order_ids), str(key) if key else None, sha256(document.encode()).hexdigest())

    def _replay(self, connection: Connection) -> Run | None:
        if self.key is None:
            return None
        row = connection.execute(
            "SELECT run_id, request_signature FROM planning_usage WHERE idempotency_key = ?", (self.key,)
        ).fetchone()
        if row is None:
            return None
        if row["request_signature"] != self.signature:
            raise DataError(409, Issue(field="idempotency_key", message="This key belongs to a different planning request."))
        return read_run(connection, UUID(row["run_id"]))

    def _allowance(self, connection: Connection) -> Usage:
        usage = _usage(connection)
        if self.order_count > usage.remaining:
            raise DataError(429, Issue(
                field="order_ids",
                message=f"Starter allowance has {usage.remaining} of {usage.limit} orders remaining. "
                        f"Select a smaller batch or retry after {usage.resets_at_utc:%d %B %Y} at 00:00 UTC.",
            ))
        return usage

    def admit(self, database: Database) -> Run | None:
        with database.connect() as connection:
            existing = self._replay(connection)
            if existing is None:
                self._allowance(connection)
            return existing

    def save(self, database: Database, run: Run) -> Run:
        global_plan = next(plan for plan in run.plans if plan.strategy == "global")
        assigned = global_plan.metrics.assigned_orders if global_plan.solution_available else 0
        with database.connect(write=True) as connection:
            existing = self._replay(connection)
            if existing is not None:
                return existing
            usage = self._allowance(connection)
            insert_run(connection, run)
            connection.execute(
                "INSERT INTO planning_usage (run_id, month_utc, assigned_orders, idempotency_key, request_signature) "
                "VALUES (?, ?, ?, ?, ?)",
                (str(run.run_id), usage.month_utc, assigned, self.key, self.signature),
            )
        return run
