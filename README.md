# CartonLoop

**Smarter packing. Less waste. Lower costs.**

CartonLoop is a packaging intelligence project for small and medium-sized e-commerce businesses, built by Krish Jena with OpenAI Codex for the GenHacks 2026 Healthcare & Environmental track.

## The problem

Oversized cartons and inefficient packing can increase packaging waste and shipping costs. Smaller businesses may have limited access to tools that account for product protection, multiple orders, and the finite stock of new and recovered cartons they have on hand.

## The proposed solution

CartonLoop generates constraint-aware 3D packing candidates and allocates cartons across a batch of orders. A shared stock snapshot lets it weigh the cost and material implications of using a carton for one order when another order may also need it. Packers can inspect the chosen arrangements and follow the saved packing sequence in the browser.

## Implemented in Phase 1

- Products, cartons, and multi-product orders with validated CRUD APIs, persistent SQLite storage, and atomic CSV imports.
- A React dashboard with live catalogue and order counts, creation and editing forms, deletion, and CSV feedback.
- A deterministic synthetic demo and a repeatable seed command.

## Implemented in Phase 2

- A deterministic Python packing heuristic with single- and multi-carton candidates, real placements, handling constraints, and independent validation.
- A read-only packing endpoint for existing orders, with geometry, carton usage, declared metrics, bounded search statistics, and manual-review warnings.
- A repeatable packing demonstration using the four synthetic orders. See the [packing algorithm and API reference](docs/packing.md).

## Implemented in Phase 3

- Advisory CP-SAT batch allocation using finite new and recovered stock, with cost-first, eco-first, and balanced modes.
- Three-strategy benchmarks over a shared candidate pool, with coverage-aware cost, volume, and material comparisons.
- Saved planning runs and inventory shortage previews using immutable snapshots. See the [planning API and model](docs/optimization.md) and [benchmark results](docs/benchmarks.md).

## Implemented in Phase 4

- An optimization workspace for batch selection, solver and stock details, and order-by-order packing results.
- A Three.js packing workspace with carton selection, interactive camera controls, a placement guide, and a WebGL fallback table.
- Benchmark charts and matched-order comparisons, saved planning history, and advisory shortage previews. See the [workspace and verification guide](docs/workspace.md).

## Implemented in Phase 5

- Customer assessment using catalogue products or manual measurements, with explained recommendations and handling confirmations.
- An enforced local starter allowance of 50 optimized orders per UTC month, illustrative INR module quotes, and a savings calculator with manual or matched benchmark costs.
- A local automated support assistant, persistent ticket references and status, and configurable support contacts. See the [customer workspace and verification guide](docs/customer.md).

## Implemented in Phase 6

- A separate synthetic showcase where all three strategies fulfill four orders and seven items. The global plan uses less new material and costs ₹51, compared with ₹70 conventional and ₹66 independent.
- A three-item packing walkthrough using saved geometry, the existing 3D viewer, and the sequential packing table.
- Custom carton sizing with a conceptual SVG dieline, plus a packaging carbon estimator using matched orders, recorded material mass, and documented factors. See the [Phase 6 showcase and verification guide](docs/showcase.md).

## Architecture

| Area | Implementation |
| --- | --- |
| API and storage | Python 3.12, FastAPI, Pydantic, and SQLite |
| Packing | Custom deterministic Python heuristic and independent geometry and constraint validator |
| Allocation | Google OR-Tools CP-SAT over feasible candidates and finite inventory |
| Interface | React, Vite, Tailwind CSS, Three.js, React Three Fiber, Drei, and Recharts |
| Support | Local Python knowledge base and SQLite ticket workflow |
| Verification | Pytest, frontend production build, and live integration checks. Reproducible optimization benchmarks. |

The core workflow is designed to operate without paid third-party APIs. Phase 3 accepts up to 50 orders per batch and 10 physical items per order. See the [measured workload](docs/benchmarks.md) for observed solver behavior. The plan uses millimetres, grams, and minor currency units and distinguishes internal fit dimensions from external shipping dimensions.

## Development status

Phases 0–6 cover the application foundation, catalogues, validated packing, advisory batch planning, browser visualization, benchmarks, scenarios, customer assessment, affordability, support, custom carton sizing, and packaging carbon estimates. See the [roadmap](ROADMAP.md) and [development instructions](AGENTS.md).

The proposed feature freeze is **26 December 2026, 2:00 PM IST**, the internal submission target is **26 December 2026, 10:00 PM IST**, and the official deadline in the project brief is **27 December 2026, 3:30 AM IST**.

## Local setup

