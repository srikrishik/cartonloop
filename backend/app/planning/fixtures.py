"""Deterministic synthetic inputs for planning regression checks and scale measurements."""

from ..schemas import Carton, Order, OrderLine, Product
from .models import MAX_ORDERS, Snapshot


def _product(sku, dimensions, mass, *, clearance=0, fragile=False, rotations=None, top_load=None):
    x, y, z = dimensions
    return Product(
        sku=sku, name=sku, length_mm=x, width_mm=y, height_mm=z, mass_g=mass,
        rotations=["LWH", "WLH"] if rotations is None else rotations,
        clearance_mm=clearance, fragile=fragile, stackable=top_load is not None, max_top_load_g=top_load,
    )


def _carton(sku, dimensions, stock, cost, mass, *, recovered=False, individual=False, pending=False, preparation=0):
    x, y, z = dimensions
    return Carton(
        sku=sku, name=sku, internal_length_mm=x, internal_width_mm=y, internal_height_mm=z,
        external_length_mm=x + 6, external_width_mm=y + 6, external_height_mm=z + 6,
        tare_g=mass or 150, max_payload_g=3000, material="Corrugated board",
        material_mass_g=mass, unit_cost_minor=cost, preparation_cost_minor=preparation, stock=stock,
        kind="recovered" if recovered else "new", condition="Light wear" if recovered else "Pristine",
        inspection="uninspected" if pending else "passed", approval="pending" if pending else "approved",
        individual_asset=individual,
    )


def _order(order_id, *lines):
    return Order(order_id=order_id, lines=[OrderLine(product_sku=sku, quantity=count) for sku, count in lines])


def contention_fixture() -> Snapshot:
    products = (_product("FLEX", (60, 40, 40), 140), _product("LARGE", (80, 50, 50), 240))
    cartons = (
        _carton("NEW-SMALL", (70, 45, 45), 1, 700, 60),
        _carton("REC-ONLY", (90, 60, 60), 1, 250, None, recovered=True, individual=True, preparation=75),
    )
    orders = (_order("STOCK-01", ("FLEX", 1)), _order("STOCK-02", ("LARGE", 1)))
    return Snapshot(orders, products, cartons)


def performance_fixture(size: int) -> Snapshot:
    if not 1 <= size <= MAX_ORDERS:
        raise ValueError(f"Performance batch size must be between 1 and {MAX_ORDERS}.")
    products = (
        _product("BOOK", (210, 148, 18), 280, top_load=1200),
        _product("TEA", (100, 70, 65), 120, top_load=400, rotations=["LWH", "LHW", "WLH", "WHL", "HLW", "HWL"]),
        _product("MUG", (115, 90, 105), 340, clearance=15, fragile=True),
        _product("REFILL", (60, 55, 130), 180, clearance=5, rotations=["LWH"]),
        _product("PATCH", (75, 45, 18), 65, top_load=500),
        _product("PUMP", (170, 135, 120), 740, clearance=10, fragile=True, rotations=["LWH"]),
    )
    cartons = (
        _carton("LETTER", (230, 170, 60), max(1, size // 5), 1300, 110),
        _carton("SMALL", (150, 120, 140), max(1, size // 3), 1100, 84),
        _carton("MID", (205, 165, 160), max(1, size // 8), 1900, 160),
        _carton("WIDE", (270, 210, 180), max(1, size // 7), 2800, 240),
        _carton("REC-LOT", (220, 170, 155), max(1, size // 5), 650, None, recovered=True, preparation=275),
        _carton("REC-01", (195, 160, 145), 1, 600, None, recovered=True, individual=True, preparation=250),
        _carton("REC-02", (200, 160, 155), 1, 640, None, recovered=True, individual=True, preparation=280),
        _carton("REC-HOLD", (195, 160, 145), 1, 300, None, recovered=True, individual=True, pending=True),
    )
    patterns = (
        (("BOOK", 1),), (("MUG", 1), ("TEA", 1)), (("PUMP", 1),), (("TEA", 3), ("MUG", 1)),
        (("REFILL", 2), ("PATCH", 3)), (("BOOK", 2), ("PATCH", 4)), (("TEA", 8), ("PATCH", 2)), (("MUG", 1),),
    )
    orders = tuple(_order(f"SCALE-{index + 1:03}", *patterns[index % len(patterns)]) for index in range(size))
    return Snapshot(orders, products, cartons)
