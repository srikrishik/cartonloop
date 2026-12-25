import { useEffect, useRef, useState } from 'react';
import { api } from '../api.js';
import { formatDate } from '../planning/data.js';
import { Badge, ResourceStatus, SubmissionStatus, useResource, useSubmission } from '../planning/shared.jsx';
import { Field, PageHeading } from './forms.jsx';

const names = { catalogue: 'Products and cartons', packing: 'Planning and packing', 'usage-pricing': 'Usage and pricing', technical: 'Technical issue', other: 'Other' };

export function SupportPage({ section }) {
  const info = useResource('/support/info');
  const ticketHeading = useRef(null);

  useEffect(() => {
    if (section === 'ticket') {
      ticketHeading.current?.scrollIntoView({ block: 'start' });
      ticketHeading.current?.focus({ preventScroll: true });
    }
  }, [section]);

  return <>
    <PageHeading title="Support" summary="Find a CartonLoop answer or save a local support ticket." />
    <div className="customer-grid support-grid">
      <Assistant suggested={info.data?.suggested_questions || []} />
      <section className="panel planning-panel customer-panel">
        <h2>Contact channels</h2>
        <ResourceStatus state={info} label="Checking support contacts…" />
        {info.data && <dl className="support-contacts">
          <dt>Email</dt><dd>{info.data.email ? <a className="text-button" href={`mailto:${encodeURIComponent(info.data.email).replace('%40', '@')}`}>{info.data.email}</a> : 'Email support is not configured.'}</dd>
          <dt>Telephone</dt><dd>{info.data.phone ? <a className="text-button" href={`tel:${info.data.phone.replace(/[^\d+]/g, '')}`}>{info.data.phone}</a> : 'Telephone support is not configured.'}</dd>
        </dl>}
        <p className="muted">Tickets are stored in this workspace for local follow-up.</p>
      </section>
    </div>
    <Tickets headingRef={ticketHeading} categories={info.data?.categories || Object.keys(names)} />
  </>;
}

function Assistant({ suggested }) {
  const [question, setQuestion] = useState('');
  const [dialogue, setDialogue] = useState([]);
  const submission = useSubmission();

  function ask(text) {
    const normalized = text.trim();
    if (normalized.length < 2) return;
    submission.submit('Looking up an answer…', (signal) => api('/support/answer', {
      method: 'POST', json: { question: normalized }, signal,
    }), (answer) => {
      setDialogue((turns) => [...turns, { question: normalized, answer }]);
      setQuestion('');
    });
  }

  return <section className="panel planning-panel customer-panel" aria-labelledby="assistant-title">
    <div className="section-heading"><h2 id="assistant-title">CartonLoop assistant</h2><Badge>Automated knowledge base</Badge></div>
    <div className="support-suggestions inline-actions">
      {suggested.map((item) => <button className="button secondary" type="button" key={item}
        disabled={Boolean(submission.pending)} onClick={() => ask(item)}>{item}</button>)}
    </div>
    {dialogue.length > 0 && <div role="log" aria-label="Support conversation" className="support-dialogue">
      {dialogue.map((turn, index) => <article key={index}>
        <p className="support-question"><strong>You</strong> · {turn.question}</p>
        <div className="support-answer">
          <p>{turn.answer.answer}</p>
          <div className="inline-actions">{turn.answer.actions.map((action) =>
            <a className="text-button" key={action.href} href={action.href}>{action.label}</a>)}</div>
        </div>
      </article>)}
    </div>}
    <form onSubmit={(event) => { event.preventDefault(); ask(question); }}>
      <Field label="Ask CartonLoop">
        <input value={question} onChange={(event) => setQuestion(event.target.value)} minLength="2" maxLength="500"
          required placeholder="Ask about packing, imports, or usage" disabled={Boolean(submission.pending)} />
      </Field>
      <div className="actions"><button type="submit" className="button" disabled={Boolean(submission.pending) || question.trim().length < 2}>Ask</button></div>
    </form>
    <SubmissionStatus state={submission} />
  </section>;
}

function Tickets({ headingRef, categories }) {
  const [saved, setSaved] = useState(null);
  const [reference, setReference] = useState('');
  const [lookup, setLookup] = useState(null);
  const creating = useSubmission();
  const finding = useSubmission();
  return <div className="customer-grid customer-result">
    <section className="panel planning-panel customer-panel">
      <h2 ref={headingRef} tabIndex={-1}>Create a local ticket</h2>
      <p className="muted">Describe the issue and keep the reference to look up its status. Submission saves a record to this prototype.</p>
      <form className="customer-form" onSubmit={(event) => {
        event.preventDefault();
        const form = event.currentTarget;
        const data = new FormData(form);
        const contact = data.get('contact').trim();
        setSaved(null);
        creating.submit('Saving ticket…', (signal) => api('/support/tickets', {
          method: 'POST', json: { category: data.get('category'), description: data.get('description'), contact: contact || null }, signal,
        }), (ticket) => {
          form.reset();
          setSaved(ticket);
          setReference(ticket.reference);
        });
      }}>
        <fieldset className="customer-form" disabled={Boolean(creating.pending)}>
          <Field label="Issue category"><select name="category">{categories.map((category) =>
            <option key={category} value={category}>{names[category]}</option>)}</select></Field>
          <Field label="Issue description"><textarea name="description" required minLength="10" maxLength="2000" rows="4" /></Field>
          <Field label="Email or telephone (optional)"><input name="contact" maxLength="160" autoComplete="off" /></Field>
          <button type="submit" className="button">Save local ticket</button>
        </fieldset>
      </form>
      <SubmissionStatus state={creating} />
      {saved && <TicketDetails ticket={saved} />}
    </section>
    <section className="panel planning-panel customer-panel">
      <h2>Check a ticket</h2>
      <form className="customer-form" onSubmit={(event) => {
        event.preventDefault();
        setLookup(null);
        finding.submit('Checking ticket status…',
          (signal) => api(`/support/tickets/${encodeURIComponent(reference.trim())}`, { signal }), setLookup);
      }}>
        <Field label="Ticket reference"><input value={reference} onChange={(event) => setReference(event.target.value)}
          required maxLength="36" disabled={Boolean(finding.pending)} /></Field>
        <button type="submit" className="button secondary" disabled={Boolean(finding.pending)}>Check status</button>
      </form>
      <SubmissionStatus state={finding} />
      {lookup && <TicketDetails ticket={lookup} />}
    </section>
  </div>;
}

function TicketDetails({ ticket }) {
  return <div className="feedback success" role="status">
    <p><strong>Saved locally</strong> · {names[ticket.category]} · {formatDate(ticket.created_at)}</p>
    <p>Reference <code>{ticket.reference}</code></p>
  </div>;
}
