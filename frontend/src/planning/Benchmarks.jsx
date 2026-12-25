import { useState } from 'react';
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { CarbonEstimate } from '../advanced/CarbonEstimate.jsx';
import { benchmarkSeries, describeSavings, duration, formatNumber, knownMass, liters, materialMetric, money, percent, STRATEGY_NAMES } from './data.js';

const chartColors = { conventional: '#748b83', independent: '#c38854', global: '#277659' };

export default function Benchmarks({ run }) {
  const [metric, setMetric] = useState('orders');
  const data = benchmarkSeries(run.plans, metric);
  const rows = [
    ['Orders assigned', (m) => `${m.assigned_orders} / ${m.requested_orders} (${percent(m.coverage_percent)})`],
    ['Physical items assigned', (m) => `${m.assigned_items} / ${m.requested_items}`],
    ['Modeled packaging cost', (m) => money(m.totals.packaging_cost_minor)],
    ['New cartons', (m) => formatNumber(m.totals.new_cartons)],
    ['Recovered cartons', (m) => formatNumber(m.totals.recovered_cartons)],
    ['Known new material mass', (m) => knownMass(m.totals.known_new_material_mass_g)],
    ...(run.objective.material_basis === 'new_carton_count_proxy'
      ? [['New carton count (proxy)', (m) => materialMetric(m.totals, run.objective).value]] : []),
    ['Void volume', (m) => liters(m.totals.void_volume_mm3)],
    ['Space utilization', (m) => percent(m.totals.utilization_percent)],
    ['Allocation time', (_m, plan) => duration(plan.allocation_ms)],
    ['Solver stages · coverage / objective', (_m, plan) => plan.solver
      ? `${plan.solver.fulfillment.status} / ${plan.solver.objective.status}` : 'Sequential'],
  ];
  return <div className="benchmark-content">
    <section className="panel planning-panel benchmark-card" aria-labelledby="benchmark-heading">
      <div className="section-heading"><div><h2 id="benchmark-heading">Strategy comparison</h2>
        <p className="muted">Each strategy starts with the same stock and validated candidate pool.</p></div>
        <label className="field chart-picker"><span>Chart metric</span>
          <select value={metric} onChange={(event) => setMetric(event.target.value)}>
            <option value="orders">Orders assigned</option><option value="items">Items assigned</option><option value="cost">Modeled cost (INR)</option>
          </select>
        </label>
      </div>
      <div className="benchmark-chart">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} margin={{ top: 12, right: 10, bottom: 8, left: 0 }}>
            <CartesianGrid stroke="#dce7e0" vertical={false} />
            <XAxis dataKey="name" axisLine={false} tickLine={false} tick={{ fill: '#435e52', fontSize: 11 }} />
            <YAxis width={55} axisLine={false} tickLine={false} allowDecimals={metric === 'cost'}
              tickFormatter={metric === 'cost' ? (value) => `₹${formatNumber(value)}` : formatNumber}
              tick={{ fill: '#435e52', fontSize: 11 }} />
            <Tooltip labelStyle={{ color: '#183b2d' }} cursor={{ fill: '#e7f1e9' }}
              formatter={(value) => [metric === 'cost' ? money(Math.round(value * 100)) : formatNumber(value),
                metric === 'cost' ? 'Modeled cost' : metric === 'orders' ? 'Orders assigned' : 'Items assigned']} />
            <Bar dataKey="value" radius={[5, 5, 0, 0]} maxBarSize={76} isAnimationActive={false}>
              {data.map((entry) => <Cell key={entry.strategy} fill={chartColors[entry.strategy]} />)}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
      <p className="muted chart-note">Totals cover each strategy’s assigned orders. Use the matched-order figures to compare costs at common coverage.</p>
      <div className="table-scroll" role="region" tabIndex={0} aria-label="Absolute benchmark metrics">
        <table className="data-table benchmark-table">
          <thead><tr><th scope="col">Metric</th>{run.plans.map((plan) => <th scope="col" key={plan.strategy}>{STRATEGY_NAMES[plan.strategy]}</th>)}</tr></thead>
          <tbody>{rows.map(([label, getValue]) => <tr key={label}>
            <th scope="row">{label}</th>{run.plans.map((plan) => <td key={plan.strategy}>{plan.solution_available || label.startsWith('Solver')
              ? getValue(plan.metrics, plan) : 'Unavailable'}</td>)}
          </tr>)}</tbody>
        </table>
      </div>
    </section>
    <section className="panel planning-panel run-section" aria-labelledby="matched-heading">
      <div className="section-heading"><div><h2 id="matched-heading">Matched-order comparisons</h2>
        <p className="muted">Compare the global plan on orders that both strategies assigned.</p></div></div>
      {run.comparisons.length === 0 && <p className="muted">No global comparison is available for this run.</p>}
      <div className="matched-grid">
        {run.comparisons.map((comparison) => <div className="matched-card" key={comparison.reference_strategy}
          aria-label={`Global versus ${STRATEGY_NAMES[comparison.reference_strategy]}`}>
          <h3>Global vs. {STRATEGY_NAMES[comparison.reference_strategy].toLowerCase()}</h3>
          <div className="comparison-value">{describeSavings(comparison.matched_cost_savings_minor)}</div>
          <p className="muted">Modeled cost on {comparison.matched_order_ids.length} matched orders</p>
          <dl className="fact-grid">
            <div><dt>Orders assigned</dt><dd>{comparison.reference_assigned_orders} → {comparison.result_assigned_orders}</dd></div>
            <div><dt>Matched costs</dt><dd>{money(comparison.matched_reference?.packaging_cost_minor)} → {money(comparison.matched_result?.packaging_cost_minor)}</dd></div>
            <div><dt>Matched void</dt><dd>{liters(comparison.matched_reference?.void_volume_mm3)} → {liters(comparison.matched_result?.void_volume_mm3)}</dd></div>
            <div><dt>Matched known new material</dt><dd>{comparison.matched_reference && comparison.matched_result
              ? `${knownMass(comparison.matched_reference.known_new_material_mass_g)} → ${knownMass(comparison.matched_result.known_new_material_mass_g)}`
              : 'Unavailable'}</dd></div>
          </dl>
        </div>)}
      </div>
    </section>
    <CarbonEstimate runId={run.run_id} />
  </div>;
}
