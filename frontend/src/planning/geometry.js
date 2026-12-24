// Backend X/Y/Z are length/width/up. Three.js is +Y up, with backend width running along -Z.
export function toSceneBox([x, y, z], [length, width, height], scale = 1) {
  return {
    center: [(x + length / 2) * scale, (z + height / 2) * scale, -(y + width / 2) * scale],
    size: [length * scale, height * scale, width * scale],
  };
}

export function cartonDimensions(carton) {
  return [carton.internal_length_mm, carton.internal_width_mm, carton.internal_height_mm];
}

export function sceneCarton(carton) {
  const dimensions = cartonDimensions(carton);
  const scale = 4 / Math.max(...dimensions);
  return { scale, box: toSceneBox([0, 0, 0], dimensions, scale) };
}

export function scenePlacement(placement, scale) {
  return {
    product: toSceneBox(placement.product_origin_mm, placement.oriented_dimensions_mm, scale),
    clearance: placement.clearance_mm > 0
      ? toSceneBox(placement.envelope_origin_mm, placement.envelope_dimensions_mm, scale) : null,
  };
}
