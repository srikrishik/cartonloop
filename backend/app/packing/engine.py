from dataclasses import dataclass
from itertools import product as coordinates
from typing import Literal

from ..schemas import Carton
from .geometry import Box, fits_dimensions, inside_dimensions
from .models import MAX_PLACEMENT_CHECKS, Item, PackedCarton, Placement
from .orientations import allowed_orientations, padded_dimensions

Sweep = Literal["yx", "xy"]


class SearchLimitReached(Exception):
    """The deterministic placement-check budget was used up."""


@dataclass
class CheckBudget:
    checks: int = 0

    def charge(self) -> None:
        if self.checks >= MAX_PLACEMENT_CHECKS:
            raise SearchLimitReached
        self.checks += 1


@dataclass(frozen=True, slots=True)
class _Placed:
    item: Item
    placement: Placement
    box: Box


class PackingBin:
    def __init__(self, carton: Carton, instance_id: str):
        self.carton = carton
        self.instance_id = instance_id
        self.bounds = inside_dimensions(carton)
        self.remaining_payload = carton.max_payload_g
        self.placed: dict[str, _Placed] = {}
        self.supported_loads: dict[str, int] = {}

    def snapshot(self) -> PackedCarton:
        return PackedCarton(
            self.instance_id, self.carton, tuple(record.placement for record in self.placed.values()),
        )

    def _points(self, item: Item, sweep: Sweep):
        bases_by_top: dict[int, list[Box]] = {0: []}
        if item.product.clearance_mm == 0:
            for record in self.placed.values():
                base = record.item.product
                rating = base.max_top_load_g
                if (
                    base.clearance_mm == 0 and base.stackable and not base.fragile
                    and rating is not None
                    and self.supported_loads.get(record.item.instance_id, 0) + item.product.mass_g <= rating
                ):
                    bases_by_top.setdefault(record.box.high[2], []).append(record.box)
        for z, bases in sorted(bases_by_top.items()):
            intersecting = [
                record.box for record in self.placed.values() if record.box.low[2] <= z < record.box.high[2]
            ]
            xs = sorted({0, *(box.high[0] for box in intersecting), *(base.low[0] for base in bases)})
            ys = sorted({0, *(box.high[1] for box in intersecting), *(base.low[1] for base in bases)})
            if sweep == "yx":
                yield from ((x, y, z) for y, x in coordinates(ys, xs))
            else:
                yield from ((x, y, z) for x, y in coordinates(xs, ys))

    def _support_path(self, box: Box, item: Item) -> tuple[str, ...] | None:
        if box.low[2] == 0:
            return ()
        if item.product.clearance_mm:
            return None
        for item_id, record in self.placed.items():
            if not box.rests_on(record.box):
                continue
            path = []
            ancestor = item_id
            while ancestor is not None:
                base = self.placed[ancestor]
                product = base.item.product
                rating = product.max_top_load_g
                if (
                    product.clearance_mm or not product.stackable or product.fragile or rating is None
                    or self.supported_loads.get(ancestor, 0) + item.product.mass_g > rating
                ):
                    break
                path.append(ancestor)
                ancestor = base.placement.supported_by
            if ancestor is None:
                return tuple(path)
        return None

    def add(self, item: Item, sweep: Sweep, budget: CheckBudget) -> bool:
        if item.product.mass_g > self.remaining_payload:
            return False
        pad = item.product.clearance_mm
        options = [
            (rotation, oriented, envelope)
            for rotation, oriented in allowed_orientations(item)
            if fits_dimensions(envelope := padded_dimensions(oriented, pad), self.bounds)
        ]
        if not options:
            return False
        if sweep == "xy":
            options.reverse()

        for point in self._points(item, sweep):
            for rotation, oriented, envelope in options:
                budget.charge()
                box = Box.at(point, envelope)
                if not fits_dimensions(box.high, self.bounds) or any(
                    box.overlaps(record.box) for record in self.placed.values()
                ):
                    continue
                support_path = self._support_path(box, item)
                if support_path is None:
                    continue
                x, y, z = point
                placement = Placement(
                    item_id=item.instance_id, product_sku=item.product.sku, rotation=rotation,
                    original_dimensions_mm=item.dimensions_mm, oriented_dimensions_mm=oriented, clearance_mm=pad,
                    envelope_origin_mm=point, envelope_dimensions_mm=envelope, product_origin_mm=(x + pad, y + pad, z + pad),
                    mass_g=item.product.mass_g, supported_by=support_path[0] if support_path else None,
                )
                self.placed[item.instance_id] = _Placed(item, placement, box)
                self.remaining_payload -= item.product.mass_g
                for base in support_path:
                    self.supported_loads[base] = self.supported_loads.get(base, 0) + item.product.mass_g
                return True
        return False
