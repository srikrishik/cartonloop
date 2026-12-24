import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { once } from 'node:events';
import { mkdir, mkdtemp, rm } from 'node:fs/promises';
import { createServer } from 'node:net';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { after, before, test } from 'node:test';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright-core';

const root = fileURLToPath(new URL('../../', import.meta.url));
const frontend = join(root, 'frontend');
const python = process.env.CARTONLOOP_TEST_PYTHON || join(root, '.venv', 'bin', 'python');
const executablePath = process.env.CARTONLOOP_CHROMIUM_PATH;
const screenshots = process.env.CARTONLOOP_TEST_SCREENSHOTS;
const stop = (ms) => new Promise((done) => setTimeout(done, ms));
const children = [];
let work, apiBase, webBase, browser, benchmarkId;

async function freePort() {
  const listener = createServer();
  listener.listen(0, '127.0.0.1');
  await once(listener, 'listening');
  const { port } = listener.address();
  await new Promise((done) => listener.close(done));
  return port;
}

function launch(program, args, cwd, env = {}) {
  const child = spawn(program, args, { cwd, env: { ...process.env, ...env }, stdio: ['ignore', 'pipe', 'pipe'] });
  const entry = { child, output: '' };
  for (const stream of [child.stdout, child.stderr]) stream.on('data', (data) => {
    entry.output = (entry.output + data.toString()).slice(-6000);
  });
  children.push(entry);
  return entry;
}

async function ready(url, service) {
  for (let attempt = 0; attempt < 300; attempt += 1) {
    if (service.child.exitCode != null) throw new Error(service.output);
    try {
      const reply = await fetch(url, { signal: AbortSignal.timeout(5000) });
      if (reply.ok) return;
    } catch {
      // The local services can take a moment to import dependencies.
    }
    await stop(200);
  }
  throw new Error(`Service did not start: ${url}\n${service.output}`);
}

before(async () => {
  work = await mkdtemp(join(tmpdir(), 'cartonloop-browser-'));
  if (screenshots) await mkdir(screenshots, { recursive: true });
  const database = join(work, 'demo.sqlite3');
  const seeded = launch(python, ['-m', 'backend.app.cli', 'seed-demo', '--db', database], root);
  assert.equal((await once(seeded.child, 'exit'))[0], 0, seeded.output);
  const apiPort = await freePort();
  let webPort = await freePort();
  while (webPort === apiPort) webPort = await freePort();
  apiBase = `http://127.0.0.1:${apiPort}`;
  webBase = `http://127.0.0.1:${webPort}`;
  const server = launch(python, ['-m', 'uvicorn', 'backend.app.main:app', '--host', '127.0.0.1',
    '--port', String(apiPort)], root, { CARTONLOOP_DB_PATH: database });
  await ready(`${apiBase}/api/health`, server);
  const vite = launch(process.execPath, [join(frontend, 'node_modules/vite/bin/vite.js'), '--port', String(webPort)], frontend,
    { CARTONLOOP_API_TARGET: apiBase });
  await ready(`${webBase}/api/overview`, vite);
  await ready(webBase, vite);
  browser = await chromium.launch({
    executablePath, headless: true, args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--disable-dev-shm-usage'],
  });
}, { timeout: 180_000 });

after(async () => {
  await browser?.close();
  await Promise.all(children.map(async ({ child }) => {
    if (child.exitCode != null || child.signalCode != null) return;
    const exited = once(child, 'exit');
    child.kill('SIGTERM');
    await exited;
  }));
  if (work) await rm(work, { recursive: true, force: true });
}, { timeout: 30_000 });

async function pageFor(hash, options = {}) {
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 }, ...options });
  page.setDefaultTimeout(25_000);
  await navigate(page, hash);
  return page;
}

function navigate(page, hash) {
  return page.goto(`${webBase}/${hash}`, { waitUntil: 'commit', timeout: 75_000 });
}

async function screenshot(page, name) {
  if (screenshots) await page.screenshot({ path: join(screenshots, `${name}.png`), fullPage: true });
}

async function apiRequest(path, method = 'GET', body) {
  const reply = await fetch(`${apiBase}/api${path}`, {
    method, headers: { 'content-type': 'application/json' }, body: body && JSON.stringify(body),
    signal: AbortSignal.timeout(30_000),
  });
  assert.ok(reply.ok, `${path} returned ${reply.status}`);
  return reply.json();
}

