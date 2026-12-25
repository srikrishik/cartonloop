import { useState } from 'react';
import { api } from '../api.js';
import { dimensions, MODE_NAMES, money } from '../planning/data.js';
import { Badge, ResourceStatus, SubmissionStatus, useResource, useSubmission } from '../planning/shared.jsx';
import { Field, PageHeading, RupeeInput } from './forms.jsx';
import { optionalBoolean, optionalNumber, toPaise } from './values.js';

const priorities = { cost: 'Lower packaging cost', materials: 'Reduce new material use', speed: 'Simpler packing workflow' };

export function AssessmentPage({ onPricing }) {
  const [source, setSource] = useState('catalogue');
  const [selected, setSelected] = useState([]);
  const [liveStock, setLiveStock] = useState(true);
  const [result, setResult] = useState(null);
  const [entryError, setEntryError] = useState('');
  const products = useResource(source === 'catalogue' ? '/products' : null);
  const submission = useSubmission();

  function assess(event) {
    event.preventDefault();
    setEntryError('');
    setResult(null);
    const data = new FormData(event.currentTarget);
    const number = (key) => optionalNumber(data.get(key));
    try {
      const body = {
        product_skus: source === 'catalogue' ? selected : [],
        manual_product: source === 'manual' ? {
          name: data.get('product_name'),
          length_mm: number('length_mm'), width_mm: number('width_mm'), height_mm: number('height_mm'),
          mass_g: number('mass_g'), clearance_mm: number('clearance_mm'),
          fragile: optionalBoolean(data.get('fragile')), stackable: optionalBoolean(data.get('stackable')),
          max_top_load_g: number('max_top_load_g'), handling_notes: String(data.get('handling_notes') || '').trim() || null,
        } : null,
        monthly_orders: number('monthly_orders'),
        typical_items_per_order: number('typical_items_per_order'),
        current_cost_per_order_minor: toPaise(data.get('current_cost')),
        current_packaging: data.get('current_packaging'),
        use_catalogue_stock: liveStock,
        new_cartons: liveStock ? null : number('new_cartons'),
        recovered_cartons: liveStock ? null : number('recovered_cartons'),
        priorities: data.getAll('priorities'),
        software_budget_minor: toPaise(data.get('budget')),
      };
      submission.submit('Preparing recommendations…', (signal) => api('/customer/assessment', {
        method: 'POST', json: body, signal,
      }), setResult);
    } catch (error) {
      setEntryError(error.message);
    }
  }

  return <>
    <PageHeading title="Customer assessment" summary="Match the tools to your products, packing workflow, and budget." />
    <form onSubmit={assess} className="customer-form">
      <fieldset disabled={Boolean(submission.pending)} className="customer-grid">
        <section className="panel planning-panel customer-panel">
          <h2>Products to assess</h2>
          <fieldset className="customer-options" aria-label="Product source">
            <label className="check"><input name="source" type="radio" checked={source === 'catalogue'}
              onChange={() => setSource('catalogue')} />Catalogue products</label>
            <label className="check"><input name="source" type="radio" checked={source === 'manual'}
              onChange={() => setSource('manual')} />Manual measurements</label>
          </fieldset>
          {source === 'catalogue' ? <>
            <p className="muted">Select products from your catalogue. <a className="text-button" href="#products">Import product CSV</a> in Products to assess imported records.</p>
            <ResourceStatus state={products} label="Loading catalogue products…" />
            {products.data?.length === 0 && <p className="feedback">Start with manual measurements or add catalogue products.</p>}
            {products.data?.length > 0 && <div className="order-picker-list assessment-product-list">
              {products.data.map((product) => {
                const checked = selected.includes(product.sku);
                return <label key={product.sku} className={`order-pick ${checked ? 'is-selected' : ''}`}>
                  <input type="checkbox" aria-label={product.sku} checked={checked} disabled={!checked && selected.length >= 30}
                    onChange={(event) => setSelected((current) => event.target.checked
                      ? [...current, product.sku] : current.filter((sku) => sku !== product.sku))} />
                  <span><strong>{product.name}</strong><small>{product.sku} · {product.mass_g} g · {dimensions([product.length_mm, product.width_mm, product.height_mm])}</small></span>
                </label>;
              })}
            </div>}
          </> : <ManualProduct />}
        </section>
        <section className="panel planning-panel customer-panel">
          <h2>Business and stock</h2>
          <div className="customer-fields">
            <Field label="Monthly orders"><input name="monthly_orders" type="number" min="1" max="2147483647" required /></Field>
            <Field label="Typical items per order"><input name="typical_items_per_order" type="number" min="1" max="2147483647" required /></Field>
            <RupeeInput label="Current packaging cost per order (INR)" name="current_cost" />
            <RupeeInput label="Monthly software budget (INR)" name="budget" />
            <Field label="Current carton sourcing"><select name="current_packaging" defaultValue="unknown">
              <option value="unknown">Not sure</option><option value="new">Mainly new cartons</option>
              <option value="recovered">Mainly recovered cartons</option><option value="mixed">A mix of new and recovered</option>
            </select></Field>
          </div>
          <label className="check"><input type="checkbox" checked={liveStock} onChange={(event) => setLiveStock(event.target.checked)} />
            Use current catalogue stock</label>
          {!liveStock && <div className="customer-fields">
            <Field label="Available new cartons"><input type="number" name="new_cartons" min="0" max="2147483647" /></Field>
            <Field label="Available approved recovered cartons"><input type="number" name="recovered_cartons" min="0" max="2147483647" /></Field>
          </div>}
          <fieldset className="customer-options" aria-label="Packaging priorities">
            {Object.entries(priorities).map(([value, label]) => <label className="check" key={value}>
              <input name="priorities" type="checkbox" value={value} />{label}</label>)}
          </fieldset>
        </section>
      </fieldset>
      <div className="actions">
        <button type="submit" className="button" disabled={Boolean(submission.pending) || (source === 'catalogue' && !selected.length)}>Get recommendations</button>
      </div>
    </form>
    {entryError && <p role="alert" className="feedback failure">{entryError}</p>}
    <SubmissionStatus state={submission} />
    {result && <AssessmentResult result={result} onPricing={onPricing} />}
  </>;
}