Use native WSL or Linux tools. Phase 1 was developed on Ubuntu 24.04.5 LTS with Python 3.12.3, Node.js 24.24.0, and npm 11.21.3. Run the following from the repository root.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements.txt
npm --prefix frontend ci
python -m backend.app.cli init-db
```

Start the backend in one terminal from the repository root. Startup initializes the schema. Set `CARTONLOOP_DB_PATH` to use a database other than `data/cartonloop.sqlite3`.

```bash
source .venv/bin/activate
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8001
```

In another terminal from the repository root, point Vite at the backend and start the frontend.

```bash
CARTONLOOP_API_TARGET=http://127.0.0.1:8001 npm --prefix frontend run dev -- --port 5174
```

Open [CartonLoop locally](http://127.0.0.1:5174). These commands use ports 8001 and 5174 to avoid the unrelated services on ports 8000 and 5173 in this WSL environment. The [workspace guide](docs/workspace.md) walks through optimization, the 3D and table views, benchmarks, stock scenarios, and history.

## Synthetic demo

The default seed database is separate from the normal development database. Start the demo backend on an available port and point the frontend proxy to that port.

```bash
source .venv/bin/activate
python -m backend.app.cli seed-demo
CARTONLOOP_DB_PATH=data/cartonloop-demo.sqlite3 python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8001
```

Use `python -m backend.app.cli seed-demo --db path/to/demo.sqlite3` to target another database. The seed command skips identical records and rolls back if it encounters a conflicting identifier. The [catalogue reference](docs/catalogues.md) explains the API endpoints, CSV formats, and assumptions and links to the example CSV files.


Use the isolated CLI to evaluate packing for all four demo orders without starting the server.

```bash
source .venv/bin/activate
python -m backend.app.packing.demo
```

For the running backend, submit an existing order identifier to the read-only endpoint.

```bash
curl --fail-with-body -sS http://127.0.0.1:8001/api/packing/candidates \
  -H 'Content-Type: application/json' \
  --data '{"order_id":"DEMO-002","max_candidates":12}'
```

Evaluate the demo batch, stock contention, a shortage, and the measured scale cases in temporary storage.

```bash
source .venv/bin/activate
python -m backend.app.planning.demo --mode cost-first --stage-time-limit-ms 2000 --sizes 4 10 25 50
```

With the seeded backend running on port 8001, create a saved optimization run.

```bash
curl --fail-with-body -sS http://127.0.0.1:8001/api/planning/optimize \
  -H 'Content-Type: application/json' \
  --data '{"order_ids":["DEMO-001","DEMO-002","DEMO-003","DEMO-004"],"mode":"cost-first"}'
```

## Verification

```bash
source .venv/bin/activate
python -m pip check
python -m pytest -q backend/tests
npm --prefix frontend test
npm --prefix frontend run build
curl --fail-with-body http://127.0.0.1:8001/api/health
curl --fail-with-body http://127.0.0.1:5174/api/overview
```

Run the curl commands while the processes are running. See the [browser test commands](docs/workspace.md#automated-verification) for the isolated live suite and the [customer verification walkthrough](docs/customer.md#manual-verification) for Phase 5. For a write-path smoke test, point the backend at a fresh SQLite path and follow the [example CSV import sequence](docs/catalogues.md#csv-schemas). Tests use isolated temporary SQLite databases.

## Dependency versions and limits

| Area | Verified version | License |
| --- | --- | --- |
| FastAPI | 0.168.4 | MIT |
| Pydantic | 2.14.4 | MIT |
| SQLite | 3.45.1 via Python's standard library | Public domain |
| Uvicorn | 0.58.0 | BSD-3-Clause |
| Pytest | 9.2.0 | MIT |
| HTTPX for API tests | 0.29.0 | BSD-3-Clause |
| Google OR-Tools | 9.15.6755 | Apache-2.0 |
| React and React DOM | 19.3.1 | MIT |
| Vite | 7.3.8 | MIT |
| Vite React plugin | 5.2.0 | MIT |
| Tailwind CSS and its Vite plugin | 4.3.5 | MIT |
| Three.js | 0.183.2 | MIT |
| React Three Fiber | 9.8.2 | MIT |
| Drei | 10.7.9 | MIT |
| Recharts | 3.11.3 | MIT |
| Playwright Core for browser tests | 1.66.1 | Apache-2.0 |

Resolved transitive dependencies are recorded in [requirements.txt](backend/requirements.txt) and [package-lock.json](frontend/package-lock.json). This prototype targets local development. The API uses one SQLite database and one currency, INR. The catalogue lists are unpaginated, and CSV batches are limited to 1 MiB and 1,000 data rows. Packing flags free-text handling and compatibility notes for manual review. Stock remains advisory and each candidate is scoped to one order. See the [packing limits and metrics](docs/packing.md#search-and-validation).

## License and acknowledgments

Original CartonLoop code is licensed under the [MIT License](LICENSE). Krish Jena is the solo participant and uses OpenAI Codex for development assistance.