async function savedBenchmark() {
  if (!benchmarkId) {
    const saved = await apiRequest('/planning/benchmark', 'POST', {
      order_ids: ['DEMO-001', 'DEMO-002', 'DEMO-003', 'DEMO-004'], mode: 'cost-first', stage_time_limit_ms: 5000,
    });
    benchmarkId = saved.run_id;
  }
  return benchmarkId;
}

test('live benchmark and real WebGL rendering, orbit, multi-carton and packing sequence', { timeout: 150_000 }, async () => {
  const page = await pageFor('#optimization');
  const errors = [];
  page.on('pageerror', (error) => errors.push(error.message));
  try {
    await page.getByRole('button', { name: 'Select all eligible' }).click();
    await page.getByRole('radio', { name: /Cost-first/ }).check();
    let requests = 0;
    await page.route('**/api/planning/benchmark', async (route) => {
      requests += 1;
      await stop(650);
      await route.continue();
    });
    const response = page.waitForResponse((res) => res.url().endsWith('/api/planning/benchmark') && res.status() === 201);
    await page.getByRole('button', { name: 'Run benchmark' }).click();
    await page.getByText('Benchmarking the selected orders…').waitFor();
    assert.ok(await page.getByRole('button', { name: 'Run benchmark' }).isDisabled());
    assert.ok(await page.getByRole('button', { name: 'Run optimization' }).isDisabled());
    benchmarkId = (await (await response).json()).run_id;
    await page.getByRole('heading', { name: 'Strategy comparison' }).waitFor();
    await page.locator('.recharts-surface').first().waitFor();
    assert.equal(requests, 1);
    await page.getByText('Equal cost (₹0.00)', { exact: true }).waitFor();
    await page.getByText('₹13.50 higher', { exact: true }).waitFor();
    await page.getByLabel('Chart metric').selectOption('cost');
    await screenshot(page, 'benchmark-desktop');
    await page.getByRole('button', { name: 'Inspect packing' }).click();
    await page.getByRole('button', { name: /DEMO-002/ }).click();
    await page.getByLabel('Packing carton').selectOption('1');
    assert.match(await page.getByLabel('Packing carton').locator('option:checked').textContent(), /Carton 2/);
    await page.locator('[data-webgl-ready="true"] canvas').waitFor();
    await page.getByRole('button', { name: /DEMO-004/ }).click();
    await page.getByText('Fragile', { exact: true }).waitFor();
    assert.ok(await page.getByRole('checkbox', { name: 'Show clearance' }).isChecked());
    await page.getByRole('checkbox', { name: 'Show clearance' }).uncheck();
    await page.getByRole('checkbox', { name: 'Show clearance' }).check();
    const canvas = page.locator('[data-webgl-ready="true"] canvas');
    const beforeOrbit = await canvas.screenshot();
    const bounds = await canvas.boundingBox();
    await page.mouse.move(bounds.x + bounds.width / 2, bounds.y + bounds.height / 2);
    await page.mouse.down();
    await page.mouse.move(bounds.x + bounds.width * .63, bounds.y + bounds.height * .61, { steps: 6 });
    await page.mouse.up();
    assert.notDeepEqual(await canvas.screenshot(), beforeOrbit);
    await page.getByRole('button', { name: 'Zoom in' }).click();
    await page.getByRole('button', { name: 'Reset camera' }).click();
    await screenshot(page, 'packing-desktop');
    await page.getByRole('button', { name: 'Packing table' }).click();
    await page.getByRole('region', { name: 'Packing placement coordinates' }).getByText('(10, 10, 10)', { exact: true }).waitFor();
    await page.getByLabel('Inspect strategy').selectOption('independent');
    await page.getByRole('button', { name: /DEMO-004/ }).click();
    await page.getByText('Every retained candidate needs stock unavailable in this plan\'s remaining inventory.').waitFor();
    await page.getByRole('button', { name: /DEMO-002/ }).click();
    await page.getByText('Step 2 of 2', { exact: true }).waitFor();
    await page.getByRole('button', { name: 'Previous', exact: true }).click();
    await page.getByText('Step 1 of 2', { exact: true }).waitFor();
    await page.getByRole('button', { name: 'Restart', exact: true }).click();
    await page.getByText('Step 0 of 2', { exact: true }).waitFor();
    await page.getByRole('button', { name: 'Play', exact: true }).click();
    await page.getByRole('button', { name: 'Pause', exact: true }).click();
    await page.getByRole('button', { name: 'Next', exact: true }).click();
    await page.getByText('Step 1 of 2', { exact: true }).waitFor();
    assert.deepEqual(errors, []);
  } finally {
    await page.close();
  }
});

