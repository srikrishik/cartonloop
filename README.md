# CartonLoop

**Smarter packing. Less waste. Lower costs.**

CartonLoop is a packaging intelligence project for small and medium-sized e-commerce businesses, built by Krish Jena with OpenAI Codex for the GenHacks 2026 Healthcare & Environmental track.

## The problem

Oversized cartons and inefficient packing can increase packaging waste and shipping costs. Smaller businesses may have limited access to tools that account for product protection, multiple orders, and the finite stock of new and recovered cartons they have on hand.

## The proposed solution

CartonLoop will generate constraint-aware 3D packing candidates, then allocate cartons across a batch of orders. A shared view of available stock will help it weigh the cost and material implications of using a carton for one order when other orders may also need it. Packers will be able to inspect the chosen arrangements and follow the packing sequence.

## Implemented in Phase 1

- Products, cartons, and multi-product orders with validated CRUD APIs, persistent SQLite storage, and atomic CSV imports.
- A React dashboard with live catalogue and order counts, creation and editing forms, deletion, and CSV feedback.
- A deterministic synthetic demo and a repeatable seed command.

## Planned functionality

- Customer assessment that recommends suitable features based on business and product inputs.
- Deterministic 3D packing with product rotation, clearance, payload, support, and stacking restrictions, plus independent placement validation.
- Finite inventory of new and approved recovered cartons, with cost-first, eco-first, and balanced batch planning.
- Interactive 3D views and sequential instructions based on computed placements, plus advisory what-if planning on inventory snapshots.
- Reproducible comparisons with conventional sequential selection and independent per-order optimization, with explicit order coverage and material data limitations.
- A proposed free starter tier, a calculator for modeled savings, and local knowledge-base support with ticket tracking.

## Architecture

| Area | Implementation |
| --- | --- |
| API and storage | Python 3.12, FastAPI, Pydantic, and SQLite |
| Packing, planned | Custom deterministic Python heuristic and independent geometry and constraint validator |
| Allocation, planned | Google OR-Tools CP-SAT over feasible candidates and finite inventory |
| Interface | React, Vite, and Tailwind CSS. Three.js with React Three Fiber and charting are planned. |
| Support, planned | Local Python FAQ and knowledge-base retrieval with a support ticket workflow |
| Verification | Pytest, frontend production build, and live integration checks. Optimization benchmarks are planned. |

The core workflow is designed to operate without paid third-party APIs. The initial prototype targets about 50 orders per batch and 10 physical items per order, subject to testing. The plan uses millimetres, grams, and minor currency units and distinguishes internal fit dimensions from external shipping dimensions.

## Development status

Phase 1 covers application foundation and catalogue management. Packing, inventory allocation and reservations, 3D instructions, benchmarks, and subsequent features are planned. See the [roadmap](ROADMAP.md) and [development instructions](AGENTS.md).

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

Vite proxies `/api` to `http://127.0.0.1:8000` in development and preview. Set `CARTONLOOP_API_TARGET` when running those commands to use a different local backend address.

## Synthetic demo

The default seed database is separate from the normal development database. Stop the normal backend first if using the same port for the demo.

```bash
source .venv/bin/activate
python -m backend.app.cli seed-demo
CARTONLOOP_DB_PATH=data/cartonloop-demo.sqlite3 python -m uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```

Use `python -m backend.app.cli seed-demo --db path/to/demo.sqlite3` to target another database. The seed command skips identical records and rolls back if it encounters a conflicting identifier. The [catalogue reference](docs/catalogues.md) explains the API endpoints, CSV formats, and assumptions and links to the example CSV files.

## Verification

```bash
source .venv/bin/activate
python -m pip check
python -m pytest -q backend/tests
npm --prefix frontend run build
curl --fail-with-body http://127.0.0.1:8000/api/health
curl --fail-with-body http://127.0.0.1:5173/api/overview
```

Run the two curl commands while the processes are running. For a write-path smoke test, point the backend at a fresh SQLite path and follow the [example CSV import sequence](docs/catalogues.md#csv-schemas). Tests use isolated temporary SQLite databases.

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

Resolved transitive dependencies are recorded in [requirements.txt](backend/requirements.txt) and [package-lock.json](frontend/package-lock.json). Phase 1 targets local development. The API uses one SQLite database and one currency, INR. The catalogue lists are unpaginated, and CSV batches are limited to 1 MiB and 1,000 data rows. Compatibility notes are stored as operator input. Carton records and available quantities are manually managed in this phase.

## License and acknowledgments

Original CartonLoop code is licensed under the [MIT License](LICENSE). Krish Jena is the solo participant and uses OpenAI Codex for development assistance.
