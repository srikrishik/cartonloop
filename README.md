# CartonLoop

**Smarter packing. Less waste. Lower costs.**

CartonLoop is a packaging intelligence project for small and medium-sized e-commerce businesses, built by Krish Jena with OpenAI Codex for the GenHacks 2026 Healthcare & Environmental track.

## The problem

Oversized cartons and inefficient packing can increase packaging waste and shipping costs. Smaller businesses may have limited access to tools that account for product protection, multiple orders, and the finite stock of new and recovered cartons they have on hand.

## The proposed solution

CartonLoop generates constraint-aware 3D packing candidates for individual orders. Later phases will allocate cartons across a batch of orders. A shared view of available stock will help it weigh the cost and material implications of using a carton for one order when other orders may also need it. Packers will be able to inspect the chosen arrangements and follow the packing sequence.

## Implemented in Phase 1

- Products, cartons, and multi-product orders with validated CRUD APIs, persistent SQLite storage, and atomic CSV imports.
- A React dashboard with live catalogue and order counts, creation and editing forms, deletion, and CSV feedback.
- A deterministic synthetic demo and a repeatable seed command.

## Implemented in Phase 2

- A deterministic Python packing heuristic with single- and multi-carton candidates, real placements, handling constraints, and independent validation.
- A read-only packing endpoint for existing orders, with geometry, carton usage, declared metrics, bounded search statistics, and manual-review warnings.
- A repeatable packing demonstration using the four synthetic orders. See the [packing algorithm and API reference](docs/packing.md).

## Planned functionality

- Customer assessment that recommends suitable features based on business and product inputs.
- Finite inventory of new and approved recovered cartons, with cost-first, eco-first, and balanced batch planning.
- Interactive 3D views and sequential instructions based on computed placements, plus advisory what-if planning on inventory snapshots.
- Reproducible comparisons with conventional sequential selection and independent per-order optimization, with explicit order coverage and material data limitations.
- A proposed free starter tier, a calculator for modeled savings, and local knowledge-base support with ticket tracking.

## Architecture

| Area | Implementation |
| --- | --- |
| API and storage | Python 3.12, FastAPI, Pydantic, and SQLite |
| Packing | Custom deterministic Python heuristic and independent geometry and constraint validator |
| Allocation, planned | Google OR-Tools CP-SAT over feasible candidates and finite inventory |
| Interface | React, Vite, and Tailwind CSS. Three.js with React Three Fiber and charting are planned. |
| Support, planned | Local Python FAQ and knowledge-base retrieval with a support ticket workflow |
| Verification | Pytest, frontend production build, and live integration checks. Optimization benchmarks are planned. |

The core workflow is designed to operate without paid third-party APIs. Phase 2 supports up to 10 physical items per order. Approximately 50 orders per batch is a Phase 3 verification target. The plan uses millimetres, grams, and minor currency units and distinguishes internal fit dimensions from external shipping dimensions.

## Development status

Phase 2 adds validated packing layouts to the application foundation and catalogues. Batch inventory allocation, 3D instructions, benchmarks, and subsequent features are planned. See the [roadmap](ROADMAP.md) and [development instructions](AGENTS.md).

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

Start the backend from the repository root in one terminal. Startup also initializes the schema. The local database defaults to `data/cartonloop.sqlite3`. Set `CARTONLOOP_DB_PATH` to use another path.

```bash
source .venv/bin/activate
python -m uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```

Start the frontend in another terminal from the repository root and open [CartonLoop locally](http://127.0.0.1:5173).

```bash
npm --prefix frontend run dev
```

Vite proxies `/api` to `http://127.0.0.1:8000` in development and preview. If ports 8000 or 5173 are occupied, use the following commands in separate terminals from the repository root. Running Uvicorn without reload also avoids the slow reload shutdown observed on the mounted WSL workspace.

```bash
source .venv/bin/activate
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8001
```

```bash
CARTONLOOP_API_TARGET=http://127.0.0.1:8001 npm --prefix frontend run dev -- --port 5174
```

Open [CartonLoop on the alternate port](http://127.0.0.1:5174).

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

## Verification

```bash
source .venv/bin/activate
python -m pip check
python -m pytest -q backend/tests
npm --prefix frontend run build
curl --fail-with-body http://127.0.0.1:8000/api/health
curl --fail-with-body http://127.0.0.1:5173/api/overview
```

Run the two curl commands while the processes are running, using ports 8001 and 5174 if you started the alternate commands. For a write-path smoke test, point the backend at a fresh SQLite path and follow the [example CSV import sequence](docs/catalogues.md#csv-schemas). Tests use isolated temporary SQLite databases.

## Dependency versions and limits

| Area | Verified version | License |
| --- | --- | --- |
| FastAPI | 0.168.4 | MIT |
| Pydantic | 2.14.4 | MIT |
| SQLite | 3.45.1 via Python's standard library | Public domain |
| Uvicorn | 0.58.0 | BSD-3-Clause |
| Pytest | 9.2.0 | MIT |
| HTTPX for API tests | 0.29.0 | BSD-3-Clause |
| React and React DOM | 19.3.1 | MIT |
| Vite | 7.3.8 | MIT |
| Vite React plugin | 5.2.0 | MIT |
| Tailwind CSS and its Vite plugin | 4.3.5 | MIT |

Resolved transitive dependencies are recorded in [requirements.txt](backend/requirements.txt) and [package-lock.json](frontend/package-lock.json). This prototype targets local development. The API uses one SQLite database and one currency, INR. The catalogue lists are unpaginated, and CSV batches are limited to 1 MiB and 1,000 data rows. Packing flags free-text handling and compatibility notes for manual review. Stock remains advisory and each candidate is scoped to one order. See the [packing limits and metrics](docs/packing.md#search-and-validation).

## License and acknowledgments

Original CartonLoop code is licensed under the [MIT License](LICENSE). Krish Jena is the solo participant and uses OpenAI Codex for development assistance.