test('balanced and eco-first runs, mobile shortage preview, and immutable run history', { timeout: 150_000 }, async () => {
  const parentId = await savedBenchmark();
  const page = await pageFor('#optimization', { viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
  try {
    for (const mode of ['Balanced', 'Eco-first']) {
      await navigate(page, '#optimization');
      await page.getByRole('checkbox', { name: 'DEMO-001' }).check();
      await page.getByRole('radio', { name: new RegExp(mode) }).check();
      await page.getByRole('button', { name: 'Run optimization' }).click();
      await page.getByRole('heading', { name: 'Optimization results' }).waitFor();
      await page.getByText(new RegExp(`^${mode} ·`)).waitFor();
    }
    const originalStock = await apiRequest('/cartons');
    await navigate(page, `#scenarios/${parentId}`);
    await page.getByRole('spinbutton', { name: 'Scenario stock for DEMO-REC-01' }).fill('0');
    await page.getByRole('button', { name: 'Preview shortage' }).click();
    await page.getByRole('heading', { name: 'Original vs. shortage preview' }).waitFor();
    await page.getByText('DEMO-REC-01 · 1 → 0', { exact: true }).waitFor();
    await page.getByText('Equal cost (₹0.00)', { exact: true }).waitFor();
    await page.getByRole('region', { name: 'Changed carton allocations' }).getByText('DEMO-004', { exact: true }).waitFor();
    assert.deepEqual(await apiRequest('/cartons'), originalStock);
    assert.ok(await page.evaluate(() => innerWidth === 390 && document.documentElement.scrollWidth <= innerWidth));
    await screenshot(page, 'scenario-mobile');
    await page.getByRole('navigation', { name: 'Workspace' }).getByRole('link', { name: 'History' }).click();
    await page.getByRole('link', { name: /Open Scenario/ }).waitFor();
    await page.getByRole('link', { name: `Open Benchmark ${parentId.slice(0, 8)}`, exact: true }).click();
    await page.getByRole('button', { name: 'Inspect packing' }).click();
    const product = await apiRequest('/products/DEMO-DISPENSER');
    try {
      await apiRequest('/products/DEMO-DISPENSER', 'PUT', { ...product, name: 'Later catalogue name', length_mm: product.length_mm + 1 });
      await page.reload({ waitUntil: 'commit' });
      await page.getByRole('button', { name: 'Inspect packing' }).click();
      await page.getByRole('button', { name: /DEMO-004/ }).click();
      await page.getByRole('region', { name: 'Run and solver details' }).waitFor();
      await page.getByLabel('Current packing item').getByRole('heading', { name: /Glass pump dispenser/ }).waitFor();
      await page.getByLabel('Current packing item').getByText('170 × 135 × 120 mm', { exact: true }).first().waitFor();
      assert.ok(await page.evaluate(() => innerWidth === 390 && document.documentElement.scrollWidth <= innerWidth));
      await screenshot(page, 'packing-mobile');
    } finally {
      await apiRequest('/products/DEMO-DISPENSER', 'PUT', product);
    }
  } finally {
    await page.close();
  }
});

test('disabled WebGL falls back to exact saved placement rows', { timeout: 75_000 }, async () => {
  const id = await savedBenchmark();
  const fallbackBrowser = await chromium.launch({ executablePath, args: ['--disable-webgl', '--disable-webgl2'] });
  try {
    const page = await fallbackBrowser.newPage();
    await navigate(page, `#optimization/${id}`);
    await page.getByRole('button', { name: 'Inspect packing' }).click({ timeout: 25_000 });
    await page.getByRole('button', { name: /DEMO-004/ }).click();
    await page.getByText(/3D is unavailable here/).waitFor();
    await page.getByRole('region', { name: 'Packing placement coordinates' }).getByText('(10, 10, 10)', { exact: true }).waitFor();
    assert.equal(await page.locator('.packing-canvas canvas').count(), 0);
    await page.getByRole('button', { name: 'Restart' }).click();
    await page.getByText('Step 0 of 1', { exact: true }).waitFor();
    await page.getByRole('button', { name: 'Next', exact: true }).click();
    await page.getByText('Step 1 of 1', { exact: true }).waitFor();
  } finally {
    await fallbackBrowser.close();
  }
});

test('optimization handles controlled loading, API error and empty-order responses', { timeout: 45_000 }, async () => {
  const page = await browser.newPage();
  let responseType = 'error';
  try {
    await page.route('**/api/orders', async (route) => {
      await stop(650);
      if (responseType === 'error') {
        await route.fulfill({ status: 503, json: { detail: [{ field: 'database', message: 'Test database is temporarily unavailable.' }] } });
      } else if (responseType === 'empty') {
        await route.fulfill({ status: 200, json: [] });
      } else {
        await route.continue();
      }
    });
    await navigate(page, '#optimization');
    await page.getByText('Loading existing orders…').waitFor();
    await page.getByRole('alert').getByText(/Test database is temporarily unavailable/).waitFor();
    responseType = 'empty';
    await page.getByRole('button', { name: 'Retry' }).click();
    await page.getByText('No orders to optimize').waitFor();
    assert.ok(await page.getByRole('button', { name: 'Run optimization' }).isDisabled());
    responseType = 'real';
    await page.reload({ waitUntil: 'commit' });
    await page.getByRole('checkbox', { name: 'DEMO-001' }).check();
    assert.ok(await page.getByRole('button', { name: 'Run optimization' }).isEnabled());
  } finally {
    await page.close();
  }
});

test('catalogue screens and keyboard controls support an end-to-end order', { timeout: 120_000 }, async () => {
  const page = await pageFor('#overview');
  try {
    await page.getByRole('heading', { name: 'CartonLoop overview' }).waitFor();
    await page.getByRole('link', { name: 'Skip to content' }).press('Enter');
    assert.equal(await page.evaluate(() => document.activeElement.id), 'main-content');
    const nav = page.getByRole('navigation', { name: 'Workspace' });
    await nav.getByRole('link', { name: 'Products', exact: true }).press('Enter');
    await page.getByRole('button', { name: 'Edit DEMO-TEA', exact: true }).press('Enter');
    await page.getByLabel('Product name', { exact: true }).fill('Tea tin for browser verification');
    await page.getByRole('button', { name: 'Save record' }).press('Enter');
    await page.getByText('DEMO-TEA was saved.').waitFor();
    assert.equal((await apiRequest('/products/DEMO-TEA')).name, 'Tea tin for browser verification');

    await nav.getByRole('link', { name: 'Cartons', exact: true }).press('Enter');
    await page.getByRole('button', { name: 'Edit DEMO-SMALL', exact: true }).press('Enter');
    await page.getByLabel('Carton name', { exact: true }).fill('Small carton for browser verification');
    await page.getByRole('button', { name: 'Save record' }).press('Enter');
    await page.getByText('DEMO-SMALL was saved.').waitFor();
    assert.equal((await apiRequest('/cartons/DEMO-SMALL')).name, 'Small carton for browser verification');

    await nav.getByRole('link', { name: 'Orders', exact: true }).press('Enter');
    await page.getByRole('region', { name: 'Orders table' }).waitFor();
    await page.getByRole('button', { name: 'Add order' }).press('Enter');
    await page.getByLabel('Order ID', { exact: true }).fill('VERIFY-ORDER');
    const productLines = page.getByRole('group', { name: 'Product lines' }).getByRole('combobox');
    await productLines.nth(0).selectOption('DEMO-TEA');
    await page.getByRole('button', { name: 'Add product line' }).press('Enter');
    await productLines.nth(1).selectOption('DEMO-MUG');
    await page.getByRole('button', { name: 'Save record' }).press('Enter');
    await page.getByText('VERIFY-ORDER was saved.').waitFor();
    assert.equal((await apiRequest('/orders/VERIFY-ORDER')).lines.length, 2);

    await nav.getByRole('link', { name: 'Optimization', exact: true }).press('Enter');
    await page.getByRole('checkbox', { name: 'VERIFY-ORDER', exact: true }).press('Space');
    assert.ok(await page.getByRole('checkbox', { name: 'VERIFY-ORDER', exact: true }).isChecked());
    await page.getByRole('button', { name: 'Run optimization' }).press('Enter');
    await page.getByRole('heading', { name: 'Optimization results' }).waitFor();
    await page.getByRole('button', { name: 'Packing table', exact: true }).press('Enter');
    await page.getByRole('region', { name: 'Packing placement coordinates' }).waitFor();
    await page.getByRole('button', { name: 'Restart', exact: true }).press('Enter');
    await page.getByText(/^Step 0 of /).waitFor();
    await page.getByRole('button', { name: 'Next', exact: true }).press('Enter');
    await page.getByText(/^Step 1 of /).waitFor();
  } finally {
    await page.close();
  }
});
