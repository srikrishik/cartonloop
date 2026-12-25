import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS products (
    sku TEXT PRIMARY KEY NOT NULL,
    name TEXT NOT NULL,
    length_mm INTEGER NOT NULL CHECK (length_mm > 0),
    width_mm INTEGER NOT NULL CHECK (width_mm > 0),
    height_mm INTEGER NOT NULL CHECK (height_mm > 0),
    mass_g INTEGER NOT NULL CHECK (mass_g > 0),
    rotations TEXT NOT NULL,
    fragile INTEGER NOT NULL CHECK (fragile IN (0, 1)),
    clearance_mm INTEGER NOT NULL CHECK (clearance_mm >= 0),
    stackable INTEGER NOT NULL CHECK (stackable IN (0, 1)),
    max_top_load_g INTEGER CHECK (max_top_load_g >= 0 AND (stackable OR max_top_load_g = 0)),
    handling_notes TEXT
) STRICT;

CREATE TABLE IF NOT EXISTS cartons (
    sku TEXT PRIMARY KEY NOT NULL,
    name TEXT NOT NULL,
    internal_length_mm INTEGER NOT NULL CHECK (internal_length_mm > 0),
    internal_width_mm INTEGER NOT NULL CHECK (internal_width_mm > 0),
    internal_height_mm INTEGER NOT NULL CHECK (internal_height_mm > 0),
    external_length_mm INTEGER NOT NULL CHECK (external_length_mm >= internal_length_mm),
    external_width_mm INTEGER NOT NULL CHECK (external_width_mm >= internal_width_mm),
    external_height_mm INTEGER NOT NULL CHECK (external_height_mm >= internal_height_mm),
    tare_g INTEGER NOT NULL CHECK (tare_g > 0),
    max_payload_g INTEGER NOT NULL CHECK (max_payload_g > 0),
    material TEXT NOT NULL,
    material_mass_g INTEGER CHECK (material_mass_g > 0 AND material_mass_g <= tare_g),
    unit_cost_minor INTEGER NOT NULL CHECK (unit_cost_minor >= 0),
    preparation_cost_minor INTEGER NOT NULL CHECK (preparation_cost_minor >= 0),
    stock INTEGER NOT NULL CHECK (stock >= 0),
    kind TEXT NOT NULL CHECK (kind IN ('new', 'recovered')),
    condition TEXT NOT NULL,
    inspection TEXT NOT NULL CHECK (inspection IN ('uninspected', 'passed', 'failed')),
    approval TEXT NOT NULL CHECK (approval IN ('pending', 'approved', 'rejected')),
    individual_asset INTEGER NOT NULL CHECK (individual_asset IN (0, 1)),
    compatibility_notes TEXT,
    CHECK (approval <> 'approved' OR inspection = 'passed'),
    CHECK (kind = 'recovered' OR preparation_cost_minor = 0),
    CHECK (individual_asset = 0 OR (kind = 'recovered' AND stock <= 1))
) STRICT;

CREATE TABLE IF NOT EXISTS orders (
    order_id TEXT PRIMARY KEY NOT NULL
) STRICT;

CREATE TABLE IF NOT EXISTS order_lines (
    order_id TEXT NOT NULL REFERENCES orders(order_id) ON DELETE CASCADE,
    product_sku TEXT NOT NULL REFERENCES products(sku) ON DELETE RESTRICT,
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    position INTEGER NOT NULL CHECK (position >= 0),
    PRIMARY KEY (order_id, product_sku),
    UNIQUE (order_id, position)
) STRICT;

CREATE INDEX IF NOT EXISTS order_lines_product ON order_lines(product_sku);

CREATE TABLE IF NOT EXISTS planning_runs (
    run_id TEXT PRIMARY KEY NOT NULL,
    created_at TEXT NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('optimization', 'benchmark', 'scenario')),
    mode TEXT NOT NULL CHECK (mode IN ('cost-first', 'eco-first', 'balanced')),
    parent_run_id TEXT REFERENCES planning_runs(run_id) ON DELETE RESTRICT,
    requested_orders INTEGER NOT NULL CHECK (requested_orders > 0),
    global_assigned_orders INTEGER NOT NULL CHECK (global_assigned_orders BETWEEN 0 AND requested_orders),
    solution_available INTEGER NOT NULL CHECK (solution_available IN (0, 1)),
    document TEXT NOT NULL CHECK (json_valid(document)),
    CHECK ((kind = 'scenario') = (parent_run_id IS NOT NULL))
) STRICT;

CREATE INDEX IF NOT EXISTS planning_runs_created ON planning_runs(created_at DESC, run_id DESC);

CREATE TABLE IF NOT EXISTS planning_usage (
    run_id TEXT PRIMARY KEY NOT NULL REFERENCES planning_runs(run_id) ON DELETE RESTRICT,
    month_utc TEXT NOT NULL,
    assigned_orders INTEGER NOT NULL CHECK (assigned_orders BETWEEN 0 AND 50),
    idempotency_key TEXT UNIQUE,
    request_signature TEXT NOT NULL
) STRICT;

CREATE INDEX IF NOT EXISTS planning_usage_month ON planning_usage(month_utc);

CREATE TABLE IF NOT EXISTS support_tickets (
    reference TEXT PRIMARY KEY NOT NULL,
    category TEXT NOT NULL,
    description TEXT NOT NULL,
    contact TEXT,
    created_at TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'saved' CHECK (status = 'saved')
) STRICT;
"""


class Database:
    def __init__(self, path: Path):
        self.path = path

    @contextmanager
    def connect(self, *, write: bool = False) -> Iterator[sqlite3.Connection]:
        with closing(sqlite3.connect(self.path, timeout=5)) as connection, connection:
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")
            if write:
                connection.execute("BEGIN IMMEDIATE")
            yield connection

    def initialize(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as connection:
            connection.executescript(f"BEGIN IMMEDIATE;\n{SCHEMA}\nCOMMIT;")
