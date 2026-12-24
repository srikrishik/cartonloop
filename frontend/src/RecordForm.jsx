import { useState } from 'react';

const orientations = ['LWH', 'LHW', 'WLH', 'WHL', 'HLW', 'HWL'];
const text = (key, label, required = true) => ({ key, label, required, type: 'text' });
const integer = (key, label, min = 0, required = true, initial) => ({
  key, label, min, required, initial, type: 'number',
});
const select = (key, label, options, initial) => ({ key, label, options, initial, type: 'select' });
const flag = (key, label, initial = false) => ({ key, label, initial, type: 'checkbox' });

const axes = ['length', 'width', 'height'];
const dimensions = (prefix, label) => axes.map((axis) =>
  integer(`${prefix}${axis}_mm`, `${label} ${axis} (mm)`, 1),
);

const fields = {
  products: [
    text('sku', 'Product SKU'), text('name', 'Product name'), ...dimensions('', 'Product'),
    integer('mass_g', 'Mass (g)', 1), integer('clearance_mm', 'Clearance per face (mm)'),
    integer('max_top_load_g', 'Maximum top load (g)', 0, false),
    flag('fragile', 'Fragile'), flag('stackable', 'Supports stacking'),
    text('handling_notes', 'Handling or compatibility notes', false),
  ],
  cartons: [
    text('sku', 'Carton SKU or asset ID'), text('name', 'Carton name'),
    ...dimensions('internal_', 'Internal'), ...dimensions('external_', 'External'),
    integer('tare_g', 'Tare mass (g)', 1), integer('max_payload_g', 'Maximum payload (g)', 1),
    text('material', 'Material'), integer('material_mass_g', 'Known material mass (g)', 1, false),
    integer('unit_cost_minor', 'Unit cost (paise)'), integer('preparation_cost_minor', 'Preparation cost (paise)', 0, true, 0),
    integer('stock', 'Available stock'), select('kind', 'Source', ['new', 'recovered'], 'new'),
    text('condition', 'Condition'),
    select('inspection', 'Inspection', ['uninspected', 'passed', 'failed'], 'uninspected'),
    select('approval', 'Approval', ['pending', 'approved', 'rejected'], 'pending'),
    flag('individual_asset', 'Individually tracked recovered asset'),
    text('compatibility_notes', 'Compatibility notes', false),
  ],
  orders: [text('order_id', 'Order ID')],
};

function Field({ field, value, onChange, editing }) {
  const { key, label, type, required, min, options } = field;
  if (type === 'checkbox') {
    return <label className="check"><input type="checkbox" checked={value} onChange={(event) => onChange(event.target.checked)} />{label}</label>;
  }
  const identifier = key === 'sku' || key === 'order_id';
  return (
    <label className="field">
      <span>{label}{required === false && <small>Optional</small>}</span>
      {type === 'select' ? (
        <select value={value} onChange={(event) => onChange(event.target.value)}>
          {options.map((option) => <option key={option}>{option}</option>)}
        </select>
      ) : (
        <input
          type={type} required={required} min={min} max={type === 'number' ? 2147483647 : undefined}
          step={type === 'number' ? 1 : undefined} value={value} readOnly={editing && identifier}
          pattern={identifier ? '[A-Za-z0-9][A-Za-z0-9_\\-]{0,63}' : undefined}
          title={identifier ? 'Use 1–64 letters, digits, underscores, or hyphens. Start with a letter or digit.' : undefined}
          maxLength={identifier ? 64 : key.endsWith('notes') ? 1000 : type === 'text' ? 160 : undefined}
          onChange={(event) => onChange(event.target.value)}
        />
      )}
    </label>
  );
}

