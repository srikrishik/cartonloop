import { StrictMode, useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { Catalogue } from './Catalogue.jsx';
import { CustomCartonPage } from './advanced/CustomCarton.jsx';
import { AssessmentPage } from './customer/Assessment.jsx';
import { AffordabilityPage } from './customer/Affordability.jsx';
import { SupportPage } from './customer/Support.jsx';
import { OptimizationPage } from './planning/Optimization.jsx';
import { HistoryPage, RunTable } from './planning/History.jsx';
import { ScenarioPage } from './planning/Scenario.jsx';
import { runsPath } from './planning/client.js';
import { runLink } from './planning/data.js';
import { ResourceStatus, useResource } from './planning/shared.jsx';
import './styles.css';
import './planning/planning.css';
import './customer/customer.css';
import './advanced/advanced.css';

const navigation = [
  ['Overview', 'overview'],
  ['Optimization', 'optimization'],
  ['Scenarios', 'scenarios'],
  ['History', 'history'],
  ['Products', 'products'],
  ['Cartons', 'cartons'],
  ['Custom Carton', 'custom-carton'],
  ['Orders', 'orders'],
  ['Assessment', 'assessment'],
  ['Pricing & Savings', 'affordability'],
  ['Support', 'support'],
];
const recordPages = new Set(['products', 'cartons', 'orders']);

function currentRoute() {
  const [page, id] = window.location.hash.slice(1).split('/');
  return navigation.some(([, key]) => key === page) ? { page, id } : { page: 'overview' };
}

function App() {
  const [{ page, id }, setRoute] = useState(currentRoute);
  const [recentRun, setRecentRun] = useState(null);
  const [suggestedModules, setSuggestedModules] = useState([]);
  useEffect(() => {
    function navigate() {
      setRoute(currentRoute());
      window.scrollTo(0, 0);
      document.getElementById('main-content').focus({ preventScroll: true });
    }
    window.addEventListener('hashchange', navigate);
    return () => window.removeEventListener('hashchange', navigate);
  }, []);

  function openNewRun(run) {
    setRecentRun(run);
    window.location.hash = runLink(run.run_id);
  }

  function openPricing(modules) {
    setSuggestedModules(modules);
    window.location.hash = '#affordability';
  }

  let content;
  if (page === 'overview') content = <Overview />;
  else if (page === 'optimization') content = <OptimizationPage runId={id} recentRun={recentRun} onCreated={openNewRun} />;
  else if (page === 'scenarios') content = <ScenarioPage key={id || 'scenarios'} initialId={id} onCreated={openNewRun} />;
  else if (page === 'history') content = <HistoryPage />;
  else if (page === 'custom-carton') content = <CustomCartonPage key={id || 'custom-carton'} initialRun={id} />;
  else if (page === 'assessment') content = <AssessmentPage onPricing={openPricing} />;
  else if (page === 'affordability') content = <AffordabilityPage suggestedModules={suggestedModules} />;
  else if (page === 'support') content = <SupportPage section={id} />;
  else content = <Catalogue key={page} resource={page} />;

  return (
    <div className="shell">
      <a className="skip-link" href="#main-content" onClick={(event) => {
        event.preventDefault();
        document.getElementById('main-content').focus();
      }}>Skip to content</a>
      <aside className="sidebar">
        <div className="sidebar-inner">
          <a className="brand" href="#overview"><span className="brand-mark" aria-hidden="true">CL</span>CartonLoop</a>
          <nav aria-label="Workspace" className="nav">
            {navigation.map(([title, key]) => (
              <a key={key} href={`#${key}`} aria-current={page === key ? 'page' : undefined}>{title}</a>
            ))}
          </nav>
        </div>
      </aside>
      <main id="main-content" className="workspace" tabIndex={-1}>{content}</main>
    </div>
  );
}

function Overview() {
  const records = useResource('/overview');
  const recent = useResource(runsPath(4));
  return (
    <>
      <header className="welcome workspace-hero">
        <div>
          <h1>CartonLoop overview</h1>
          <p>Smarter packing. Less waste. Lower costs.</p>
        </div>
        <a className="button hero-action" href="#optimization">Start an optimization</a>
      </header>
      <h2 className="section-title">Workspace records</h2>
      <ResourceStatus state={records} label="Loading workspace records…" />
      {records.data && (
        <div className="stats">
          {navigation.filter(([, key]) => recordPages.has(key)).map(([title, key]) => (
            <a className="panel stat" href={`#${key}`} key={key}>
              <span>{title}</span>
              <strong>{records.data[key]}</strong>
              <span className="stat-link">Manage {title.toLowerCase()} <span aria-hidden="true">↗</span></span>
            </a>
          ))}
        </div>
      )}
      <div className="section-heading section-title">
        <h2>Recent planning runs</h2>
        <a className="text-button" href="#history">Open history</a>
      </div>
      <ResourceStatus state={recent} label="Loading recent runs…" />
      {recent.data?.length > 0 && <RunTable runs={recent.data} />}
      {recent.data?.length === 0 && <p className="panel empty">Saved runs appear here after you optimize or benchmark a batch.</p>}
    </>
  );
}

createRoot(document.getElementById('root')).render(<StrictMode><App /></StrictMode>);
