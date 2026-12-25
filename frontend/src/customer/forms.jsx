export function Field({ label, children }) {
  return <label className="field"><span>{label}</span>{children}</label>;
}

export function PageHeading({ title, summary, children }) {
  return <header className="heading planning-heading">
    <div><h1>{title}</h1><p className="muted">{summary}</p></div>
    {children}
  </header>;
}

export function RupeeInput({ label, name, required = false }) {
  return <Field label={label}>
    <input name={name} inputMode="decimal" pattern="[0-9]+([.][0-9]{1,2})?" required={required} placeholder={required ? '0.00' : undefined} />
  </Field>;
}
