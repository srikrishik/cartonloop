import { cartonText, describeSavings, knownMass, liters, money, REASON_NAMES } from './data.js';

export function ScenarioComparison({ run, plan }) {
  const scenario = run.scenario;
  const comparison = scenario.comparison;
  const current = scenario.scenario_totals;
  const original = scenario.original_totals;
  const metrics = [
    ['Assigned orders', comparison?.reference_assigned_orders, comparison?.result_assigned_orders],
    ['Unassigned orders', comparison && plan.metrics.requested_orders - comparison.reference_assigned_orders,
      comparison && plan.metrics.requested_orders - comparison.result_assigned_orders],
    ['Modeled cost', original && money(original.packaging_cost_minor), current && money(current.packaging_cost_minor)],
    ['New / recovered cartons', original && `${original.new_cartons} / ${original.recovered_cartons}`,
      current && `${current.new_cartons} / ${current.recovered_cartons}`],
    ['Known new material mass', original && knownMass(original.known_new_material_mass_g),
      current && knownMass(current.known_new_material_mass_g)],
    ['Void volume', original && liters(original.void_volume_mm3), current && liters(current.void_volume_mm3)],
  ];
  return <section className="panel planning-panel run-section" aria-labelledby="scenario-summary">
    <div className="section-heading"><div><h2 id="scenario-summary">Original vs. shortage preview</h2>
      <p className="muted">Applied to the saved snapshot. Live stock remains unchanged.</p></div></div>
    <div className="scenario-impact">
      <div>
        <h3>Stock changes</h3>
        <ul className="reasons">{scenario.inventory_changes.map((change) => <li key={change.sku}>
          {change.sku} · {change.original_stock} → {change.scenario_stock}
        </li>)}</ul>
        {scenario.newly_unassigned_order_ids.length > 0 && <p className="muted">
          Newly unassigned: <strong>{scenario.newly_unassigned_order_ids.join(', ')}</strong>
        </p>}
        {scenario.newly_assigned_order_ids.length > 0 && <p className="muted">
          Newly assigned: <strong>{scenario.newly_assigned_order_ids.join(', ')}</strong>
        </p>}
      </div>
      <div>
        <h3>Matched-order cost</h3>
        <p className="comparison-value">{describeSavings(comparison?.matched_cost_savings_minor)}</p>
        <p className="muted">{comparison ? `${comparison.matched_order_ids.length} orders assigned in both plans.` : 'A comparable solver result is unavailable.'}</p>
      </div>
    </div>
    <div className="table-scroll" role="region" tabIndex={0} aria-label="Scenario metrics">
      <table className="data-table"><thead><tr><th scope="col">Metric</th><th scope="col">Original</th><th scope="col">Scenario</th></tr></thead>
        <tbody>{metrics.map(([label, before, after]) => <tr key={label}>
          <th scope="row">{label}</th><td>{before ?? 'Unavailable'}</td><td>{after ?? 'Unavailable'}</td>
        </tr>)}</tbody>
      </table>
    </div>
    <h3 className="subheading">Changed assignments</h3>
    {scenario.assignment_changes.length ? (
      <div className="table-scroll" role="region" tabIndex={0} aria-label="Changed carton allocations">
        <table className="data-table"><thead><tr><th scope="col">Order</th><th scope="col">Original cartons</th><th scope="col">Scenario cartons</th><th scope="col">Outcome</th></tr></thead>
          <tbody>{scenario.assignment_changes.map((change) => <tr key={change.order_id}>
            <th scope="row">{change.order_id}</th><td>{cartonText(change.previous_cartons)}</td><td>{cartonText(change.current_cartons)}</td>
            <td>{REASON_NAMES[change.current_reason] || change.current_reason}</td>
          </tr>)}</tbody>
        </table>
      </div>
    ) : <p className="muted">The preview retained the original assignments.</p>}
  </section>;
}
