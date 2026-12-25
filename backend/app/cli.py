import argparse
from pathlib import Path

from .database import Database
from .errors import DataError
from .imports import apply_import, parse_csv
from .repository import Resource
from .settings import DEFAULT_DB, Settings

FIXTURES = DEFAULT_DB.parent / "fixtures"
SHOWCASE_FIXTURES = DEFAULT_DB.parent / "showcase"
DEMO_DB = DEFAULT_DB.with_name("cartonloop-demo.sqlite3")


def seed_demo(database: Database, fixtures: Path = FIXTURES) -> dict[str, int]:
    parsed = {
        resource: parse_csv(resource, (fixtures / f"{resource}.csv").read_bytes())[0]
        for resource in Resource
    }
    database.initialize()
    with database.connect(write=True) as connection:
        return {
            str(resource): apply_import(connection, resource, records, keep_identical=True)
            for resource, records in parsed.items()
        }


def main() -> None:
    parser = argparse.ArgumentParser(description="Initialize CartonLoop data or load synthetic fixtures.")
    parser.add_argument("command", choices=["init-db", "seed-demo", "seed-showcase"])
    parser.add_argument("--db", type=Path, help="Override the database path.")
    args = parser.parse_args()
    if args.command == "seed-showcase" and args.db is None:
        parser.error("seed-showcase requires an explicit --db path for the isolated showcase database.")
    path = args.db or (DEMO_DB if args.command == "seed-demo" else Settings.from_environment().db_path)
    database = Database(path.expanduser().resolve())
    try:
        if args.command == "init-db":
            database.initialize()
            print(f"Database initialized at {database.path}")
        else:
            showcase = args.command == "seed-showcase"
            counts = seed_demo(database, SHOWCASE_FIXTURES if showcase else FIXTURES)
            summary = ", ".join(f"{count} {resource}" for resource, count in counts.items())
            print(f"Synthetic {'showcase' if showcase else 'demo'} at {database.path}. Added {summary}.")
    except DataError as error:
        for issue in error.issues:
            print(f"Row {issue.row}, {issue.field}: {issue.message}")
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
