import assert from 'node:assert/strict';
import { test } from 'node:test';
import { api } from '../src/api.js';
import { runPath, runsPath, submitBatch, submitScenario } from '../src/planning/client.js';
import { benchmarkSeries, describeSavings, findSavedCandidate, materialMetric, packingFrame, productColorMap } from '../src/planning/data.js';
import { sceneCarton, scenePlacement, toSceneBox } from '../src/planning/geometry.js';

test('maps backend X/Y/Z to +X/-Z/+Y with the correct center and bounds', () => {
  assert.deepEqual(toSceneBox([5, 7, 11], [20, 14, 8]), {
    center: [15, 15, -14], size: [20, 8, 14],
  });
  const { box, scale } = sceneCarton({ internal_length_mm: 200, internal_width_mm: 100, internal_height_mm: 50 });
  assert.deepEqual({ box, scale }, { box: { center: [2, .5, -1], size: [4, 1, 2] }, scale: .02 });
});

test('preserves saved oriented dimensions, exact padding geometry, and a shared scale', () => {
  const placement = {
    rotation: 'WLH', original_dimensions_mm: [14, 20, 8], oriented_dimensions_mm: [20, 14, 8],
    clearance_mm: 3, product_origin_mm: [5, 7, 11], envelope_origin_mm: [2, 4, 8],
    envelope_dimensions_mm: [26, 20, 14],
  };
  assert.deepEqual(scenePlacement(placement, .25), {
    product: { center: [3.75, 3.75, -3.5], size: [5, 2, 3.5] },
    clearance: { center: [3.75, 3.75, -3.5], size: [6.5, 3.5, 5] },
  });
  assert.equal(scenePlacement({ ...placement, clearance_mm: 0 }, 1).clearance, null);
});

test('guide reveals items in the saved sequence and highlights the current item', () => {
  const placements = [{ item_id: 'B:1' }, { item_id: 'A:1' }];
  assert.deepEqual(packingFrame(placements, 0), { step: 0, visible: [], selected: null });
  assert.deepEqual(packingFrame(placements, 1), { step: 1, visible: [placements[0]], selected: placements[0] });
  assert.deepEqual(packingFrame(placements, 5), { step: 2, visible: placements, selected: placements[1] });
});

test('color legend assigns distinct colors to different products and shares colors across cartons', () => {
  const first = { product_sku: 'C' };
  const second = { product_sku: 'B' };
  const colors = productColorMap({ layout: { cartons: [{ placements: [first, second] }, { placements: [first] }] } });
  assert.notEqual(colors.B, colors.C);
  assert.deepEqual(Object.keys(colors), ['B', 'C']);
});

test('saved geometry lookup is scoped to the selected order and validated candidate', () => {
  const candidate = { candidate_id: 'pack-1', validation: { valid: true }, layout: { cartons: ['saved'] } };
  const saved = { pool: { orders: [{ order_id: 'PAST', candidates: [candidate,
    { candidate_id: 'bad', validation: { valid: false } }] }] } };
  assert.equal(findSavedCandidate(saved, { order_id: 'PAST', candidate_id: 'pack-1' }), candidate);
  assert.equal(findSavedCandidate(saved, { order_id: 'OTHER', candidate_id: 'pack-1' }), null);
  assert.equal(findSavedCandidate(saved, { order_id: 'PAST', candidate_id: 'bad' }), null);
});

test('benchmark shows signed matched costs, preserves an unavailable plan, and labels proxies', () => {
  assert.match(describeSavings(-1350), /13\.50 higher/);
  assert.match(describeSavings(0), /Equal cost/);
  assert.match(describeSavings(125), /1\.25 lower/);
  assert.equal(describeSavings(null), 'Unavailable');
  const plans = [
    { strategy: 'independent', solution_available: true, metrics: { totals: { packaging_cost_minor: 3250 } } },
    { strategy: 'global', solution_available: false, metrics: {} },
  ];
  assert.deepEqual(benchmarkSeries(plans, 'cost').map((entry) => entry.value), [32.5, null]);
  assert.deepEqual(materialMetric({ new_cartons: 2, known_new_carton_material_mass_g: null }, { material_basis: 'new_carton_count_proxy' }),
    { label: 'New carton count (proxy)', value: '2' });
});

test('planning requests use the real route shapes and preserve zero-stock overrides', async (t) => {
  const calls = [];
  t.mock.method(globalThis, 'fetch', async (url, options) => {
    calls.push({ url, method: options.method, body: JSON.parse(options.body) });
    return new Response(JSON.stringify({ run_id: 'saved' }), { status: 201 });
  });
  await submitBatch('optimize', ['A', 'B'], 'balanced', 2000);
  await submitBatch('benchmark', ['A'], 'cost-first', 5000);
  await submitScenario('saved', [{ sku: 'REC', stock: 0 }], '');
  assert.deepEqual(calls, [
    { url: '/api/planning/optimize', method: 'POST', body: { order_ids: ['A', 'B'], mode: 'balanced', stage_time_limit_ms: 2000 } },
    { url: '/api/planning/benchmark', method: 'POST', body: { order_ids: ['A'], mode: 'cost-first', stage_time_limit_ms: 5000 } },
    { url: '/api/planning/scenario', method: 'POST', body: { base_run_id: 'saved', stock_overrides: [{ sku: 'REC', stock: 0 }] } },
  ]);
  assert.equal(runsPath(13, 12), '/planning/runs?limit=13&offset=12');
  assert.equal(runPath('invalid/slash'), '/planning/runs/invalid%2Fslash');
});

test('planning request errors preserve the backend field error for the user', async (t) => {
  t.mock.method(globalThis, 'fetch', async () => new Response(JSON.stringify({
    detail: [{ field: 'stock_overrides', message: 'Quantity exceeds saved stock.' }],
  }), { status: 422 }));
  await assert.rejects(api('/planning/scenario'), /stock overrides · Quantity exceeds saved stock/);
});

test('INR form amounts convert to exact integer paise and preserve zero and unknown', async () => {
  const { toPaise } = await import('../src/customer/values.js');
  assert.equal(toPaise('0'), 0);
  assert.equal(toPaise('40.30'), 4030);
  assert.equal(toPaise('001.05'), 105);
  assert.equal(toPaise(''), null);
  assert.throws(() => toPaise('0.001'), /two decimal places/);
  assert.throws(() => toPaise('21474836.48'), /supported range/);
});

test('optional assessment inputs preserve unknown and distinguish false from omitted', async () => {
  const { optionalBoolean, optionalNumber } = await import('../src/customer/values.js');
  assert.equal(optionalBoolean('false'), false);
  assert.equal(optionalBoolean('true'), true);
  assert.equal(optionalBoolean(''), null);
  assert.equal(optionalNumber('0'), 0);
  assert.equal(optionalNumber(''), null);
});

test('the planning client forwards a stable idempotency key when provided', async (t) => {
  t.mock.method(globalThis, 'fetch', async (_url, options) => {
    assert.equal(options.headers['Idempotency-Key'], 'b48a7de1-b43d-41f8-ae0b-24a2010d7d9f');
    return new Response(JSON.stringify({ run_id: 'saved' }), { status: 201 });
  });
  await submitBatch('optimize', ['A'], 'balanced', 2000, undefined, 'b48a7de1-b43d-41f8-ae0b-24a2010d7d9f');
});
