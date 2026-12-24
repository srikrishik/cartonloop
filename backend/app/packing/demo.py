import argparse
import json
from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory

from pydantic import TypeAdapter

from .. import repository
from ..cli import seed_demo
from ..database import Database
from ..repository import Resource
from .candidates import generate_candidates
from .inputs import load_input
from .models import GenerationResult


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate packing layouts for the synthetic CartonLoop demo.")
    parser.add_argument("--full", action="store_true", help="Include individual geometry, decisions and validation.")
    args = parser.parse_args()
    with TemporaryDirectory(prefix="cartonloop-packing-") as temporary:
        database = Database(Path(temporary) / "demo.sqlite3")
        seed_demo(database)
        with database.connect() as connection:
            orders = repository.list_records(connection, Resource.ORDERS)
        results = [generate_candidates(load_input(database, order.order_id)) for order in orders]

    if args.full:
        print(TypeAdapter(list[GenerationResult]).dump_json(results, indent=2).decode())
    else:
        print(json.dumps([{
            "order_id": result.order_id,
            "status": result.status,
            "statistics": asdict(result.statistics),
            "truncation_reasons": result.truncation_reasons,
            "manual_review_candidates": sum(candidate.validation.manual_review_required for candidate in result.candidates),
            "carton_options": [
                [f"{entry.sku} × {entry.quantity}" for entry in candidate.carton_usage] for candidate in result.candidates
            ],
        } for result in results], indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
