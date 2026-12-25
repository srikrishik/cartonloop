# Phase 4 planning workspace

CartonLoop uses the FastAPI planning and packing results in the browser. The saved plan, cartons, product records, and validated placements provide the data for the workspace and history.

## Start the local app

From the repository root, install the locked dependencies and start the backend and frontend in separate terminals. The alternate ports avoid the unrelated services on 8000 and 5173 in the WSL environment.

```bash
source .venv/bin/activate
python -m pip install -r backend/requirements.txt
npm --prefix frontend ci
python -m backend.app.cli seed-demo
CARTONLOOP_DB_PATH=data/cartonloop-demo.sqlite3 python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8001
```

```bash
CARTONLOOP_API_TARGET=http://127.0.0.1:8001 npm --prefix frontend run dev -- --port 5174
```

Open [the local workspace](http://127.0.0.1:5174). The seed database is separate from the default catalogue database. Use `seed-demo --db /path/to/demo.sqlite3` and set `CARTONLOOP_DB_PATH` to that path if you want a separate manual test database.

## Optimize and inspect packing

1. Open **Optimization** and select one or more orders. The bulk action selects all eligible orders when the list fits the 50-order batch limit. For a larger eligible list it explicitly selects the first 50. Orders outside the 1–10 item range remain visible with the reason they are ineligible.
2. Choose **Cost-first**, **Eco-first**, or **Balanced**, set the solver time per stage if needed, and select **Run optimization**. Select **Run benchmark** to compare the three strategies. The dashboard defaults to 2,000 ms per solver stage and passes that value to the API.
3. In a benchmark result, select **Inspect packing** and choose a strategy. Select an order to inspect its carton usage and reasons. The search panel shows candidate limits, diagnostics, runtime, and truncation. The solver panel shows the actual statuses of Stage A and Stage B, the stage budget, and the distinction between optimality within the generated candidate pool and unrestricted packing.
4. Choose a specific carton from **Packing carton**. Drag to orbit, use the wheel or pinch to zoom, or use the zoom and reset buttons. Select an item in the scene or legend to highlight it. Toggle **Show clearance** on cartons that have padded placements. The **Packing table** shows exact saved product coordinates and support, and opens automatically if WebGL 2 is unavailable.
5. The guide initially shows the completed carton. Select **Restart** to begin with the empty carton, or use **Previous**, **Next**, and **Play** or **Pause**. Each step reveals the next saved placement and shows the corresponding product, rotation, dimensions, mass, clearance and handling. Padded envelopes are drawn separately when requested. The drawing represents cuboids, and the guide depicts the packing sequence. Physical insertion paths and transit safety require operator review.

### Coordinate convention

Backend XYZ is length, width, and height measured from the inside floor corner. In the Three.js scene, those directions are +X, −Z, and +Y respectively. For a saved minimum corner `(X,Y,Z)` and oriented dimensions `(L,W,H)`, the Three.js mesh center is `(X+L/2, Z+H/2, -(Y+W/2))` and its size is `(L,H,W)`. A single uniform display scale is derived from the largest internal carton dimension. The same mapping applies to the separate product and clearance origins and their respective sizes. The carton boundary uses internal dimensions, with source, payload limit and spacing data available beside the drawing.

## Benchmarks, scenarios and history

- **Benchmark comparison** shows absolute strategy totals for assigned orders and physical items, modeled cost in INR, new and recovered cartons, known material mass or the labeled new-carton proxy, void volume in litres, volume-weighted utilization, and allocation time. The chart switches between orders, items, and absolute modeled costs.
- **Matched-order comparisons** use the backend's common assigned-order subset. A negative saving is shown as higher cost, zero as equal cost, and a missing comparable result as unavailable. Cost covers declared cartons and preparation. The material indicators and volume metrics retain their backend meanings. See the [benchmark methodology](benchmarks.md).
- **Stock scenarios** can start from a saved parent run or the **Simulate shortage** action in a result. Reduce one or more saved quantities. Blank inputs keep the saved quantity, and zero makes that record unavailable in the preview. The result compares original and scenario coverage, cost on matched orders, stock changes, and changed carton assignments. Requests only create advisory run history.
- **History** lists optimization, benchmark, and scenario runs with a timestamp, mode, coverage and parent link where applicable. Opening a run renders its saved placements and product details, so later catalogue edits leave the historical view intact.

## Automated verification

```bash
source .venv/bin/activate
python -m pip check
python -m pytest -q backend/tests
npm --prefix frontend ci
npm --prefix frontend test
npm --prefix frontend run build
npm --prefix frontend exec -- playwright-core install chromium
npm --prefix frontend run test:browser
```

The browser suite seeds a temporary SQLite database and starts FastAPI and Vite on ephemeral loopback ports. Set `CARTONLOOP_CHROMIUM_PATH` to use a local Chromium binary, `CARTONLOOP_TEST_PYTHON` to select the virtual environment Python, or `CARTONLOOP_TEST_SCREENSHOTS` to write optional screenshots to a chosen directory. The suite uses the real service for optimization, scenario, history, catalogue, starter usage, assessment, pricing, and support checks. Controlled responses exercise loading, error, and empty states.

On WSL, a project under `/mnt/c` can take longer to load Python or Vite dependencies. If service startup or browser navigation times out there, copy `backend`, `data/fixtures`, and the frontend source, configuration, lockfile and tests to a WSL-native directory. Use dependencies from the same requirements and lockfile. If Python imports are slow, create the virtual environment on native storage too and point `CARTONLOOP_TEST_PYTHON` to its absolute Python path. The test runner uses the copy's source and creates its own database.

## Recorded verification

The table records Phase 4 results. See the [Phase 5 verification record](customer.md#recorded-phase-5-verification) for the integrated customer workflows.

| Check | Result |
| --- | --- |
| Python dependencies | `pip check` passed. |
| Backend regressions | 143 passed in 101.36 seconds. Starlette emitted the existing HTTPX TestClient deprecation warning. |
| Clean frontend install | The lockfile installed into an empty dependency directory using the local cache with `npm ci --offline --ignore-scripts`. |
| Frontend unit tests | 8 passed. Coverage includes exact geometry mapping, clearance, saved candidate lookup, step order, material proxies, signed cost comparisons, and API request and error handling. |
| Production build | Vite passed in 47.80 seconds. Its size warning applies to the lazy-loaded 3D chunk, which is 947.73 kB minified and 257.55 kB gzip. |
| Isolated Chromium | Four end-to-end tests and one targeted catalogue and keyboard test passed in two runs on source-matched WSL-native files with real FastAPI and Vite servers. The main run used 1,440 px desktop and 390 px mobile viewports. |

Chromium verified all three modes, duplicate-submit protection, actual benchmark charts, zero and unfavorable matched cost differences, real WebGL orbit and camera controls, padding and fragility, multi-item and multi-carton layouts, playback and step controls, and the placement table with WebGL disabled. It also verified shortage isolation and showed historical dimensions after a later catalogue edit. The loading, error, and empty cases used controlled responses. Browser coverage was limited to Chromium.

The separate keyboard test activated the skip link and navigation, edited a product and a carton, created a two-line order, and generated and stepped through its saved packing layout. The Windows-mounted browser run timed out on Vite navigation. The WSL-native rerun used the same application sources, lockfile, backend, and demo fixtures. Optional fullscreen, exploded layouts, print layouts, and extra camera presets remain deferred.

For a manual check with the existing demo fixtures, benchmark `DEMO-001` through `DEMO-004` in **Cost-first** mode. Conventional and global assign four orders at ₹54.50 each, and independent assigns three. The global cost on the three shared orders is ₹13.50 higher than independent. Under **Inspect packing**, select `DEMO-002` to switch between two cartons, or `DEMO-004` to see the fragile product's clearance. Simulate reducing `DEMO-REC-01` to zero. `DEMO-004` becomes unassigned, and the matched cost stays equal for the three remaining orders. Reopen both runs from **History**.
