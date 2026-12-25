# CartonLoop

**Smarter packing. Less waste. Lower costs.**

CartonLoop helps small e-commerce retailers choose cartons for a batch of shipments. Oversized boxes use more material and leave more empty space. A small packing team may also have only a few inspected recovered cartons available. CartonLoop checks what fits, allocates that finite stock across orders, and shows operators how to pack the selected layout.

Built by Srikrishik Jena with OpenAI Codex for the GenHacks 2026 Healthcare & Environmental track.

## What works

- Manage products, cartons, and multi-item orders manually or by validated CSV import.
- Compare conventional, independent, and global packing in Cost-first, Eco-first, and Balanced modes. Inspect saved placements in an interactive 3D guide or its coordinate table.
- Test shortages against saved stock snapshots, size a custom carton, and download a conceptual SVG dieline.
- Assess business needs, compare pricing and packaging costs, and get help from a local assistant or a persistent local support ticket.
- Estimate packaging carbon on matched orders using recorded material mass and documented factors. Missing mass or factors stay visible as unavailable.

## Architecture

```mermaid
flowchart LR
    UI["React workspace and Three.js guide"] -->|"JSON and CSV"| API["FastAPI and Pydantic"]
    API <-->|"Catalogue, stock and run snapshots"| DB[("SQLite")]
    API --> Pack["Bounded 3D packing heuristic"]
    Pack --> Check["Independent geometry and handling checks"]
    Check --> Allocate["CP-SAT global allocation and sequential baselines"]
    Allocate -->|"Saved placements, metrics and decisions"| API
```

The Python heuristic generates axis-aligned layouts. A separate validator checks item coverage, rotation, clearance, overlap, bounds, payload, and stacking. CP-SAT first maximizes fulfilled orders, then optimizes the chosen mode over the retained layouts under finite carton stock. Both sequential baselines use the same snapshot and candidate pool. Solver proofs apply to that pool. [Packing and validation](docs/packing.md) · [Allocation and objectives](docs/optimization.md)

## Local setup

Use a Linux or WSL shell with Python 3.12 and Node.js 24. The verified versions are Python 3.12.3 and Node.js 24.24.0. From the repository root, install the pinned dependencies:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements.txt
npm --prefix frontend ci
```

## Synthetic demo

Use a new temporary SQLite database so the showcase starts with a full Starter allowance. In the same terminal:

```bash
cartonloop_demo_dir=$(mktemp -d /tmp/cartonloop-showcase.XXXXXX)
python -m backend.app.cli seed-showcase --db "$cartonloop_demo_dir/showcase.sqlite3"
CARTONLOOP_DB_PATH="$cartonloop_demo_dir/showcase.sqlite3" \
  python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8001
```

In a second terminal at the repository root:

```bash
CARTONLOOP_API_TARGET=http://127.0.0.1:8001 npm --prefix frontend run dev -- --port 5174 --strictPort
```

Open **Optimization**, select the four `SHOW` orders, and run a **Cost-first** benchmark. Open **Inspect packing** and select `SHOW-001` for the three-item layout. The run also opens **Custom Carton** and the benchmark's **Packaging carbon estimate**. [Local workspace](http://127.0.0.1:5174) · [Step-by-step walkthrough](docs/showcase.md#manual-verification)

To explore the original `DEMO` orders instead, run `python -m backend.app.cli seed-demo --db "$cartonloop_demo_dir/original.sqlite3"` and start FastAPI with that database path. Use a separate available port if both servers are running, and point the Vite proxy at the selected backend. [Catalogue and CSV formats](docs/catalogues.md)

## Reproduce the benchmarks

```bash
source .venv/bin/activate
python -m backend.app.planning.demo --showcase --mode cost-first --stage-time-limit-ms 5000
python -m backend.app.planning.demo --mode cost-first --stage-time-limit-ms 5000 --sizes
```

| Showcase strategy | Orders | Items | Packaging cost | New board |
| --- | ---: | ---: | ---: | ---: |
| Conventional | 4 / 4 | 7 / 7 | ₹70.00 | 644 g |
| Independent | 4 / 4 | 7 / 7 | ₹66.00 | 540 g |
| Global | 4 / 4 | 7 / 7 | ₹51.00 | 426 g |

The showcase is synthetic. The global plan reserved the approved recovered carton for a large order. In the original demo, global tied conventional on cost and was ₹13.50 more expensive than independent on three matched orders while fulfilling one more order overall. [Benchmark methodology and original results](docs/benchmarks.md) · [Showcase fixture and results](docs/showcase.md)

## Affordability and carbon

Starter is free for 50 optimized orders per UTC calendar month in one local workspace. Proposed INR modules are ₹149 per month for 200 additional orders, ₹99 for batch tools, and ₹79 for recovered-stock planning. Quote selections affect the estimate only. The savings calculator uses comparable shipments and includes software and operating expenses. [Usage, pricing and support](docs/customer.md)

The optional corrugated-board reference is 0.491 kg CO₂e per kg from 2021 European industry data. Its cradle-to-grave boundary includes biogenic effects and a closed-loop recycling assumption. A reused carton requires a separate applicable factor for a complete total. [Carbon method and boundaries](docs/showcase.md#packaging-carbon) · [FEFCO report](https://www.fefco.org/sites/default/files/files/The%20carbon%20footprint%20of%20corrugated%20packaging%202021.pdf)

## Verification

```bash
source .venv/bin/activate
python -m pip check
python -m pytest -q backend/tests
npm --prefix frontend test
npm --prefix frontend exec -- playwright-core install chromium
npm --prefix frontend run test:browser
npm --prefix frontend run build
```

The browser suite starts FastAPI and Vite with temporary databases and ephemeral ports. The final report records exact environment versions, install conditions, test counts, benchmarks, and audit scope. [Final verification report](docs/final-verification.md) · [Browser setup](docs/workspace.md#automated-verification) · [GenHacks submission draft](docs/submission.md)

## Dependency versions and limits

Python uses FastAPI, Pydantic, Uvicorn, SQLite, OR-Tools CP-SAT, Pytest, and HTTPX. The frontend uses React, Vite, Tailwind CSS, Three.js, React Three Fiber, Drei, Recharts, and Playwright Core for browser testing. Exact versions and attribution are recorded in the [final verification report](docs/final-verification.md#environment-and-dependencies), [Python pins](backend/requirements.txt), and [npm lockfile](frontend/package-lock.json).

The prototype serves one local workspace and supports up to 50 orders per batch and 10 physical items per order. Plans are advisory. Operators must review handling, physical insertion, and recorded carton condition. SVGs support conceptual sizing. Carbon and savings are modeled estimates. Ticket submissions stay local, and the pricing modules are illustrative. Production authentication, billing, certified packaging tests, and camera measurement are deferred.

## License and acknowledgments

Original CartonLoop code is licensed under the [MIT License](LICENSE). Third-party libraries retain their own licenses. Srikrishik Jena built the project with OpenAI Codex assistance for implementation, tests, and documentation. The running application uses local optimization and a curated support knowledge base.
