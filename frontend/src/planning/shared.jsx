import { useEffect, useRef, useState } from 'react';
import { api } from '../api.js';

export function useResource(path) {
  const [revision, setRevision] = useState(0);
  const [result, setResult] = useState(null);
  useEffect(() => {
    if (!path) return;
    const controller = new AbortController();
    api(path, { signal: controller.signal }).then(
      (data) => { if (!controller.signal.aborted) setResult({ path, revision, data }); },
      (error) => { if (!controller.signal.aborted) setResult({ path, revision, error: error.message }); },
    );
    return () => controller.abort();
  }, [path, revision]);
  const current = result && result.path === path && result.revision === revision ? result : null;
  return { ...current, loading: Boolean(path && !current), retry: () => setRevision((value) => value + 1) };
}

export function useSubmission() {
  const [pending, setPending] = useState(null);
  const [error, setError] = useState('');
  const inFlight = useRef(null);
  useEffect(() => () => inFlight.current?.abort(), []);

  async function submit(label, request, onSuccess) {
    if (inFlight.current) return;
    const controller = new AbortController();
    inFlight.current = controller;
    setError('');
    setPending(label);
    try {
      const data = await request(controller.signal);
      if (!controller.signal.aborted) onSuccess(data);
    } catch (failure) {
      if (!controller.signal.aborted) setError(failure.message);
    } finally {
      inFlight.current = null;
      if (!controller.signal.aborted) setPending(null);
    }
  }
  return { pending, error, submit };
}

export function ResourceStatus({ state, label = 'Loading…' }) {
  if (state.loading) return <p className="feedback" role="status">{label}</p>;
  if (!state.error) return null;
  return <div className="feedback failure" role="alert">
    <p>{state.error}</p><button type="button" className="button secondary" onClick={state.retry}>Retry</button>
  </div>;
}

export function SubmissionStatus({ state }) {
  if (state.error) return <p className="feedback failure" role="alert">{state.error}</p>;
  if (state.pending) return <p className="feedback" role="status">{state.pending}</p>;
  return null;
}

export function Badge({ children, tone = 'neutral' }) {
  return <span className={`badge badge-${tone}`}>{children}</span>;
}
