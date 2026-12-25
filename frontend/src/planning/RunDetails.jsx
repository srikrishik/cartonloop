import { lazy, Suspense, useState } from 'react';
import {
  cartonText, duration, findSavedCandidate, formatDate, formatNumber, liters, materialMetric, MODE_NAMES, money,
  percent, REASON_NAMES, RUN_NAMES, runLink, scenarioLink, STRATEGY_NAMES,
} from './data.js';
import { Badge } from './shared.jsx';
import { PackingGuide } from './PackingGuide.jsx';
import { ScenarioComparison } from './ScenarioComparison.jsx';

const Benchmarks = lazy(() => import('./Benchmarks.jsx'));

export function RunDetails({ run, justCreated }) {
  const [strategy, setStrategy] = useState('global');
  const [tab, setTab] = useState(run.kind === 'benchmark' ? 'benchmarks' : 'packing');
  const [orderId, setOrderId] = useState(null);
  const plan = run.plans.find((entry) => entry.strategy === strategy) || run.plans.at(-1);
  const assignment = plan.assignments.find((entry) => entry.order_id === orderId)
    || plan.assignments.find((entry) => entry.candidate_id) || plan.assignments[0];
  const candidate = findSavedCandidate(run, assignment);

  return <>
    <header className="welcome workspace-hero run-hero">
      <div>
        <div className="inline-actions">
          <Badge>Saved {RUN_NAMES[run.kind].toLowerCase()}</Badge><Badge>Advisory</Badge>
        </div>
        <h1>{RUN_NAMES[run.kind]} results</h1>
        <p>{MODE_NAMES[run.objective.mode]} · {formatDate(run.created_at)} · {run.run_id.slice(0, 8)}</p>
        {justCreated && <p className="run-confirmation" role="status">Run saved to history.</p>}
      </div>
      <div className="inline-actions">
        <a className="button hero-action" href={scenarioLink(run.run_id)}>Simulate shortage</a>
        <a className="button secondary" href="#optimization">New batch</a>
      </div>
    </header>
    {run.parent_run_id && <p className="parent-link"><a className="text-button" href={runLink(run.parent_run_id)}>Open original run</a></p>}
    <MetricsStrip plan={plan} objective={run.objective} />
    {run.kind === 'scenario' && <ScenarioComparison run={run} plan={plan} />}
    {run.kind === 'benchmark' && <nav aria-label="Run result views" className="view-switch">
      <button type="button" aria-pressed={tab === 'benchmarks'} onClick={() => setTab('benchmarks')}>Benchmark comparison</button>
      <button type="button" aria-pressed={tab === 'packing'} onClick={() => setTab('packing')}>Inspect packing</button>
    </nav>}
    {tab === 'benchmarks' ? (
      <Suspense fallback={<p className="feedback" role="status">Loading benchmark charts…</p>}>
        <Benchmarks run={run} />
      </Suspense>
    ) : <>
      {run.plans.length > 1 && <label className="field strategy-picker">
        <span>Inspect strategy</span>
        <select value={strategy} onChange={(event) => { setStrategy(event.target.value); setOrderId(null); }}>
          {run.plans.map((entry) => <option key={entry.strategy} value={entry.strategy}>{STRATEGY_NAMES[entry.strategy]}</option>)}
        </select>
      </label>}
      <div className="inspection-grid">
        <section className="panel order-panel" aria-labelledby="assignment-title">
          <div className="order-panel-title"><h2 id="assignment-title">Order assignments</h2>
            <p className="muted">{STRATEGY_NAMES[plan.strategy]} · {plan.assignments.length} requested</p>
          </div>
          <div className="assignment-list">
            {plan.assignments.map((entry) => <button className="assignment-row" type="button"
              aria-pressed={entry.order_id === assignment?.order_id} key={entry.order_id} onClick={() => setOrderId(entry.order_id)}>
              <span><strong>{entry.order_id}</strong><small>{entry.candidate_id ? cartonText(entry.carton_usage) : REASON_NAMES[entry.reason]}</small></span>
              <Badge tone={entry.candidate_id ? (entry.manual_review_required ? 'warn' : 'good') : 'warn'}>
                {entry.candidate_id ? (entry.manual_review_required ? 'Review' : 'Assigned') : 'Unassigned'}
              </Badge>
            </button>)}
          </div>
        </section>
        <div className="inspection-main">
          {candidate && <PackingGuide key={candidate.candidate_id} candidate={candidate} products={run.snapshot.products} />}
          {assignment && <AssignmentDetails run={run} assignment={assignment} candidate={candidate} />}
          {candidate && <a className="button secondary" href={`#custom-carton/${run.run_id}`}>Size a custom carton from this run</a>}
        </div>
      </div>
      <InventoryTable plan={plan} cartons={run.snapshot.cartons} />
    </>}
    <SolverDetails run={run} plan={plan} />
  </>;
}

