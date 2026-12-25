import { useEffect, useState } from 'react';
import { api } from '../api.js';
import { runsPath } from '../planning/client.js';
import { formatDate, formatNumber, MODE_NAMES, money, percent, runLink } from '../planning/data.js';
import { Badge, ResourceStatus, SubmissionStatus, useResource, useSubmission } from '../planning/shared.jsx';
import { Field, PageHeading, RupeeInput } from './forms.jsx';
import { UsageCard } from './Usage.jsx';
import { optionalNumber, toPaise } from './values.js';

export function AffordabilityPage({ suggestedModules }) {
  const features = useResource('/customer/features');
  const usage = useResource('/usage');
  const [modules, setModules] = useState(suggestedModules);
  const [result, setResult] = useState(null);
  const [quote, setQuote] = useState(null);
  const [quoteRevision, setQuoteRevision] = useState(0);
  const submission = useSubmission();

  useEffect(() => {
    const controller = new AbortController();
    api('/customer/quote', { method: 'POST', json: { modules }, signal: controller.signal }).then(
      (data) => { if (!controller.signal.aborted) setQuote({ modules, quoteRevision, data }); },
      (error) => { if (!controller.signal.aborted) setQuote({ modules, quoteRevision, error: error.message }); },
    );
    return () => controller.abort();
  }, [modules, quoteRevision]);

  const current = quote?.modules === modules && quote?.quoteRevision === quoteRevision ? quote : null;
  const quoted = current?.data;
  return <>
    <PageHeading title="Pricing & Savings" summary="Estimate service fees and compare them with your packaging costs." />
    <div className="customer-grid affordability-grid">
      <section className="panel planning-panel customer-panel">
        <div className="section-heading"><h2>Proposed modules</h2><Badge>Illustrative INR pricing</Badge></div>
        <ResourceStatus state={features} label="Loading available features…" />
        {features.data && <>
          <p className="muted">Core catalogue, fit, handling checks, and packing instructions are included in Starter.</p>
          <fieldset className="customer-options module-list" aria-label="Optional modules" disabled={Boolean(submission.pending)}>
            {features.data.filter((entry) => entry.availability === 'proposed-module').map((entry) =>
              <label className={`mode-choice ${modules.includes(entry.id) ? 'is-selected' : ''}`} key={entry.id}>
                <input type="checkbox" aria-label={entry.name} checked={modules.includes(entry.id)} onChange={(event) => {
                  setModules((previous) => event.target.checked ? [...previous, entry.id] : previous.filter((id) => id !== entry.id));
                  setResult(null);
                }} />
                <span><strong>{entry.name} · {money(entry.monthly_fee_minor)}/month</strong><small>{entry.description}</small></span>
              </label>)}
          </fieldset>
          <details className="run-note">
            <summary>Implemented and planned features</summary>
            <ul className="reasons">
              {features.data.filter((entry) => entry.availability !== 'proposed-module').map((entry) =>
                <li key={entry.id}><strong>{entry.name}</strong> · {entry.availability === 'planned' ? 'Planned' : 'Included'} · {entry.description}</li>)}
            </ul>
          </details>
        </>}
      </section>
      <div className="customer-aside">
        <section className="panel planning-panel customer-panel">
          <h2>Monthly service estimate</h2>
          <ResourceStatus state={{ ...current, loading: !current, retry: () => setQuoteRevision((value) => value + 1) }}
            label="Updating service estimate…" />
          {quoted && <>
            <p className="quote-amount" aria-live="polite">{money(quoted.monthly_service_fee_minor)}<small> / month</small></p>
            <p>{quoted.proposed_monthly_orders} proposed monthly orders · Starter {money(quoted.starter_monthly_fee_minor)} for {quoted.starter_monthly_orders} orders.</p>
          </>}
          <p className="muted">Selections change the estimate only. The local Starter allowance still applies.</p>
        </section>
        <UsageCard state={usage} />
      </div>
    </div>
    <p className="customer-disclosure">Local processing avoids required per-request charges from third-party APIs. A commercial deployment would still need infrastructure, maintenance, and support.</p>
    <SavingsForm modules={modules} result={result} setResult={setResult} submission={submission} />
  </>;
}

