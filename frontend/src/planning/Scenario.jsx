import { useState } from 'react';
import { runPath, runsPath, submitScenario } from './client.js';
import { formatDate, formatNumber, MODE_NAMES, RUN_NAMES, runLink } from './data.js';
import { Badge, ResourceStatus, SubmissionStatus, useResource, useSubmission } from './shared.jsx';

export function ScenarioPage({ initialId, onCreated }) {
  const recent = useResource(runsPath(100));
  const [parentId, setParentId] = useState(initialId || '');
  const parent = useResource(parentId ? runPath(parentId) : null);
  return <>
    <header className="heading planning-heading">
      <div><h1>Stock scenarios</h1><p className="muted">Preview reduced carton availability using a saved inventory snapshot.</p></div>
      <a href="#history" className="button secondary">Browse history</a>
    </header>
    <section className="panel planning-panel scenario-parent" aria-labelledby="parent-title">
      <h2 id="parent-title">Parent run</h2>
      <ResourceStatus state={recent} label="Loading saved parent runs…" />
      {recent.data?.length === 0 && !parentId && <p className="muted">Create an optimization or benchmark run first.</p>}
      {(recent.data?.length > 0 || parentId) && <label className="field">
        <span>Saved parent run</span>
        <select value={parentId} onChange={(event) => setParentId(event.target.value)}>
          <option value="">Choose a saved run</option>
          {parentId && !recent.data?.some((run) => run.run_id === parentId) && <option value={parentId}>Selected run · {parentId.slice(0, 8)}</option>}
          {recent.data?.map((run) => <option value={run.run_id} key={run.run_id}>
            {RUN_NAMES[run.kind]} · {MODE_NAMES[run.mode]} · {formatDate(run.created_at)} · {run.run_id.slice(0, 8)}
          </option>)}
        </select>
      </label>}
      {parent.data && <p className="muted"><a className="text-button" href={runLink(parentId)}>Open parent result</a> · {parent.data.snapshot.orders.length} saved orders</p>}
    </section>
    <ResourceStatus state={parent} label="Loading the parent stock snapshot…" />
    {parent.data && <OverrideForm key={parentId} parent={parent.data} onCreated={onCreated} />}
  </>;
}

function OverrideForm({ parent, onCreated }) {
  const [draft, setDraft] = useState({});
  const [mode, setMode] = useState('');
  const desired = useSubmission();
  const cartons = parent.snapshot.cartons.filter((carton) => carton.stock > 0);
  const overrides = cartons.flatMap((carton) => {
    const value = draft[carton.sku];
    if (value == null || value === '' || Number(value) === carton.stock) return [];
    return [{ sku: carton.sku, stock: Number(value) }];
  });
  if (!cartons.length) return <p className="panel empty">This snapshot has no positive stock quantities to reduce.</p>;
  return <form className="panel planning-panel scenario-form" onSubmit={(event) => {
    event.preventDefault();
    if (!overrides.length) return;
    desired.submit('Replanning against the shortage snapshot…',
      (signal) => submitScenario(parent.run_id, overrides, mode, signal), onCreated);
  }}>
    <div className="section-heading"><div><h2>Reduce stock</h2><p className="muted">Blank values keep the saved quantity. Enter zero to make an asset unavailable.</p></div>
      <Badge>Advisory preview</Badge></div>
    <fieldset disabled={Boolean(desired.pending)}>
      <div className="scenario-stock">
        {cartons.map((carton) => <label className="scenario-stock-row field" key={carton.sku}>
          <span><strong>{carton.name}</strong><small>{carton.sku} · {carton.kind} · {formatNumber(carton.stock)} saved
            {carton.individual_asset ? ' · individual asset' : ''}</small></span>
          <input type="number" min="0" max={carton.stock} step="1" placeholder="Keep stock"
            aria-label={`Scenario stock for ${carton.sku}`} value={draft[carton.sku] ?? ''}
            onChange={(event) => setDraft({ ...draft, [carton.sku]: event.target.value })} />
        </label>)}
      </div>
      <div className="inline-actions scenario-submit">
        <label className="field"><span>Preview mode</span>
          <select value={mode} onChange={(event) => setMode(event.target.value)}>
            <option value="">Same as parent ({MODE_NAMES[parent.objective.mode]})</option>
            {Object.entries(MODE_NAMES).map(([value, name]) => <option key={value} value={value}>{name}</option>)}
          </select>
        </label>
        <button className="button" type="submit" disabled={!overrides.length}>Preview shortage</button>
      </div>
    </fieldset>
    <SubmissionStatus state={desired} />
  </form>;
}
