import { useState } from 'react';
import { runsPath } from './client.js';
import { formatDate, MODE_NAMES, RUN_NAMES, runLink } from './data.js';
import { Badge, ResourceStatus, useResource } from './shared.jsx';

const PAGE_SIZE = 12;

export function RunTable({ runs }) {
  return (
    <div className="panel table-scroll" role="region" tabIndex={0} aria-label="Saved planning runs">
      <table className="data-table history-table">
        <thead><tr><th scope="col">Run</th><th scope="col">Created</th><th scope="col">Mode</th>
          <th scope="col">Orders assigned</th><th scope="col">Parent</th></tr></thead>
        <tbody>
          {runs.map((run) => <tr key={run.run_id}>
            <th scope="row"><a className="text-button" href={runLink(run.run_id)} aria-label={`Open ${RUN_NAMES[run.kind]} ${run.run_id.slice(0, 8)}`}>
              {RUN_NAMES[run.kind]} <span className="run-code">{run.run_id.slice(0, 8)}</span>
            </a></th>
            <td><time dateTime={run.created_at}>{formatDate(run.created_at)}</time></td>
            <td>{MODE_NAMES[run.mode]}</td>
            <td>{run.solution_available ? <Badge tone={run.global_assigned_orders === run.requested_orders ? 'good' : 'warn'}>
              {run.global_assigned_orders} / {run.requested_orders}
            </Badge> : 'No incumbent'}</td>
            <td>{run.parent_run_id
              ? <a href={runLink(run.parent_run_id)} className="text-button" aria-label={`Open parent run ${run.parent_run_id.slice(0, 8)}`}>{run.parent_run_id.slice(0, 8)}</a>
              : '—'}</td>
          </tr>)}
        </tbody>
      </table>
    </div>
  );
}

export function HistoryPage() {
  const [offset, setOffset] = useState(0);
  const state = useResource(runsPath(PAGE_SIZE + 1, offset));
  return <>
    <header className="heading planning-heading">
      <div><h1>Planning history</h1><p className="muted">Reopen saved results, placement geometry, and stock snapshots.</p></div>
      <a href="#optimization" className="button">New optimization</a>
    </header>
    <ResourceStatus state={state} label="Loading planning history…" />
    {state.data?.length > 0 && <RunTable runs={state.data.slice(0, PAGE_SIZE)} />}
    {state.data?.length === 0 && <p className="panel empty">No saved runs on this page.</p>}
    {(offset > 0 || state.data?.length > PAGE_SIZE) && <nav className="inline-actions history-pagination" aria-label="History pagination">
      <button className="button secondary" type="button" disabled={!offset} onClick={() => setOffset(offset - PAGE_SIZE)}>Previous page</button>
      <span className="muted">Page {offset / PAGE_SIZE + 1}</span>
      <button className="button secondary" type="button" disabled={!state.data || state.data.length <= PAGE_SIZE}
        onClick={() => setOffset(offset + PAGE_SIZE)}>Next page</button>
    </nav>}
  </>;
}
