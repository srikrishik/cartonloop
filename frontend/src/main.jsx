import { StrictMode, useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { api } from './api.js';
import { RecordForm } from './RecordForm.jsx';
import './styles.css';

const sections = {
  overview: { title: 'Overview' },
  products: { title: 'Products', singular: 'product', description: 'Record item dimensions and handling requirements.' },
  cartons: { title: 'Cartons', singular: 'carton', description: 'Track dimensions, available stock, and recovered carton inspections.' },
  orders: { title: 'Orders', singular: 'order', description: 'Manage shipments and their product quantities.' },
};

function currentPage() {
  const key = window.location.hash.slice(1);
  return Object.hasOwn(sections, key) ? key : 'overview';
}

function useLoad(page, version) {
  const [state, setState] = useState({ loading: true });
  useEffect(() => {
    const controller = new AbortController();
    const signal = controller.signal;
    setState({ loading: true });
    const requests = [api(`/${page}`, { signal })];
    if (page === 'orders') requests.push(api('/products', { signal }));
    Promise.all(requests).then(([data, products]) => {
      if (!signal.aborted) setState({ data, products: products || [] });
    }).catch((error) => {
      if (!signal.aborted) setState({ error: error.message });
    });
    return () => controller.abort();
  }, [page, version]);
  return state;
}

function App() {
  const [page, setPage] = useState(currentPage);
  useEffect(() => {
    const navigate = () => setPage(currentPage());
    window.addEventListener('hashchange', navigate);
    return () => window.removeEventListener('hashchange', navigate);
  }, []);

  return (
    <div className="shell">
      <a className="skip-link" href="#main-content" onClick={(event) => {
        event.preventDefault();
        document.getElementById('main-content').focus();
      }}>Skip to content</a>
      <aside className="sidebar">
        <a className="brand" href="#overview"><span className="brand-mark" aria-hidden="true">CL</span>CartonLoop</a>
        <nav aria-label="Workspace" className="nav">
          {Object.entries(sections).map(([key, { title }]) => (
            <a key={key} href={`#${key}`} aria-current={page === key ? 'page' : undefined}>{title}</a>
          ))}
        </nav>
      </aside>
      <main id="main-content" className="workspace" tabIndex={-1}>
        {page === 'overview' ? <Overview /> : <Management key={page} resource={page} />}
      </main>
    </div>
  );
}

function Overview() {
  const [version, setVersion] = useState(0);
  const state = useLoad('overview', version);
  return (
    <>
      <header className="welcome">
        <h1>CartonLoop overview</h1>
        <p>Smarter packing. Less waste. Lower costs.</p>
      </header>
      <h2 className="section-title">Workspace records</h2>
      <LoadStatus state={state} retry={() => setVersion((value) => value + 1)} />
      {state.data && (
        <div className="stats">
          {['products', 'cartons', 'orders'].map((key) => (
            <a className="panel stat" href={`#${key}`} key={key}>
              <span>{sections[key].title}</span>
              <strong>{state.data[key]}</strong>
              <span className="stat-link">Manage {key} <span aria-hidden="true">↗</span></span>
            </a>
          ))}
        </div>
      )}
      <section className="panel planned">
        <h2>Planned capabilities</h2>
        <p className="muted">Packing optimization, stock allocation, interactive packing instructions, and analytics are scheduled for later phases.</p>
      </section>
    </>
  );
}

function LoadStatus({ state, retry }) {
  if (state.loading) return <p role="status" className="feedback">Loading records…</p>;
  if (state.error) return (
    <div role="alert" className="feedback failure">
      <p>{state.error}</p>
      <button type="button" className="button secondary" onClick={retry}>Retry</button>
    </div>
  );
  return null;
}

function Management({ resource }) {
  const { title, singular, description } = sections[resource];
  const [version, setVersion] = useState(0);
  const state = useLoad(resource, version);
  const [editor, setEditor] = useState(null);
  const [deleting, setDeleting] = useState(null);
  const [file, setFile] = useState(null);
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState(null);
  const idField = resource === 'orders' ? 'order_id' : 'sku';
  const refresh = () => setVersion((value) => value + 1);

  async function mutate(request, onSuccess) {
    setBusy(true);
    setFeedback(null);
    try {
      const result = await request();
      setFeedback({ text: onSuccess(result) });
      refresh();
    } catch (error) {
      setFeedback({ error: true, text: error.message });
    } finally {
      setBusy(false);
    }
  }

  function save(payload) {
    const id = editor.record?.[idField];
    mutate(() => api(`/${resource}${id ? `/${encodeURIComponent(id)}` : ''}`, {
      method: id ? 'PUT' : 'POST', json: payload,
    }), () => {
      setEditor(null);
      return `${payload[idField]} was saved.`;
    });
  }

  return (
    <>
      <header className="heading">
        <div><h1>{title}</h1><p className="muted">{description}</p></div>
        <button className="button" type="button"
          disabled={busy || !state.data || (resource === 'orders' && !state.products?.length)}
          onClick={() => { setFeedback(null); setEditor({}); }}>Add {singular}</button>
      </header>
      <LoadStatus state={state} retry={refresh} />
      {resource === 'orders' && state.products?.length === 0 && (
        <p className="feedback">Add a product before creating an order. <a href="#products">Open products</a></p>
      )}
      {feedback && (
        <p role={feedback.error ? 'alert' : 'status'} className={`feedback ${feedback.error ? 'failure' : 'success'}`}>
          {feedback.text}
        </p>
      )}
      {editor && (
        <RecordForm key={editor.record?.[idField] || 'new'} resource={resource} record={editor.record}
          products={state.products || []} onSave={save} busy={busy} onCancel={() => setEditor(null)} />
      )}
      {deleting && (
        <section className="panel confirmation" aria-label="Confirm deletion">
          <p>Delete <strong>{deleting}</strong>?</p>
          <button className="button danger" type="button" disabled={busy} onClick={() => mutate(
            () => api(`/${resource}/${encodeURIComponent(deleting)}`, { method: 'DELETE' }),
            () => { setDeleting(null); return `${deleting} was deleted.`; },
          )}>Delete record</button>
          <button className="button secondary" type="button" disabled={busy} onClick={() => setDeleting(null)}>Cancel</button>
        </section>
      )}
      {state.data && <RecordTable resource={resource} records={state.data} busy={busy}
        edit={(record) => { setFeedback(null); setEditor({ record }); }}
        remove={(identifier) => { setFeedback(null); setDeleting(identifier); }}
      />}
      <form className="panel import-form" onSubmit={(event) => {
        event.preventDefault();
        const form = event.currentTarget;
        if (!file) return;
        mutate(() => api(`/imports/${resource}`, { method: 'POST', file }), (result) => {
          form.reset();
          setFile(null);
          return `Imported ${result.records_created} records from ${result.rows_imported} CSV rows.`;
        });
      }}>
        <h2>Import CSV</h2>
        <p className="muted">Upload a UTF-8 CSV to add new records. Imports are applied only when every row passes validation.</p>
        <div className="import-controls">
          <label className="field"><span>CSV file</span><input type="file" accept=".csv,text/csv" disabled={busy}
            onChange={(event) => setFile(event.target.files[0] || null)} required /></label>
          <button className="button secondary" type="submit" disabled={busy || !file}>Import file</button>
        </div>
      </form>
    </>
  );
}

const formatCost = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR' });
const tableFields = {
  products: {
    columns: ['Product', 'Dimensions (mm)', 'Mass (g)', 'Handling'],
    cells: (item) => [item.name, [item.length_mm, item.width_mm, item.height_mm].join(' × '), item.mass_g,
      [item.fragile ? 'Fragile' : 'Standard', item.stackable ? 'Stackable' : 'No stacking'].join(' · ')],
  },
  cartons: {
    columns: ['Carton', 'Internal (mm)', 'Stock', 'Source / approval', 'Unit cost'],
    cells: (item) => [item.name, [item.internal_length_mm, item.internal_width_mm, item.internal_height_mm].join(' × '),
      item.stock, `${item.kind} / ${item.approval}`, formatCost.format(item.unit_cost_minor / 100)],
  },
  orders: {
    columns: ['Order', 'Product lines', 'Total units'],
    cells: (item) => [item.order_id, item.lines.map((line) => `${line.product_sku} × ${line.quantity}`).join(', '),
      item.lines.reduce((total, line) => total + line.quantity, 0)],
  },
};

function RecordTable({ resource, records, edit, remove, busy }) {
  const { columns, cells } = tableFields[resource];
  if (!records.length) return <p className="panel empty">No {resource} yet. Add a record or import a CSV.</p>;
  return (
    <div className="panel table-scroll" role="region" tabIndex={0} aria-label={`${sections[resource].title} table`}>
      <table>
        <thead><tr>{columns.map((column) => <th key={column} scope="col">{column}</th>)}<th scope="col">Actions</th></tr></thead>
        <tbody>
          {records.map((record) => {
            const identifier = record.sku || record.order_id;
            const [first, ...rest] = cells(record);
            return (
              <tr key={identifier}>
                <th scope="row">{first}{record.sku && <small>{identifier}</small>}</th>
                {rest.map((cell, index) => <td key={columns[index + 1]}>{cell}</td>)}
                <td>
                  <div className="row-actions">
                    <button className="text-button" type="button" disabled={busy} aria-label={`Edit ${identifier}`} onClick={() => edit(record)}>Edit</button>
                    <button className="text-button delete" type="button" disabled={busy} aria-label={`Delete ${identifier}`} onClick={() => remove(identifier)}>Delete</button>
                  </div>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

createRoot(document.getElementById('root')).render(<StrictMode><App /></StrictMode>);
