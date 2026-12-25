import { useRef, useState } from 'react';
import { UsageCard } from '../customer/Usage.jsx';
import { ordersPath, runPath, submitBatch } from './client.js';
import { MAX_BATCH, MAX_ITEMS, MODE_NAMES, quantity } from './data.js';
import { ResourceStatus, SubmissionStatus, useResource, useSubmission } from './shared.jsx';
import { RunDetails } from './RunDetails.jsx';

const modeDescriptions = {
  'cost-first': 'Prioritize declared carton and preparation costs.',
  'eco-first': 'Prioritize new material mass or the new-carton proxy.',
  balanced: 'Weigh cost, material use, and empty space together.',
};

export function OptimizationPage({ runId, recentRun, onCreated }) {
  const cached = runId && recentRun?.run_id === runId ? recentRun : null;
  const saved = useResource(runId && !cached ? runPath(runId) : null);
  if (!runId) return <OptimizeForm onCreated={onCreated} />;
  const run = cached || saved.data;
  if (run) return <RunDetails key={runId} run={run} justCreated={Boolean(cached)} />;
  return <>
    <header className="heading"><div><h1>Planning run</h1></div><a className="button secondary" href="#history">History</a></header>
    <ResourceStatus state={saved} label="Loading saved planning run…" />
  </>;
}

function OptimizeForm({ onCreated }) {
  const orders = useResource(ordersPath);
  const usage = useResource('/usage');
  const submission = useSubmission();
  const retry = useRef(null);
  const [mode, setMode] = useState('balanced');
  const [stageLimit, setStageLimit] = useState('2000');
  const [selected, setSelected] = useState([]);
  const eligible = (orders.data || []).filter((order) => quantity(order) >= 1 && quantity(order) <= MAX_ITEMS);
  const ids = eligible.filter((order) => selected.includes(order.order_id)).map((order) => order.order_id);
  const selectedItems = eligible.filter(({ order_id }) => ids.includes(order_id)).reduce((sum, order) => sum + quantity(order), 0);
  const timeLimit = Number(stageLimit);
  const withinAllowance = !usage.data || ids.length <= usage.data.remaining;
  const ready = Boolean(ids.length && withinAllowance && Number.isInteger(timeLimit) && timeLimit >= 1 && timeLimit <= 5000);

  function selectOrder(id, checked) {
    setSelected((current) => checked ? [...current, id] : current.filter((entry) => entry !== id));
  }

  function run(action) {
    if (!ready || ids.length > MAX_BATCH) return;
    const signature = JSON.stringify([action, ids, mode, timeLimit]);
    if (retry.current?.signature !== signature) retry.current = { signature, key: globalThis.crypto?.randomUUID?.() };
    submission.submit(
      action === 'benchmark' ? 'Benchmarking the selected orders…' : 'Generating layouts and allocating stock…',
      (signal) => submitBatch(action, ids, mode, timeLimit, signal, retry.current.key),
      onCreated,
    );
  }

  return <>
    <header className="heading planning-heading">
      <div><h1>Optimization</h1><p className="muted">Plan a batch from existing orders and available carton stock.</p></div>
      <a className="button secondary" href="#history">Saved runs</a>
    </header>
    <UsageCard state={usage} />
    <div className="planning-grid">
      <section className="panel planning-panel" aria-labelledby="order-picker">
        <div className="section-heading">
          <div><h2 id="order-picker">Select orders</h2><p className="muted">Up to {MAX_BATCH} orders with {MAX_ITEMS} items each.</p></div>
          {eligible.length > 0 && <div className="inline-actions">
            <button type="button" className="text-button" disabled={Boolean(submission.pending)}
              onClick={() => setSelected(eligible.slice(0, MAX_BATCH).map(({ order_id }) => order_id))}>
              {eligible.length > MAX_BATCH ? `Select first ${MAX_BATCH} eligible` : 'Select all eligible'}
            </button>
            {ids.length > 0 && <button className="text-button" type="button" disabled={Boolean(submission.pending)}
              onClick={() => setSelected([])}>Clear selection</button>}
          </div>}
        </div>
        <ResourceStatus state={orders} label="Loading existing orders…" />
        {orders.data?.length === 0 && <div className="empty-state">
          <strong>No orders to optimize</strong><p>Add or import an order to start a batch.</p><a className="text-button" href="#orders">Manage orders</a>
        </div>}
        {orders.data?.length > 0 && <div className="order-picker-list">
          {orders.data.map((order) => {
            const count = quantity(order);
            const permitted = count >= 1 && count <= MAX_ITEMS;
            const checked = ids.includes(order.order_id);
            return <label className={`order-pick ${checked ? 'is-selected' : ''}`} key={order.order_id}>
              <input type="checkbox" checked={checked} aria-label={order.order_id}
                disabled={!permitted || Boolean(submission.pending) || (!checked && ids.length >= MAX_BATCH)}
                onChange={(event) => selectOrder(order.order_id, event.target.checked)} />
              <span><strong>{order.order_id}</strong>
                <small>{order.lines.map((line) => `${line.product_sku} × ${line.quantity}`).join(' · ')}</small></span>
              <span className="item-count">{count} {count === 1 ? 'item' : 'items'}{!permitted && ' · outside planning limits'}</span>
            </label>;
          })}
        </div>}
      </section>
      <section className="panel planning-panel planning-options" aria-labelledby="objective-heading">
        <h2 id="objective-heading">Planning objective</h2>
        <fieldset className="mode-options" aria-label="Planning objective" disabled={Boolean(submission.pending)}>
          {Object.entries(MODE_NAMES).map(([value, name]) => <label className={`mode-choice ${mode === value ? 'is-selected' : ''}`} key={value}>
            <input type="radio" name="mode" value={value} checked={mode === value} onChange={() => setMode(value)} />
            <span><strong>{name}</strong><small>{modeDescriptions[value]}</small></span>
          </label>)}
        </fieldset>
        <label className="field stage-limit"><span>Solver time per stage (ms)</span>
          <input type="number" min="1" max="5000" step="1" value={stageLimit} disabled={Boolean(submission.pending)}
            onChange={(event) => setStageLimit(event.target.value)} />
        </label>
        {!Number.isInteger(timeLimit) || timeLimit < 1 || timeLimit > 5000
          ? <p className="muted">Enter a whole number from 1 to 5,000 ms.</p> : null}
        <div className="batch-footer">
          <p><strong>{ids.length} selected</strong><span className="muted"> · {selectedItems} physical items</span></p>
          {!withinAllowance && <p className="feedback failure" role="status">
            {usage.data.remaining ? `Select ${usage.data.remaining} or fewer orders for the remaining allowance.` : 'Starter allowance is exhausted for this month.'}
          </p>}
          <p className="muted">Plans use a stock snapshot and save advisory results.</p>
          <div className="inline-actions">
            <button type="button" className="button" disabled={!ready || Boolean(submission.pending)} onClick={() => run('optimize')}>Run optimization</button>
            <button type="button" className="button secondary" disabled={!ready || Boolean(submission.pending)} onClick={() => run('benchmark')}>Run benchmark</button>
          </div>
          <SubmissionStatus state={submission} />
        </div>
      </section>
    </div>
  </>;
}
