import { ResourceStatus } from '../planning/shared.jsx';
import { usageReset } from './values.js';

export function UsageCard({ state }) {
  return <section className="panel usage-card" aria-label="Starter allowance">
    <div className="section-heading">
      <div><h2>Starter allowance</h2>
        {state.data && <p><strong>{state.data.remaining} of {state.data.limit}</strong> optimized orders remaining.</p>}
      </div>
      {state.data && <button type="button" className="text-button" onClick={state.retry}>Refresh allowance</button>}
    </div>
    <ResourceStatus state={state} label="Loading usage…" />
    {state.data && <>
      <progress aria-label="Optimized orders used" max={state.data.limit} value={state.data.used} />
      <p className="muted">Resets {usageReset(state.data.resets_at_utc)} UTC. A benchmark counts its global assignments once. Shortage previews and history are free.</p>
    </>}
  </section>;
}
