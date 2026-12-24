from ..schemas import Rotation
from .models import Axes, Item

AXIS_ORDER: dict[Rotation, Axes] = {
    "LWH": (0, 1, 2), "LHW": (0, 2, 1), "WLH": (1, 0, 2),
    "WHL": (1, 2, 0), "HLW": (2, 0, 1), "HWL": (2, 1, 0),
}


def oriented_dimensions(dimensions: Axes, rotation: Rotation) -> Axes:
    x, y, z = AXIS_ORDER[rotation]
    return dimensions[x], dimensions[y], dimensions[z]


def padded_dimensions(dimensions: Axes, clearance_mm: int) -> Axes:
    x, y, z = dimensions
    padding = 2 * clearance_mm
    return x + padding, y + padding, z + padding


def allowed_orientations(item: Item) -> tuple[tuple[Rotation, Axes], ...]:
    selected: dict[Axes, Rotation] = {}
    for rotation in AXIS_ORDER:
        if rotation in item.product.rotations:
            selected.setdefault(oriented_dimensions(item.dimensions_mm, rotation), rotation)
    return tuple((rotation, dimensions) for dimensions, rotation in selected.items())
