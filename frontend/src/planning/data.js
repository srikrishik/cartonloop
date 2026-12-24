export const MODE_NAMES = { 'cost-first': 'Cost-first', 'eco-first': 'Eco-first', balanced: 'Balanced' };
export const STRATEGY_NAMES = { conventional: 'Conventional', independent: 'Independent', global: 'Global' };
export const RUN_NAMES = { optimization: 'Optimization', benchmark: 'Benchmark', scenario: 'Scenario' };
export const REASON_NAMES = {
  assigned: 'Assigned',
  no_candidate_found: 'No candidate found',
  stock_conflict: 'Stock conflict',
  solver_no_incumbent: 'No solver incumbent',
  unassigned_in_incumbent: 'Unassigned in incumbent',
};
export const MAX_BATCH = 50;
export const MAX_ITEMS = 10;
const currency = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR' });
const number = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 3 });
const dateTime = new Intl.DateTimeFormat('en-IN', { dateStyle: 'medium', timeStyle: 'short' });
const productColors = ['#23a786', '#e5a14d', '#558bd4', '#da7566', '#9873cf', '#a3b43a', '#d05c9a', '#547c8e', '#ca7546', '#28abc4'];

export const money = (paise) => paise == null ? 'Unavailable' : currency.format(paise / 100);
export const formatNumber = (value) => value == null ? 'Unavailable' : number.format(value);
export const knownMass = (value) => value == null ? 'Unknown' : `${formatNumber(value)} g`;
export const formatDate = (date) => dateTime.format(new Date(date));
export const liters = (mm3) => mm3 == null ? 'Unavailable' : `${formatNumber(mm3 / 1_000_000)} L`;
export const percent = (value) => value == null ? 'Unavailable' : `${formatNumber(value)}%`;
export const duration = (ms) => ms == null ? 'Unavailable' : ms >= 1000 ? `${formatNumber(ms / 1000)} s` : `${formatNumber(ms)} ms`;
export const quantity = (order) => order.lines.reduce((sum, line) => sum + line.quantity, 0);
export const dimensions = (values) => `${values.join(' × ')} mm`;
export const cartonText = (usage) => usage.length ? usage.map(({ sku, quantity }) => `${sku} × ${quantity}`).join(', ') : 'Unassigned';
export const runLink = (id) => `#optimization/${id}`;
export const scenarioLink = (id) => `#scenarios/${id}`;

export function findSavedCandidate(run, assignment) {
  if (!assignment?.candidate_id) return null;
  const order = run.pool.orders.find(({ order_id }) => order_id === assignment.order_id);
  return order?.candidates.find((candidate) =>
    candidate.candidate_id === assignment.candidate_id && candidate.validation.valid
  ) || null;
}

export function materialMetric(totals, objective) {
  return objective.material_basis === 'new_carton_count_proxy'
    ? { label: 'New carton count (proxy)', value: formatNumber(totals.new_cartons) }
    : { label: 'Known new material', value: knownMass(totals.known_new_material_mass_g) };
}

export function describeSavings(paise) {
  if (paise == null) return 'Unavailable';
  if (paise === 0) return `Equal cost (${money(0)})`;
  return paise > 0 ? `${money(paise)} lower` : `${money(-paise)} higher`;
}

export function productColorMap(candidate) {
  const skus = [...new Set(candidate.layout.cartons.flatMap((carton) =>
    carton.placements.map((placement) => placement.product_sku)
  ))].sort();
  return Object.fromEntries(skus.map((sku, index) => [sku, productColors[index % productColors.length]]));
}

export function packingFrame(placements, step) {
  const count = Math.min(Math.max(step, 0), placements.length);
  return { visible: placements.slice(0, count), selected: placements[count - 1] || null, step: count };
}

export function benchmarkSeries(plans, metric) {
  return plans.map((plan) => ({
    name: STRATEGY_NAMES[plan.strategy],
    strategy: plan.strategy,
    value: !plan.solution_available ? null : metric === 'cost'
      ? plan.metrics.totals.packaging_cost_minor / 100
      : metric === 'items' ? plan.metrics.assigned_items : plan.metrics.assigned_orders,
  }));
}