function ManualProduct() {
  return <>
    <p className="muted">Use measurements you take yourself. Leave unknown details blank for manual confirmation.</p>
    <div className="customer-fields">
      <Field label="Product name"><input name="product_name" maxLength="160" required /></Field>
      {[['Length (mm)', 'length_mm'], ['Width (mm)', 'width_mm'], ['Height (mm)', 'height_mm'], ['Weight (g)', 'mass_g'],
        ['Clearance per face (mm)', 'clearance_mm'], ['Maximum top load (g)', 'max_top_load_g']].map(([label, key]) =>
        <Field label={label} key={key}><input name={key} type="number" min={key === 'clearance_mm' || key === 'max_top_load_g' ? 0 : 1} max="2147483647" /></Field>)}
      <Field label="Fragile">
        <select name="fragile"><option value="">Unknown</option><option value="true">Yes</option><option value="false">No</option></select>
      </Field>
      <Field label="Supports stacking">
        <select name="stackable"><option value="">Unknown</option><option value="true">Yes</option><option value="false">No</option></select>
      </Field>
    </div>
    <Field label="Handling notes"><textarea name="handling_notes" rows="2" maxLength="1000" /></Field>
  </>;
}

const levels = { essential: 'Essential', optional: 'Recommended option', 'not-needed': 'Not needed now', planned: 'Planned' };

function AssessmentResult({ result, onPricing }) {
  return <section className="customer-result" aria-labelledby="assessment-result">
    <div className="section-heading"><div>
      <h2 id="assessment-result">Recommended configuration</h2>
      <p className="muted">Suggested mode: {MODE_NAMES[result.mode]} · {result.new_cartons ?? 'Unknown'} new and {result.recovered_cartons ?? 'unknown'} approved recovered cartons in the assessment.</p>
      <p className="muted">Suggested service estimate: {money(result.suggested_quote.monthly_service_fee_minor)}/month.</p>
    </div>
      <button className="button secondary" type="button" onClick={() => onPricing(result.suggested_quote.modules.map((entry) => entry.id))}>Review suggested pricing</button>
    </div>
    <div className="customer-grid result-cards">
      {result.recommendations.map(({ feature, level, reason }) => <article className="panel planning-panel customer-panel" key={feature.id}>
        <Badge tone={level === 'essential' ? 'good' : 'neutral'}>{levels[level]}</Badge>
        <h3>{feature.name}</h3><p>{reason}</p>
        {feature.monthly_fee_minor > 0 && <small className="muted">{money(feature.monthly_fee_minor)}/month proposed</small>}
      </article>)}
    </div>
    <section className="panel planning-panel customer-panel customer-result">
      <h2>Manual confirmations</h2>
      {result.confirmations.length > 0 && <ul className="reasons">{result.confirmations.map((item) => <li key={item}>{item}</li>)}</ul>}
      {result.products.map((product) => <div className="product-review" key={product.sku || product.name}>
        <h3>{product.name}</h3>
        <p className="muted">{dimensions(product.dimensions_mm.map((value) => value ?? 'Unknown'))} · {product.mass_g == null ? 'Weight unknown' : `${product.mass_g} g`}
          {product.eligible_carton_types != null && ` · ${product.eligible_carton_types} carton types pass the single-item screen`}</p>
        {product.confirmations.length ? <ul className="reasons">{product.confirmations.map((item) => <li key={item}>{item}</li>)}</ul>
          : <p className="muted">No missing handling fields were flagged in this assessment.</p>}
      </div>)}
    </section>
  </section>;
}
