import { useState } from 'react';
import { api } from '../api.js';
import { Field, PageHeading } from '../customer/forms.jsx';
import { runPath, runsPath } from '../planning/client.js';
import { dimensions, findSavedCandidate, formatDate, liters, percent, runLink, STRATEGY_NAMES } from '../planning/data.js';
import { ResourceStatus, SubmissionStatus, useResource, useSubmission } from '../planning/shared.jsx';

export function CustomCartonPage({ initialRun }) {
  const [runId, setRunId] = useState(initialRun || '');
  const runs = useResource(runsPath(100));
  const saved = useResource(runId ? runPath(runId) : null);
  return <>
    <PageHeading title="Custom Carton" summary="Size a carton around the padded geometry of a saved packing layout.">
      {saved.data && <a className="button secondary" href={runLink(runId)}>Open packing run</a>}
    </PageHeading>
    <section className="panel planning-panel customer-panel">
      <ResourceStatus state={runs} label="Loading saved runs…" />
      <Field label="Packing run">
        <select value={runId} onChange={(event) => setRunId(event.target.value)}>
          <option value="">Choose a saved run</option>
          {runId && !runs.data?.some((entry) => entry.run_id === runId) &&
            <option value={runId}>{runId.slice(0, 8)}</option>}
          {runs.data?.map((entry) => <option key={entry.run_id} value={entry.run_id}>
            {entry.kind} · {formatDate(entry.created_at)} · {entry.run_id.slice(0, 8)}
          </option>)}
        </select>
      </Field>
      {!runId && <p className="muted">Select a run with an assigned order, or <a className="text-button" href="#optimization">plan a batch</a>.</p>}
      <ResourceStatus state={saved} label="Loading the saved run…" />
      {saved.data && <DesignForm key={runId} run={saved.data} />}
    </section>
  </>;
}

function DesignForm({ run }) {
  const plans = run.plans.filter((plan) => plan.solution_available && plan.assignments.some((entry) => entry.candidate_id));
  const [strategy, setStrategy] = useState(plans.some((plan) => plan.strategy === 'global') ? 'global' : plans[0]?.strategy);
  const [order, setOrder] = useState('');
  const [index, setIndex] = useState(0);
  const [design, setDesign] = useState(null);
  const submission = useSubmission();
  const plan = plans.find((entry) => entry.strategy === strategy);
  if (!plan) return <p className="feedback">This run has no assigned layout to size.</p>;
  const assigned = plan.assignments.filter((entry) => entry.candidate_id);
  const assignment = assigned.find((entry) => entry.order_id === order) || assigned[0];
  const candidate = findSavedCandidate(run, assignment);
  const available = candidate?.layout.cartons || [];
  function generate(event) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const json = {
      run_id: run.run_id, strategy, order_id: assignment.order_id, carton_index: index,
      board_mm: Number(data.get('board')),
      extra_mm: ['length', 'width', 'height'].map((axis) => Number(data.get(axis))),
    };
    setDesign(null);
    submission.submit('Checking the carton fit…', (signal) =>
      api('/packing/carton-design', { method: 'POST', json, signal }), setDesign);
  }

  return <>
    <form className="customer-form" onSubmit={generate} onChange={() => setDesign(null)}>
      <fieldset className="customer-form" disabled={Boolean(submission.pending)}>
        <div className="customer-fields">
          <Field label="Packing strategy">
            <select value={strategy} onChange={(event) => { setStrategy(event.target.value); setOrder(''); setIndex(0); }}>
              {plans.map((entry) => <option key={entry.strategy} value={entry.strategy}>{STRATEGY_NAMES[entry.strategy]}</option>)}
            </select>
          </Field>
          <Field label="Assigned order">
            <select value={assignment.order_id} onChange={(event) => { setOrder(event.target.value); setIndex(0); }}>
              {assigned.map((entry) => <option key={entry.order_id} value={entry.order_id}>{entry.order_id}</option>)}
            </select>
          </Field>
          <Field label="Source carton">
            <select value={index} onChange={(event) => setIndex(Number(event.target.value))}>
              {available.map((box, position) => <option key={box.instance_id} value={position}>{position + 1} · {box.carton.sku}</option>)}
            </select>
          </Field>
          <Field label="Board thickness (mm)"><input name="board" type="number" min="1" max="25" required defaultValue="3" /></Field>
          {[
            ['length', 'Extra length at far wall (mm)'],
            ['width', 'Extra width at far wall (mm)'],
            ['height', 'Extra space above items (mm)'],
          ].map(([name, label]) => <Field key={name} label={label}>
            <input name={name} type="number" min="0" max="1000" required defaultValue="0" />
          </Field>)}
        </div>
        <p className="muted">Saved product clearance is already included. Additional space leaves the item coordinates and floor support in place.</p>
        {!available.length && <p className="feedback">The selected layout is unavailable.</p>}
        <button className="button" disabled={!available.length} type="submit">Generate conceptual dieline</button>
      </fieldset>
    </form>
    <SubmissionStatus state={submission} />
    {design && <DesignResult design={design} />}
  </>;
}

function DesignResult({ design }) {
  const svg = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(design.svg)}`;
  return <section className="customer-result customer-panel" aria-labelledby="design-result">
    <div className="section-heading"><div>
      <h2 id="design-result">Suggested carton</h2>
      <p className="muted">Arrangement from {design.source_carton_sku} with independently checked fit.</p>
    </div><a className="button" download="cartonloop-concept.svg" href={svg}>Download SVG</a></div>
    <dl className="fact-grid">
      <div><dt>Internal dimensions</dt><dd>{dimensions(design.internal_mm)}</dd></div>
      <div><dt>Internal volume</dt><dd>{liters(design.internal_volume_mm3)}</dd></div>
      <div><dt>Product utilization</dt><dd>{percent(design.utilization_percent)}</dd></div>
      <div><dt>Board thickness</dt><dd>{design.board_mm} mm</dd></div>
    </dl>
    <figure className="dieline-preview">
      <img src={svg} alt="Dimensioned carton net with solid cut lines and dashed fold lines" />
      <figcaption className="muted">Conceptual box net. Confirm board, tolerances, and structural suitability separately before manufacture.</figcaption>
    </figure>
    {design.warnings.map((warning) => <p className="feedback" key={warning.message}>{warning.message}</p>)}
    <div className="table-scroll" tabIndex={0} role="region" aria-label="Carton design placement coordinates">
      <table className="data-table">
        <thead><tr><th scope="col">Item</th><th scope="col">Product origin (mm)</th><th scope="col">Oriented size</th><th scope="col">Rotation</th><th scope="col">Clearance per face</th></tr></thead>
        <tbody>{design.placements.map((placement) => <tr key={placement.item_id}>
          <th scope="row">{placement.item_id}</th><td>({placement.product_origin_mm.join(', ')})</td>
          <td>{dimensions(placement.oriented_dimensions_mm)}</td><td>{placement.rotation}</td><td>{placement.clearance_mm} mm</td>
        </tr>)}</tbody>
      </table>
    </div>
  </section>;
}