function MetricsStrip({ plan, objective }) {
  if (!plan.solution_available) return <p className="feedback failure" role="status">The solver returned no feasible incumbent. Review the solver details for this run.</p>;
  const metrics = plan.metrics;
  const totals = metrics.totals;
  const material = materialMetric(totals, objective);
  return <div className="run-metrics" aria-label={`${STRATEGY_NAMES[plan.strategy]} plan metrics`}>
    <Metric label="Orders assigned" value={`${metrics.assigned_orders} / ${metrics.requested_orders}`}
      note={`${metrics.assigned_items} / ${metrics.requested_items} items · ${percent(metrics.coverage_percent)} coverage`} />
    <Metric label="Modeled packaging cost" value={money(totals.packaging_cost_minor)} note="Declared carton and preparation costs" />
    <Metric label="Cartons used" value={formatNumber(totals.cartons)} note={`${totals.new_cartons} new · ${totals.recovered_cartons} recovered`} />
    <Metric label="Space utilization" value={percent(totals.utilization_percent)} note={`${liters(totals.void_volume_mm3)} void`} />
    <Metric label={material.label} value={material.value} note={`${duration(plan.allocation_ms)} allocation`} />
  </div>;
}

function Metric({ label, value, note }) {
  return <div className="panel run-metric"><span>{label}</span><strong>{value}</strong><small>{note}</small></div>;
}

function AssignmentDetails({ run, assignment, candidate }) {
  const entry = run.pool.orders.find(({ order_id }) => order_id === assignment.order_id);
  return <section className="panel planning-panel assignment-details" aria-label={`Decision for ${assignment.order_id}`}>
    <div className="section-heading">
      <h2>{candidate ? 'Packing decision' : `Decision for ${assignment.order_id}`}</h2>
      <Badge tone={candidate ? 'good' : 'warn'}>{REASON_NAMES[assignment.reason] || assignment.reason}</Badge>
    </div>
    {assignment.manual_review_required && <div className="review-callout">
      <strong>Manual review required</strong>
      <ul>{assignment.warnings.map((warning, index) => <li key={index}>{warning.message}</li>)}</ul>
    </div>}
    {assignment.candidate_id && !candidate && <p role="alert" className="feedback failure">The validated layout is unavailable in this saved result.</p>}
    {assignment.blocked_carton_skus.length > 0 && <p className="muted">Stock constraints involved {assignment.blocked_carton_skus.join(', ')}.</p>}
    <ul className="reasons">{assignment.explanations.map((reason, index) => <li key={index}>{reason}</li>)}</ul>
    {entry && <details className="run-note">
      <summary>Candidate search and limits</summary>
      <dl className="fact-grid">
        <Fact label="Retained layouts" value={`${entry.candidates.length} / ${entry.search_limits.max_candidates}`} />
        <Fact label="Placement checks" value={`${formatNumber(entry.search_statistics.placement_checks)} / ${formatNumber(entry.search_limits.max_placement_checks)}`} />
        <Fact label="Carton types considered" value={`${entry.search_statistics.considered_carton_types} / ${entry.search_limits.max_carton_types}`} />
        <Fact label="Cartons per candidate limit" value={entry.search_limits.max_cartons_per_candidate} />
        <Fact label="Search time" value={duration(entry.search_statistics.elapsed_ms)} />
      </dl>
      {entry.truncation_reasons.length > 0 && <p>Search limits applied: {entry.truncation_reasons.map((reason) => reason.replaceAll('_', ' ')).join(', ')}.</p>}
      {entry.diagnostics.length > 0 && <ul className="reasons">{entry.diagnostics.map((item, index) => <li key={index}>{item.message}</li>)}</ul>}
      {entry.diagnostics_omitted > 0 && <p className="muted">{entry.diagnostics_omitted} additional diagnostics were omitted by the backend.</p>}
    </details>}
  </section>;
}

