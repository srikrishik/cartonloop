export async function api(path, { method = 'GET', json, file, signal, extraHeaders } = {}) {
  const headers = { ...extraHeaders };
  let body;
  if (json !== undefined) {
    headers['Content-Type'] = 'application/json';
    body = JSON.stringify(json);
  } else if (file) {
    headers['Content-Type'] = 'text/csv';
    body = file;
  }
  const response = await fetch(`/api${path}`, { method, headers, body, signal });
  if (response.status === 204) return null;
  const payload = await response.json().catch(() => null);
  if (!response.ok || !payload) {
    const detail = Array.isArray(payload?.detail) ? payload.detail : [];
    const messages = detail.map(({ row, field, message }) =>
      [row && `Row ${row}`, field?.replaceAll('_', ' '), message].filter(Boolean).join(' · '),
    );
    throw new Error(messages.join('\n') || `The API returned HTTP ${response.status}. Check that the backend is running.`);
  }
  return payload;
}