function SavingsForm({ modules, result, setResult, submission }) {
  const [source, setSource] = useState('manual');
  const [entryError, setEntryError] = useState('');
  const runs = useResource(source === 'benchmark' ? runsPath(100) : null);
  const benchmarks = (runs.data || []).filter((run) => run.kind === 'benchmark' && run.solution_available);

  function calculate(event) {
    event.preventDefault();
    setEntryError('');
    setResult(null);
    const values = new FormData(event.currentTarget);
    try {
      const costs = source === 'manual' ? {
        source, baseline_per_order_minor: toPaise(values.get('baseline')), optimized_per_order_minor: toPaise(values.get('optimized')),
      } : { source, run_id: values.get('benchmark_id'), baseline: values.get('strategy') };
      const body = {
        costs, modules, monthly_shipments: optionalNumber(values.get('shipments')),
        monthly_operating_expenses_minor: toPaise(values.get('expenses')) ?? 0,
      };
      submission.submit('Calculating savings…', (signal) => api('/customer/savings', {
        method: 'POST', json: body, signal,
      }), setResult);
    } catch (error) {
      setEntryError(error.message);
    }
  }

  return <section className="panel planning-panel customer-panel customer-result" aria-labelledby="savings-title">
    <h2 id="savings-title">Savings calculator</h2>
    <p className="muted">Compare packaging costs for the same monthly shipments. Results are modeled estimates.</p>
    <form onSubmit={calculate} onChange={() => setResult(null)}>
      <fieldset disabled={Boolean(submission.pending)}>
        <div className="customer-options" role="group" aria-label="Packaging cost source">
          <label className="check"><input type="radio" name="cost_source" checked={source === 'manual'}
            onChange={() => setSource('manual')} />Enter costs manually</label>
          <label className="check"><input type="radio" name="cost_source" checked={source === 'benchmark'}
            onChange={() => setSource('benchmark')} />Use a saved benchmark</label>
        </div>
        {source === 'benchmark' && <ResourceStatus state={runs} label="Loading saved benchmarks…" />}
        {source === 'benchmark' && runs.data && !benchmarks.length &&
          <p className="feedback">Run a benchmark with at least one assigned order. <a href="#optimization">Open Optimization</a></p>}
        <div className="customer-fields">
          {source === 'manual' ? <>
            <RupeeInput label="Current packaging cost per order (INR)" name="baseline" required />
            <RupeeInput label="Optimized packaging cost per order (INR)" name="optimized" required />
          </> : <>
            <Field label="Saved benchmark">
              <select required name="benchmark_id" defaultValue="">
                <option value="">Choose a benchmark</option>
                {benchmarks.map((run) => <option value={run.run_id} key={run.run_id}>
                  {MODE_NAMES[run.mode]} · {formatDate(run.created_at)} · {run.run_id.slice(0, 8)}
                </option>)}
              </select>
            </Field>
            <Field label="Benchmark baseline"><select name="strategy" defaultValue="conventional">
              <option value="conventional">Conventional vs. global</option><option value="independent">Independent vs. global</option>
            </select></Field>
          </>}
          <Field label="Comparable monthly shipments"><input type="number" name="shipments" min="1" max="2147483647" required /></Field>
          <RupeeInput label="Additional monthly operating expenses (INR)" name="expenses" />
        </div>
        <div className="actions"><button className="button" type="submit" disabled={source === 'benchmark' && !benchmarks.length}>Calculate savings</button></div>
      </fieldset>
    </form>
    {entryError && <p role="alert" className="feedback failure">{entryError}</p>}
    <SubmissionStatus state={submission} />
    {result && <SavingsResult result={result} />}
  </section>;
}

function SavingsResult({ result }) {
  return <section className="customer-result" aria-label="Estimated savings">
    <h3>Estimated savings</h3>
    <dl className="customer-fields savings-metrics">
      <div><dt>Gross monthly savings</dt><dd>{money(result.gross_monthly_minor)}</dd></div>
      <div><dt>Net monthly savings</dt><dd>{money(result.net_monthly_minor)}</dd></div>
      <div><dt>Annualized net savings</dt><dd>{money(result.annualized_net_minor)}</dd></div>
      <div><dt>Break-even shipment volume</dt><dd>{result.break_even_shipments == null ? 'Unavailable' : `${formatNumber(result.break_even_shipments)} / month`}</dd></div>
      <div><dt>Packaging cost reduction</dt><dd>{percent(result.packaging_reduction_percent)}</dd></div>
    </dl>
    <p className="muted">{money(result.baseline_per_order_minor)} current and {money(result.optimized_per_order_minor)} optimized per order.
      Net savings deduct {money(result.quote.monthly_service_fee_minor)} service fees and {money(result.monthly_operating_expenses_minor)} monthly operating expenses.</p>
    {result.benchmark_run_id && <p className="muted">
      Per-order costs use {result.matched_orders.length} orders assigned by both strategies. <a className="text-button" href={runLink(result.benchmark_run_id)}>Open saved benchmark</a>
    </p>}
  </section>;
}