function InventoryTable({ plan, cartons }) {
  if (!plan.inventory_usage.length) return null;
  const bySku = Object.fromEntries(cartons.map((carton) => [carton.sku, carton]));
  return <section className="panel planning-panel run-section">
    <div className="section-heading"><div><h2>Stock allocation</h2><p className="muted">Quantities from the saved snapshot and this strategy’s plan.</p></div></div>
    <div className="table-scroll" tabIndex={0} role="region" aria-label="Planned stock allocation">
      <table className="data-table"><thead><tr><th scope="col">Carton</th><th scope="col">Source</th><th scope="col">Saved stock</th>
        <th scope="col">Allocated</th><th scope="col">Remaining</th></tr></thead>
        <tbody>{plan.inventory_usage.map((entry) => <tr key={entry.sku}>
          <th scope="row">{entry.sku}</th><td>{bySku[entry.sku]?.kind}{entry.individual_asset ? ' · individual asset' : ''}</td>
          <td>{entry.available}</td><td>{entry.allocated}</td><td>{entry.remaining}</td>
        </tr>)}</tbody>
      </table>
    </div>
  </section>;
}

function SolverDetails({ run, plan }) {
  const solver = plan.solver;
  return <section className="panel planning-panel run-section" aria-label="Run and solver details">
    <div className="section-heading"><h2>Run and solver details</h2>
      {solver && <Badge tone={solver.max_fulfillment_proven && solver.objective_proven_at_coverage ? 'good' : 'warn'}>
        {solver.max_fulfillment_proven && solver.objective_proven_at_coverage ? 'Optimal within candidate pool' : 'Partial or unavailable proof'}
      </Badge>}
    </div>
    <dl className="fact-grid">
      <Fact label="Validated candidates" value={run.pool.candidate_count} />
      <Fact label="Candidate generation" value={duration(run.pool.generation_ms)} />
      <Fact label="Strategy allocation" value={duration(plan.allocation_ms)} />
      <Fact label="Total planning time" value={duration(run.total_planning_ms)} />
      <Fact label="Validation / inventory violations" value={`${plan.metrics.independent_validator_violations} / ${plan.metrics.aggregate_inventory_violations}`} />
    </dl>
    {solver ? <>
      <p className="muted">Solver proofs apply to the generated candidate pool and recorded constraints. The packing search uses bounded geometric candidates.</p>
      <dl className="fact-grid">
        <Fact label="Stage A · order coverage" value={`${solver.fulfillment.status} · ${duration(solver.fulfillment.elapsed_ms)}`} />
        <Fact label="Stage B · mode objective" value={`${solver.objective.status} · ${duration(solver.objective.elapsed_ms)}`} />
        <Fact label="Time limit per stage" value={duration(solver.stage_time_limit_ms)} />
        <Fact label="Stage B relative gap" value={solver.objective.relative_gap == null ? 'Unavailable' : percent(solver.objective.relative_gap * 100)} />
      </dl>
    </> : <p className="muted">This sequential strategy selects from the shared candidate pool.</p>}
    <details className="run-note">
      <summary>Objective and advisories</summary>
      <p>{run.objective.formula}</p>
      <p className="muted">Material basis: {run.objective.material_basis === 'new_carton_count_proxy' ? 'New carton count (proxy)' : 'Known new carton material mass'}.</p>
      <ul className="reasons">{run.warnings.map((warning) => <li key={warning}>{warning}</li>)}</ul>
    </details>
  </section>;
}

function Fact({ label, value }) {
  return <div><dt>{label}</dt><dd>{value}</dd></div>;
}
