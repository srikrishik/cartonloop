from dataclasses import dataclass
from math import prod

from ..schemas import Carton
from .models import Axes


def inside_dimensions(carton: Carton) -> Axes:
    return carton.internal_length_mm, carton.internal_width_mm, carton.internal_height_mm


def fits_dimensions(dimensions: Axes, bounds: Axes) -> bool:
    return all(length <= limit for length, limit in zip(dimensions, bounds, strict=True))


def volume(dimensions: Axes) -> int:
    return prod(dimensions)


@dataclass(frozen=True, slots=True)
class Box:
    low: Axes
    high: Axes

    @classmethod
    def at(cls, origin: Axes, dimensions: Axes) -> "Box":
        x, y, z = origin
        length, width, height = dimensions
        return cls(origin, (x + length, y + width, z + height))

    def overlaps(self, other: "Box") -> bool:
        return all(
            self.low[axis] < other.high[axis] and other.low[axis] < self.high[axis]
            for axis in range(3)
        )

    def rests_on(self, base: "Box") -> bool:
        return self.low[2] == base.high[2] and all(
            base.low[axis] <= self.low[axis] and self.high[axis] <= base.high[axis]
            for axis in (0, 1)
        )
