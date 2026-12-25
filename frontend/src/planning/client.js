import { api } from '../api.js';

export const ordersPath = '/orders';
export const runsPath = (limit = 20, offset = 0) => `/planning/runs?limit=${limit}&offset=${offset}`;
export const runPath = (id) => `/planning/runs/${encodeURIComponent(id)}`;

export function submitBatch(action, orderIds, mode, stageTimeLimitMs, signal, requestKey) {
  if (action !== 'optimize' && action !== 'benchmark') throw new Error('Unknown planning action.');
  return api(`/planning/${action}`, {
    method: 'POST', json: { order_ids: orderIds, mode, stage_time_limit_ms: stageTimeLimitMs }, signal,
    extraHeaders: requestKey ? { 'Idempotency-Key': requestKey } : undefined,
  });
}

export function submitScenario(baseRunId, stockOverrides, mode, signal) {
  return api('/planning/scenario', {
    method: 'POST',
    json: { base_run_id: baseRunId, stock_overrides: stockOverrides, ...(mode && { mode }) },
    signal,
  });
}