export function RecordForm({ resource, record, products, onSave, onCancel, busy }) {
  const [values, setValues] = useState(() => Object.fromEntries(fields[resource].map((field) =>
    [field.key, record?.[field.key] ?? field.initial ?? ''],
  )));
  const [rotations, setRotations] = useState(record?.rotations || ['LWH']);
  const [lines, setLines] = useState(() => (
    record?.lines || [{ product_sku: '', quantity: 1 }]
  ).map((line, index) => ({ ...line, key: index })));
  const [nextKey, setNextKey] = useState(lines.length);
  const [error, setError] = useState('');
  const updateLine = (key, field, value) => setLines((current) => current.map((line) =>
    line.key === key ? { ...line, [field]: value } : line,
  ));

  function submit(event) {
    event.preventDefault();
    const payload = {};
    for (const { key, type } of fields[resource]) {
      const value = values[key];
      payload[key] = type === 'number' ? (value === '' ? null : Number(value))
        : type === 'text' ? value.trim() || null : value;
    }
    if (resource === 'products') {
      if (!rotations.length) {
        setError('Select at least one allowed rotation.');
        return;
      }
      payload.rotations = rotations;
    }
    if (resource === 'orders') {
      if (new Set(lines.map((line) => line.product_sku)).size !== lines.length) {
        setError('Use one line per product and enter its total quantity.');
        return;
      }
      payload.lines = lines.map(({ product_sku, quantity }) => ({ product_sku, quantity: Number(quantity) }));
    }
    setError('');
    onSave(payload);
  }

  return (
    <form onSubmit={submit} className="panel editor">
      <h2>{record ? 'Edit record' : 'New record'}</h2>
      <fieldset disabled={busy}>
        <div className="form-grid">
          {fields[resource].map((field) => (
            <Field key={field.key} field={field} value={values[field.key]} editing={Boolean(record)}
              onChange={(value) => setValues((current) => ({ ...current, [field.key]: value }))} />
          ))}
        </div>
        {resource === 'products' && (
          <fieldset className="subgroup">
            <legend>Allowed rotations</legend>
            <p className="muted">Choose how length, width, and height may align with the carton axes.</p>
            <div className="rotation-grid">
              {orientations.map((rotation) => (
                <label className="check" key={rotation}>
                  <input type="checkbox" checked={rotations.includes(rotation)} onChange={(event) => {
                    const checked = event.target.checked;
                    setRotations((current) => checked ? [...current, rotation] : current.filter((item) => item !== rotation));
                  }} />
                  {rotation}
                </label>
              ))}
            </div>
          </fieldset>
        )}
        {resource === 'orders' && (
          <fieldset className="subgroup">
            <legend>Product lines</legend>
            {lines.map((line, index) => (
              <div className="order-line" key={line.key}>
                <label className="field">
                  <span>Product {index + 1}</span>
                  <select required value={line.product_sku} onChange={(event) => updateLine(line.key, 'product_sku', event.target.value)}>
                    <option value="">Select a product</option>
                    {products.map((product) => <option key={product.sku} value={product.sku}>{product.name} · {product.sku}</option>)}
                  </select>
                </label>
                <label className="field">
                  <span>Quantity {index + 1}</span>
                  <input required type="number" min="1" max="2147483647" step="1" value={line.quantity}
                    onChange={(event) => updateLine(line.key, 'quantity', event.target.value)} />
                </label>
                <button type="button" className="button secondary" disabled={lines.length === 1}
                  aria-label={`Remove line ${index + 1}`}
                  onClick={() => setLines((current) => current.filter((item) => item.key !== line.key))}>Remove</button>
              </div>
            ))}
            <button type="button" className="button secondary" disabled={lines.length >= 1000} onClick={() => {
              setLines((current) => [...current, { product_sku: '', quantity: 1, key: nextKey }]);
              setNextKey(nextKey + 1);
            }}>Add product line</button>
          </fieldset>
        )}
        {error && <p role="alert" className="feedback failure">{error}</p>}
        <div className="actions">
          <button className="button" type="submit">{busy ? 'Saving…' : 'Save record'}</button>
          <button className="button secondary" type="button" onClick={onCancel}>Cancel</button>
        </div>
      </fieldset>
    </form>
  );
}
