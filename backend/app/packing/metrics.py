from collections import Counter

from .geometry import inside_dimensions, volume
from .models import CartonUsage, Layout, Metrics, PackingInput


def measure_candidate(inputs: PackingInput, layout: Layout) -> tuple[tuple[CartonUsage, ...], Metrics]:
    expected = {carton.sku: carton for carton in inputs.cartons}
    used = [expected[packed.carton.sku] for packed in layout.cartons]
    usage = tuple(CartonUsage(sku, count) for sku, count in sorted(Counter(carton.sku for carton in used).items()))

    internal = sum(volume(inside_dimensions(carton)) for carton in used)
    occupied = sum(volume(item.dimensions_mm) for item in inputs.items)
    envelopes = sum(
        volume(placement.envelope_dimensions_mm)
        for packed in layout.cartons
        for placement in packed.placements
    )
    purchase = sum(carton.unit_cost_minor for carton in used)
    preparation = sum(carton.preparation_cost_minor for carton in used)
    new = [carton for carton in used if carton.kind == "new"]
    material_masses = [carton.material_mass_g for carton in new]

    return usage, Metrics(
        total_product_mass_g=sum(item.product.mass_g for item in inputs.items),
        carton_count=len(used),
        total_carton_tare_g=sum(carton.tare_g for carton in used),
        internal_volume_mm3=internal,
        occupied_product_volume_mm3=occupied,
        padded_envelope_volume_mm3=envelopes,
        unoccupied_product_volume_mm3=internal - occupied,
        utilization_percent=round(100 * occupied / internal, 4),
        carton_unit_cost_total_minor=purchase,
        preparation_cost_total_minor=preparation,
        declared_packaging_cost_minor=purchase + preparation,
        new_carton_count=len(new),
        recovered_carton_count=len(used) - len(new),
        known_new_carton_material_mass_g=(
            None if None in material_masses else sum(mass for mass in material_masses if mass is not None)
        ),
    )
