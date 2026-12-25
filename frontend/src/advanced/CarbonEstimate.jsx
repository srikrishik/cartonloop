import { useState } from 'react';
import { api } from '../api.js';
import { Field } from '../customer/forms.jsx';
import { formatNumber } from '../planning/data.js';
import { ResourceStatus, SubmissionStatus, useResource, useSubmission } from '../planning/shared.jsx';

const precision = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 9 });
const formatted = (value, units) => value == null ? 'Unavailable' : `${precision.format(value)} ${units}`;
const groupLabel = ({ material, kind }) => `${kind === 'new' ? 'New' : 'Recovered'} · ${material}`;

export function CarbonEstimate({ runId }) {
  const [open, setOpen] = useState(false);
  return <details className="panel planning-panel run-section carbon-estimate" onToggle={(event) => setOpen(event.currentTarget.open)}>
    <summary>Packaging carbon estimate</summary>
    {open && <CarbonCalculator runId={runId} />}
  </details>;
}

function CarbonCalculator({ runId }) {
  const path = `/planning/runs/${runId}/carbon`;
  const inputs = useResource(path);
  const [reference, setReference] = useState(false);
  const [result, setResult] = useState(null);
  const submission = useSubmission();
  const source = inputs.data;
  const data = result || source;

  function calculate(event) {
    event.preventDefault();
    const values = new FormData(event.currentTarget);
    const factors = source.rows.flatMap(({ material, kind }, index) => {
      const factor = values.get(`factor-${index}`);
      if (!factor) return [];
      return [{
        material, kind, kg_co2e_per_kg: factor, source: values.get(`source-${index}`),
        year: Number(values.get(`year-${index}`)), geography: values.get(`geography-${index}`),
      }];
    });
    const boundary = values.get('boundary')?.trim() || null;
    submission.submit('Estimating packaging emissions…', (signal) =>
      api(path, { method: 'POST', json: { use_european_reference: reference, factors, boundary }, signal }), setResult);
  }

  return <div className="customer-panel">
    <p className="muted">Compare conventional and global packing on orders they both assigned. Estimates use recorded packaging material mass.</p>
    <ResourceStatus state={inputs} label="Reading the saved packaging data…" />
    {data && <>
      <p>{data.matched_order_ids.length} matched orders · {data.matched_items} items · {data.conventional_assigned_orders} conventional and {data.optimized_assigned_orders} global orders assigned</p>
      {!data.rows.length ? <p className="feedback">Estimate unavailable. The benchmark has no matched assigned orders.</p> : <>
        <form className="customer-form" onSubmit={calculate} onChange={() => setResult(null)}>
          <fieldset className="customer-form" disabled={Boolean(submission.pending)}>
            <label className="check"><input type="checkbox" checked={reference} onChange={(event) => setReference(event.target.checked)} />
              Use the European reference for new corrugated cartons</label>
            <p className="muted">{source.european_reference.kg_co2e_per_kg} kg CO₂e/kg · {source.european_reference.geography} · {source.european_reference.year}.
              Apply only when this industry-average basis suits the comparison. Recovered cartons require a separate factor.
              {' '}<a className="text-button" href={source.european_reference.source_url}>FEFCO factor and method</a>
            </p>
            {!reference && <>
              <Field label="Common system boundary"><input name="boundary" maxLength="160" placeholder="Stages and allocation shared by all factors" /></Field>
              {source.rows.map((row, index) => <fieldset key={groupLabel(row)} className="customer-fields factor-fields">
                <legend>{groupLabel(row)}</legend>
                <Field label={`Factor for ${groupLabel(row)} (kg CO₂e/kg)`}>
                  <input name={`factor-${index}`} type="number" min="0.000001" max="10000" step="0.000001" />
                </Field>
                <Field label="Factor source"><input name={`source-${index}`} maxLength="160" /></Field>
                <Field label="Data year"><input type="number" name={`year-${index}`} min="1900" max="2100" /></Field>
                <Field label="Geographic applicability"><input name={`geography-${index}`} maxLength="160" /></Field>
              </fieldset>)}
            </>}
            <button className="button" type="submit">Estimate packaging carbon</button>
          </fieldset>
        </form>
        <SubmissionStatus state={submission} />
        <CarbonResults estimate={data} />
      </>}
    </>}
  </div>;
}

function CarbonResults({ estimate }) {
  return <section className="customer-panel" aria-label="Carbon estimate results">
    <dl className="fact-grid">
      <div><dt>Conventional estimate</dt><dd>{formatted(estimate.conventional_kg_co2e, 'kg CO₂e')}</dd></div>
      <div><dt>Global estimate</dt><dd>{formatted(estimate.optimized_kg_co2e, 'kg CO₂e')}</dd></div>
      <div><dt>Estimated reduction</dt><dd>{formatted(estimate.reduction_kg_co2e, 'kg CO₂e')}</dd></div>
      <div><dt>Percentage reduction</dt><dd>{formatted(estimate.reduction_percent, '%')}</dd></div>
    </dl>
    <p className="muted">Missing mass or a missing factor for any used carton makes that strategy total unavailable. Negative reduction means higher modeled emissions.</p>
    {estimate.boundary && <p className="muted">System boundary · {estimate.boundary}</p>}
    <div className="carbon-materials">
      {estimate.rows.map((row) => <article className="carbon-material customer-panel" key={groupLabel(row)} aria-label={groupLabel(row)}>
        <h3>{groupLabel(row)}</h3>
        <dl className="customer-fields">
          <div><dt>Conventional</dt><dd>{formatNumber(row.conventional_count)} cartons · {formatted(row.conventional_mass_g, 'g')}<br />{formatted(row.conventional_kg_co2e, 'kg CO₂e')}</dd></div>
          <div><dt>Global</dt><dd>{formatNumber(row.optimized_count)} cartons · {formatted(row.optimized_mass_g, 'g')}<br />{formatted(row.optimized_kg_co2e, 'kg CO₂e')}</dd></div>
        </dl>
        <p className="muted">{row.factor ? <>
            {formatted(row.factor.kg_co2e_per_kg, 'kg CO₂e/kg')}<br />
            {row.factor.source} · {row.factor.year} · {row.factor.geography}
        </> : 'No applicable factor'}</p>
      </article>)}
    </div>
  </section>;
}
