from dataclasses import dataclass, replace
from typing import Annotated
from uuid import UUID

from pydantic import Field

from ..database import Database
from ..errors import DataError, Issue
from ..planning.history import get_run
from ..planning.models import Strategy
from ..planning.selected import assigned_candidates
from ..schemas import Identifier, Payload
from .geometry import volume
from .inputs import make_input
from .models import Axes, Finding, Layout, Placement
from .validator import validate_candidate

Extra = Annotated[int, Field(strict=True, ge=0, le=1000)]


class DesignRequest(Payload):
    run_id: UUID
    order_id: Identifier
    strategy: Strategy = "global"
    carton_index: Annotated[int, Field(strict=True, ge=0, le=9)] = 0
    extra_mm: tuple[Extra, Extra, Extra] = (0, 0, 0)
    board_mm: Annotated[int, Field(strict=True, ge=1, le=25)]


@dataclass(frozen=True, slots=True)
class CartonDesign:
    source_carton_sku: str
    internal_mm: Axes
    extra_mm: Axes
    board_mm: int
    internal_volume_mm3: int
    product_volume_mm3: int
    utilization_percent: float
    placements: tuple[Placement, ...]
    warnings: tuple[Finding, ...]
    svg: str


def design_carton(database: Database, request: DesignRequest) -> CartonDesign:
    run = get_run(database, request.run_id)
    plan = next((plan for plan in run.plans if plan.strategy == request.strategy), None)
    candidate = assigned_candidates(run, plan).get(request.order_id) if plan else None
    if candidate is None or request.carton_index >= len(candidate.layout.cartons):
        raise DataError(422, Issue(field="carton_index", message="Select a carton from an assigned order and strategy in this run."))
    order = next(order for order in run.snapshot.orders if order.order_id == request.order_id)
    inputs = make_input(order, {product.sku: product for product in run.snapshot.products}, run.snapshot.cartons)
    packed = candidate.layout.cartons[request.carton_index]
    validation = validate_candidate(inputs, candidate.layout)
    if not validation.valid:
        raise DataError(422, Issue(field="run_id", message="The saved packing layout failed independent revalidation."))

    # The envelope already contains the handling clearance. Keep every saved coordinate
    # and the supporting floor, then add any requested allowance at the far faces.
    upper = tuple(
        max(placement.envelope_origin_mm[axis] + placement.envelope_dimensions_mm[axis] for placement in packed.placements)
        for axis in range(3)
    )
    inside = tuple(edge + margin for edge, margin in zip(upper, request.extra_mm, strict=True))
    if min(inside) < 10 or max(inside) > 2500:
        raise DataError(422, Issue(field="extra_mm", message="Conceptual dielines support internal sides from 10 to 2,500 mm."))
    length, width, height = inside
    board = request.board_mm
    carton = packed.carton.model_copy(update={
        "internal_length_mm": length, "internal_width_mm": width, "internal_height_mm": height,
        "external_length_mm": length + 2 * board, "external_width_mm": width + 2 * board,
        "external_height_mm": height + 2 * board,
    })
    item_ids = {placement.item_id for placement in packed.placements}
    subset = replace(inputs, items=tuple(item for item in inputs.items if item.instance_id in item_ids), cartons=(carton,))
    proposal = Layout(request.order_id, (replace(packed, carton=carton),))
    checked = validate_candidate(subset, proposal)
    if not checked.valid:
        raise DataError(422, Issue(field="extra_mm", message="The suggested interior failed the packing constraints."))
    internal_volume = volume(inside)
    product_volume = sum(volume(placement.oriented_dimensions_mm) for placement in packed.placements)
    return CartonDesign(
        packed.carton.sku, inside, request.extra_mm, board, internal_volume, product_volume,
        round(100 * product_volume / internal_volume, 4), packed.placements, checked.warnings, _dieline(inside, board),
    )


def _dieline(inside: Axes, board: int) -> str:
    length, width, height = inside
    long_pitch, short_pitch, body = length + board, width + board, height + board
    edges = (0, long_pitch, long_pitch + short_pitch, 2 * long_pitch + short_pitch, 2 * (long_pitch + short_pitch))
    right = edges[-1]
    flap = min(long_pitch, short_pitch) / 2
    gap = min(board / 2, min(long_pitch, short_pitch) / 8)
    tab = min(25, short_pitch / 3, body / 3)
    # Trace the outer cut with small gaps where neighbouring flaps separate.
    outline = [(0, 0)]
    for start, end in zip(edges[:-1], edges[1:], strict=True):
        outline.extend(((start + gap, 0), (start + gap, -flap), (end - gap, -flap), (end - gap, 0), (end, 0)))
    outline.append((right, body))
    for start, end in zip(reversed(edges[:-1]), reversed(edges[1:]), strict=True):
        outline.extend(((end - gap, body), (end - gap, body + flap), (start + gap, body + flap), (start + gap, body), (start, body)))
    outline.extend(((-tab, body - tab / 2), (-tab, tab / 2)))
    cut = " ".join(f"{x:g},{y:g}" for x, y in outline)
    folds = "".join(f'<path d="M{x} 0V{body}"/>' for x in edges[:-1])
    folds += "".join(
        f'<path d="M{start + gap:g} {y}H{end - gap:g}"/>'
        for start, end in zip(edges[:-1], edges[1:], strict=True) for y in (0, body)
    )
    # Keep annotation text readable even for long, shallow cartons.
    font = max(4, min(min(long_pitch, short_pitch, body) / 4, 0.025 * (right + body), 32))
    pad = font * 3
    x_min, y_min = -pad - tab, -flap - 5 * font
    page_width = max(right + pad * 2 + tab, 36 * font)
    page_height = body + 2 * flap + 12 * font
    labels = "".join(
        f'<text x="{(start + end) / 2:g}" y="{body / 2:g}" text-anchor="middle">{end - start}</text>'
        for start, end in zip(edges[:-1], edges[1:], strict=True)
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{page_width:g}mm" height="{page_height:g}mm" '
        f'viewBox="{x_min:g} {y_min:g} {page_width:g} {page_height:g}" role="img" aria-labelledby="title">'
        '<title id="title">Conceptual carton dieline</title>'
        f'<g fill="none" stroke-width="{max(0.3, font / 9):g}">'
        f'<polygon points="{cut}" stroke="#202721" id="cut-lines"/>'
        f'<g stroke="#125aa2" stroke-dasharray="{font / 2:g} {font / 3:g}" id="fold-lines">{folds}</g></g>'
        f'<g fill="#202721" font-family="sans-serif" font-size="{font:g}">{labels}'
        f'<text x="0" y="{-flap - 3 * font:g}">Internal {length} × {width} × {height} mm</text>'
        f'<text x="0" y="{-flap - font:g}">Board {board} mm · body pitch {body} mm</text>'
        f'<text x="0" y="{body + flap + 2 * font:g}">Panel pitches in mm · flap depth {flap:g} mm</text>'
        f'<text x="0" y="{body + flap + 4 * font:g}">Solid: cut · Dashed: fold · Concept only</text>'
        '</g></svg>'
    )
